#!/usr/bin/env python3
"""Run one counted symbolic round through the real DeepScientist CLI."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.check_model_contract import inspect_model_home, scan_log_for_model_violation
from scripts.decision_protocol import audit_decision_trace
from scripts.symbolic_action_binding import extract_action_bindings
from scripts.symbolic_route_action import describe_actions
from scripts.symbolic_strategy_contract import validate_strategy
from scripts.symbolic_runtime_metadata import extract_token_usage


ROOT = Path(__file__).resolve().parents[1]
SKILL_ID = "egab-symbolic-experiment"
SKILL_SOURCE = ROOT / "templates" / "deepscientist_skills" / SKILL_ID / "SKILL.md"
ALLOWED_ARMS = {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
EXECUTION_REASONING_EFFORT = "medium"


def _execution_reasoning_effort(mode: str) -> str:
    return "low" if mode == "smoke" else EXECUTION_REASONING_EFFORT


@dataclass(frozen=True)
class DeepScientistRound:
    python: Path
    deepscientist_src: Path
    ds_home: Path
    quest_id: str
    execution_codex_home: Path
    workspace: Path
    arm: str
    round_index: int
    mode: str = "pilot"
    model: str = "gpt-5.4"
    timeout_seconds: int = 900
    codex_binary: Path | None = None


@dataclass(frozen=True)
class CapturedProcessResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool
    completion_detected: bool = False


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install_skill(deepscientist_src: Path) -> dict[str, str]:
    target = deepscientist_src / "skills" / SKILL_ID / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    source_bytes = SKILL_SOURCE.read_bytes()
    target.write_bytes(source_bytes)
    expected_hash = hashlib.sha256(source_bytes).hexdigest()
    actual_hash = _sha256_file(target)
    if actual_hash != expected_hash:
        raise ValueError("installed DeepScientist skill hash mismatch")
    return {"path": str(target), "sha256": actual_hash, "status": "ok"}


def configure_runner_home(job: DeepScientistRound) -> dict[str, str]:
    import yaml

    path = job.ds_home / "config" / "runners.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"DeepScientist runner config is missing: {path}")
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DeepScientist runner config must be a mapping")
    codex = payload.get("codex")
    if not isinstance(codex, dict):
        codex = {}
        payload["codex"] = codex
    codex.update(
        {
            "config_dir": str(job.execution_codex_home.expanduser().resolve()),
            "model": job.model,
            "model_reasoning_effort": _execution_reasoning_effort(job.mode),
            "retry_on_failure": False,
            "retry_max_attempts": 1,
        }
    )
    if job.codex_binary is not None:
        codex["binary"] = str(job.codex_binary)
    path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return {"status": "ok", "path": str(path), "sha256": _sha256_file(path)}


def _protocol_contract(workspace: Path) -> dict[str, Any]:
    path = workspace / "run_contract.json"
    if not path.is_file():
        return {}
    try:
        contract = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return contract if isinstance(contract, dict) else {}


def _decision_trace_required(workspace: Path) -> bool:
    contract = _protocol_contract(workspace)
    trace_contract = contract.get("decision_trace_contract") if isinstance(contract, dict) else None
    return (
        isinstance(trace_contract, dict)
        and trace_contract.get("contract_version")
        in {"egab.decision_trace.v1", "egab.decision_trace.v2"}
    )


def _trace_instruction() -> str:
    return (
        " Write decision_trace.json using decision_trace.schema.json and every public "
        "ID in decision_unit_ids from run_contract.json. Record candidates, guard outcomes, selected "
        "route, select/retain/pivot/abstain action, action observation, evidence IDs, and any "
        "explicit exception. VERIFIED_POLICY_BRIEF must use policy_ir.json route/rule/evidence "
        "IDs. FREE_TEXT_BRIEF uses local rule IDs derived from its prose. Do not include hidden "
        "labels, private metrics, or evaluator information."
    )


def _action_binding_instruction(workspace: Path) -> str:
    binding = _protocol_contract(workspace).get("action_binding_contract")
    if not (
        isinstance(binding, dict)
        and binding.get("contract_version") == "egab.action_binding.v1"
    ):
        return ""
    helper = binding.get("helper")
    helper_text = " ".join(str(part) for part in helper) if isinstance(helper, list) else ""
    return (
        " After finalizing strategy.json, run the public helper command from "
        f"action_binding_contract ({helper_text}). Copy each returned action ID into "
        "selected_action_id for the matching decision unit. Do not invent or manually "
        "edit action fingerprints. The helper uses only strategy.json and the public "
        "manifest. Write decision_trace.json yourself; the runner will not repair it."
    )


def _route_action_instruction(workspace: Path) -> str:
    route_action = _protocol_contract(workspace).get("route_action_contract")
    if not isinstance(route_action, dict):
        return ""
    helper = route_action.get("helper")
    helper_text = " ".join(str(part) for part in helper) if isinstance(helper, list) else ""
    return (
        " Draft decision_trace.json with selected_route_id and any evidence-linked exception. "
        "Run the public helper command from route_action_contract after finalizing strategy.json. "
        f"Public helper command: {helper_text}. "
        "Resolve an incompatible action by changing the route or strategy before final submission. "
        "Do not invent tags, repair the trace after the framework exits, or use private feedback."
    )


def build_command(job: DeepScientistRound) -> tuple[list[str], dict[str, str]]:
    if job.arm not in ALLOWED_ARMS:
        raise ValueError(f"unknown symbolic arm: {job.arm}")
    if not 1 <= job.round_index <= 4:
        raise ValueError(f"round out of range: {job.round_index}")
    trace_required = _decision_trace_required(job.workspace)
    smoke_trace = (
        "and copy starter_decision_trace.json to decision_trace.json " if trace_required else ""
    )
    smoke_instruction = (
        f" This is an infrastructure smoke: copy starter_strategy.json to strategy.json "
        f"{smoke_trace}and write a minimal round_ledger.md. The starter is already prevalidated and scoped to "
        "the smoke manifest. Do not parse or revalidate JSON. "
        "Use exactly one bash_exec call for the reads, copy, and ledger write, then return "
        "immediately without another tool call. Do not run family search or fit candidate formulas."
        if job.mode == "smoke"
        else ""
    )
    command = [
        str(job.python),
        "-m",
        "deepscientist.cli",
        "--home",
        str(job.ds_home),
    ]
    if job.codex_binary is not None:
        command.extend(["--codex", str(job.codex_binary)])
    command.extend(
        [
            "run",
            SKILL_ID,
            "--quest-id",
            job.quest_id,
            "--message",
            (
                f"Execute symbolic round {job.round_index} for arm {job.arm}. "
                "This is a non-interactive bounded inner task. Do not call artifact.interact; "
                "load bash_exec directly. Do not call tool_search; use PowerShell commands "
                "without bash heredocs. For short "
                "calls set wait_timeout_seconds=30 and include_log=true. All required task files "
                "are in the current workspace. Do not enumerate or read outside the workspace. "
                "Do not inspect .ds, quest state, or memory. Follow run_contract.json and stop "
                "after strategy.json and round_ledger.md are written."
                + (_trace_instruction() if trace_required else "")
                + _action_binding_instruction(job.workspace)
                + _route_action_instruction(job.workspace)
                + smoke_instruction
            ),
            "--model",
            job.model,
            "--runner",
            "codex",
            "--prompt-version",
            "latest",
        ]
    )
    env = dict(os.environ)
    env["CODEX_HOME"] = str(job.execution_codex_home)
    env["PYTHONUTF8"] = "1"
    env["DS_DISABLE_ARTIFACT_INTERACT"] = "1"
    env["PATH"] = str(job.python.expanduser().resolve().parent) + os.pathsep + env.get(
        "PATH", ""
    )
    env.update(
        {
            "GIT_AUTHOR_NAME": "EGAB Experiment",
            "GIT_AUTHOR_EMAIL": "egab-experiment@localhost",
            "GIT_COMMITTER_NAME": "EGAB Experiment",
            "GIT_COMMITTER_EMAIL": "egab-experiment@localhost",
        }
    )
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(job.deepscientist_src) + (
        os.pathsep + existing_pythonpath if existing_pythonpath else ""
    )
    return command, env


def _workspace_path(workspace: Path, relative_path: str) -> Path:
    path = (workspace / relative_path).resolve()
    try:
        path.relative_to(workspace.resolve())
    except ValueError as error:
        raise ValueError("run contract path escapes workspace") from error
    return path


def _result_payload(stdout: str) -> dict[str, Any]:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _session_runtime_metadata(workspace: Path) -> dict[str, Any]:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    files = sorted(
        sessions.rglob("*.jsonl") if sessions.is_dir() else [],
        key=lambda path: path.stat().st_mtime_ns,
    )
    if not files:
        return {
            "status": "missing",
            "model": None,
            "usage": {},
            "task_complete": False,
            "path": None,
        }

    path = files[-1]
    text = path.read_text(encoding="utf-8", errors="replace")
    model: str | None = None
    task_complete = False
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        payload = event.get("payload")
        if (
            event.get("type") == "event_msg"
            and isinstance(payload, dict)
            and payload.get("type") == "task_complete"
        ):
            task_complete = True
        if event.get("type") != "turn_context":
            continue
        candidate = payload.get("model") if isinstance(payload, dict) else None
        if isinstance(candidate, str):
            model = candidate
    return {
        "status": "ok" if model else "missing_model",
        "model": model,
        "usage": extract_token_usage(text),
        "task_complete": task_complete,
        "path": str(path),
    }


def _session_task_complete(workspace: Path) -> bool:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    if not sessions.is_dir():
        return False
    try:
        files = sorted(sessions.rglob("*.jsonl"), key=lambda path: path.stat().st_mtime_ns)
        if not files:
            return False
        content = files[-1].read_bytes()
        return (
            b'"type":"task_complete"' in content
            or b'"type": "task_complete"' in content
        )
    except OSError:
        return False


def validate_round_outputs(
    job: DeepScientistRound, *, return_code: int, stdout: str, stderr: str
) -> dict[str, Any]:
    errors: list[str] = []
    workspace = job.workspace.resolve()
    contract_path = workspace / "run_contract.json"
    contract: dict[str, Any] = {}
    if not contract_path.is_file():
        errors.append("missing_run_contract")
    else:
        try:
            loaded = json.loads(contract_path.read_text(encoding="utf-8"))
            contract = loaded if isinstance(loaded, dict) else {}
        except json.JSONDecodeError:
            errors.append("invalid_run_contract")
    if contract:
        if contract.get("arm") != job.arm:
            errors.append("run_contract_arm_mismatch")
        if contract.get("round") != job.round_index:
            errors.append("run_contract_round_mismatch")

    model_violations = scan_log_for_model_violation(stdout + "\n" + stderr, job.model)
    result = _result_payload(stdout)
    session_runtime = _session_runtime_metadata(workspace)
    result_model = result.get("model") if isinstance(result.get("model"), str) else None
    session_model = session_runtime.get("model")
    model = result_model or (session_model if isinstance(session_model, str) else None)
    if model is None:
        model_violations.append("missing_model_metadata")
    elif model != job.model:
        model_violations.append("unrequested_model_substitution")
    if isinstance(session_model, str) and session_model != job.model:
        model_violations.append("unrequested_model_substitution")
    model_violations = list(dict.fromkeys(model_violations))
    result_complete = result.get("ok") is True and result.get("exit_code") in {None, 0}
    if not result_complete and not session_runtime["task_complete"]:
        errors.append("deepscientist_run_failed")

    formula_ids: list[str] = []
    manifest_relative = contract.get("public_manifest") if contract else None
    if isinstance(manifest_relative, str):
        try:
            manifest_path = _workspace_path(workspace, manifest_relative)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
        except (OSError, KeyError, TypeError, json.JSONDecodeError, ValueError):
            errors.append("invalid_public_manifest")
    else:
        errors.append("missing_public_manifest_contract")

    strategy_errors: list[str] = []
    strategy: object | None = None
    strategy_path = workspace / "strategy.json"
    if not strategy_path.is_file():
        strategy_errors.append("missing strategy.json")
    elif formula_ids:
        try:
            strategy = json.loads(strategy_path.read_text(encoding="utf-8"))
            strategy_errors.extend(validate_strategy(strategy, formula_ids))
        except json.JSONDecodeError:
            strategy_errors.append("invalid strategy.json")
    if not (workspace / "round_ledger.md").is_file():
        errors.append("missing_round_ledger")

    trace_report: dict[str, Any] = {
        "decision_trace_status": "not_required",
        "action_binding_status": "not_required",
        "route_action_status": "not_required",
        "route_action_violations": [],
        "violations": [],
    }
    trace_contract = contract.get("decision_trace_contract") if contract else None
    if (
        isinstance(trace_contract, dict)
        and trace_contract.get("contract_version")
        in {"egab.decision_trace.v1", "egab.decision_trace.v2"}
    ):
        trace_path = workspace / "decision_trace.json"
        try:
            trace = json.loads(trace_path.read_text(encoding="utf-8")) if trace_path.is_file() else None
        except json.JSONDecodeError:
            trace = "__invalid_json__"
        policy = None
        policy_path = workspace / "egab_mount" / "policy_ir.json"
        if job.arm == "VERIFIED_POLICY_BRIEF" and policy_path.is_file():
            try:
                loaded_policy = json.loads(policy_path.read_text(encoding="utf-8"))
                policy = loaded_policy if isinstance(loaded_policy, dict) else None
            except json.JSONDecodeError:
                policy = None
        trace_version = str(trace_contract["contract_version"])
        expected_bindings = None
        if (
            trace_version == "egab.decision_trace.v2"
            and isinstance(strategy, dict)
            and not strategy_errors
        ):
            expected_bindings = extract_action_bindings(strategy, formula_ids)
        route_action_contract = contract.get("route_action_contract")
        expected_action_tags = None
        if (
            isinstance(route_action_contract, dict)
            and job.arm == "VERIFIED_POLICY_BRIEF"
            and isinstance(strategy, dict)
            and not strategy_errors
        ):
            expected_action_tags = describe_actions(strategy, formula_ids)
        trace_report = audit_decision_trace(
            trace,
            decision_unit_ids=list(contract.get("decision_unit_ids", [])),
            expected_arm=job.arm,
            expected_round=job.round_index,
            policy_ir=policy,
            expected_trace_version=trace_version,
            expected_action_bindings=expected_bindings,
            expected_action_tags=expected_action_tags,
        )
    status = "ok" if not errors and not model_violations and not strategy_errors else "failed"
    return {
        "status": status,
        "return_code": return_code,
        "model": model,
        "session_runtime": session_runtime,
        "model_violations": model_violations,
        "errors": errors,
        "strategy_errors": strategy_errors,
        "trace_errors": trace_report["violations"],
        "decision_trace_status": trace_report["decision_trace_status"],
        "action_binding_status": trace_report["action_binding_status"],
        "route_action_status": trace_report["route_action_status"],
        "route_action_errors": trace_report["route_action_violations"],
        "strategy_path": str(strategy_path),
        "round_ledger_path": str(workspace / "round_ledger.md"),
        "decision_trace_path": str(workspace / "decision_trace.json"),
    }


def _prepare_quest(job: DeepScientistRound, env: dict[str, str]) -> dict[str, str]:
    quest_root = job.ds_home / "quests" / job.quest_id
    if not (quest_root / "quest.yaml").is_file():
        command = [
            str(job.python),
            "-m",
            "deepscientist.cli",
            "--home",
            str(job.ds_home),
            "new",
            "Execute one isolated EGAB symbolic-discovery round.",
            "--quest-id",
            job.quest_id,
        ]
        completed = subprocess.run(
            command,
            cwd=job.workspace,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError("failed to initialize DeepScientist quest")
    runner_config = configure_runner_home(job)
    state_path = quest_root / ".ds" / "research_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
    else:
        state = {}
    state["current_workspace_root"] = str(job.workspace.resolve())
    state["workspace_mode"] = "copilot"
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return runner_config


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        completed = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if completed.returncode != 0 and process.poll() is None:
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _run_captured(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    completion_probe: Callable[[], bool] | None = None,
    completion_grace_seconds: float = 5.0,
) -> CapturedProcessResult:
    options: dict[str, Any] = {
        "cwd": cwd,
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    process = subprocess.Popen(command, **options)
    monitor_stop = threading.Event()
    completion_detected = threading.Event()
    monitor: threading.Thread | None = None
    if completion_probe is not None:
        def watch_completion() -> None:
            while not monitor_stop.is_set() and process.poll() is None:
                if completion_probe():
                    completion_detected.set()
                    if not monitor_stop.wait(completion_grace_seconds) and process.poll() is None:
                        _terminate_process_tree(process)
                    return
                monitor_stop.wait(0.25)

        monitor = threading.Thread(target=watch_completion, daemon=True)
        monitor.start()
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process)
        stdout, stderr = process.communicate()
        if completion_detected.is_set():
            return CapturedProcessResult(0, stdout, stderr, False, True)
        return CapturedProcessResult(124, stdout, stderr, True)
    finally:
        monitor_stop.set()
        if monitor is not None:
            monitor.join(timeout=max(1.0, completion_grace_seconds + 1.0))
    if completion_detected.is_set():
        return CapturedProcessResult(0, stdout, stderr, False, True)
    return CapturedProcessResult(process.returncode, stdout, stderr, False)


def run_deepscientist_round(job: DeepScientistRound) -> dict[str, Any]:
    job.workspace.mkdir(parents=True, exist_ok=True)
    model_home = inspect_model_home(job.execution_codex_home, job.model, None)
    if model_home["status"] != "ok":
        return {"status": "failed", "errors": ["execution_model_home_failed"], "model_home": model_home}
    if not (job.deepscientist_src / "deepscientist" / "cli.py").is_file():
        return {"status": "failed", "errors": ["invalid_deepscientist_source"]}
    skill = install_skill(job.deepscientist_src)
    command, env = build_command(job)
    started = time.perf_counter()
    runner_config = _prepare_quest(job, env)
    completed = _run_captured(
        command,
        cwd=job.workspace,
        env=env,
        timeout=job.timeout_seconds,
        completion_probe=lambda: _session_task_complete(job.workspace),
    )
    stdout = completed.stdout
    stderr = completed.stderr
    return_code = completed.return_code
    wall_time_seconds = time.perf_counter() - started
    (job.workspace / "deepscientist_stdout.log").write_text(stdout, encoding="utf-8")
    (job.workspace / "deepscientist_stderr.log").write_text(stderr, encoding="utf-8")
    report = validate_round_outputs(job, return_code=return_code, stdout=stdout, stderr=stderr)
    report.update(
        {
            "framework": "deepscientist",
            "arm": job.arm,
            "round": job.round_index,
            "mode": job.mode,
            "quest_id": job.quest_id,
            "skill": skill,
            "model_home": model_home,
            "command": command,
            "runner_config": runner_config,
            "execution_reasoning_effort": _execution_reasoning_effort(job.mode),
            "completion_detected": completed.completion_detected,
            "usage": extract_token_usage(stdout) or report["session_runtime"]["usage"],
            "wall_time_seconds": wall_time_seconds,
        }
    )
    (job.workspace / "deepscientist_round_status.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
