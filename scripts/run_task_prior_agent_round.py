#!/usr/bin/env python3
"""Run one bounded task-prior research round through local Codex."""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_model_contract import scan_log_for_model_violation
from scripts.check_model_contract import inspect_model_home
from scripts.run_autoresearch_symbolic_round import inspect_autoresearch_checkout
from scripts.symbolic_runtime_metadata import extract_token_usage
from scripts.task_prior_adapters import validate_prior_use_trace


ALLOWED_ARMS = {
    "NO_PRIOR",
    "EVIDENCE_ONLY",
    "SOFT_PRIOR",
    "UNIFORM_PRIOR",
    "EGAB_PRIOR",
    "PERMUTED_PRIOR",
}
ALLOWED_FRAMEWORKS = {"deepscientist", "autoresearch"}
DEEPSCIENTIST_STAGE_SKILL = "optimize"
RUNTIME_OUTPUTS = {
    "agent_round_status.json",
    "autoresearch_stderr.log",
    "autoresearch_stdout.jsonl",
    "deepscientist_stderr.log",
    "deepscientist_session.jsonl",
    "deepscientist_stdout.log",
    "prior_use_trace.json",
    "round_ledger.md",
}
DEEPSCIENTIST_RUNTIME_FILES = {
    "CHECKLIST.md",
    "PLAN.md",
    "SUMMARY.md",
    "plan.md",
    "status.md",
}
DEEPSCIENTIST_ARTIFACT_DIRS = {
    "answers",
    "approvals",
    "baselines",
    "decisions",
    "experiment",
    "graphs",
    "idea",
    "ideas",
    "intake",
    "milestones",
    "optimize",
    "progress",
    "reports",
    "runs",
    "science",
}
MAX_EMBEDDED_CONTEXT_BYTES = 256 * 1024


@dataclass(frozen=True)
class TaskPriorAgentRound:
    framework: str
    workspace: Path
    task_id: str
    arm: str
    round_index: int
    codex_binary: Path
    execution_codex_home: Path
    model: str = "gpt-5.4"
    reasoning_effort: str = "medium"
    timeout_seconds: int = 900
    python: Path | None = None
    deepscientist_src: Path | None = None
    deepscientist_home: Path | None = None
    deepscientist_home_template: Path | None = None
    quest_id: str | None = None
    autoresearch_root: Path | None = None


@dataclass(frozen=True)
class CapturedProcessResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool
    completion_detected: bool = False


def configure_deepscientist_home(job: TaskPriorAgentRound) -> dict[str, str]:
    if job.framework != "deepscientist":
        raise ValueError("DeepScientist home can only be configured for that framework")
    if job.deepscientist_home is None or job.deepscientist_home_template is None:
        raise ValueError("DeepScientist home and template are required")
    import yaml

    profile_name = "egab-task-prior"
    execution_home = job.execution_codex_home.expanduser().resolve()
    execution_home.mkdir(parents=True, exist_ok=True)
    profile_path = execution_home / f"{profile_name}.config.toml"
    profile_bytes = (
        f'model = "{job.model}"\n'
        f'model_reasoning_effort = "{job.reasoning_effort}"\n\n'
        "[features]\n"
        "shell_tool = true\n"
        "apps = false\n"
        "plugin_sharing = false\n"
        "plugins = false\n"
        "remote_plugin = false\n"
    ).encode("ascii")
    if profile_path.is_file() and profile_path.read_bytes() != profile_bytes:
        raise ValueError("DeepScientist Codex profile contract mismatch")
    if not profile_path.exists():
        profile_path.write_bytes(profile_bytes)

    home = job.deepscientist_home.expanduser().resolve()
    template = job.deepscientist_home_template.expanduser().resolve()
    source_config = template / "config"
    if not (source_config / "runners.yaml").is_file():
        raise FileNotFoundError("DeepScientist template runner config is missing")
    target_config = home / "config"
    if not target_config.exists():
        shutil.copytree(source_config, target_config)
    config_path = target_config / "config.yaml"
    if config_path.is_file():
        config_payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if isinstance(config_payload, dict):
            config_payload["home"] = str(home)
            config_path.write_text(
                yaml.safe_dump(config_payload, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
    runners_path = target_config / "runners.yaml"
    payload = yaml.safe_load(runners_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DeepScientist runners config must be an object")
    codex = payload.get("codex")
    if not isinstance(codex, dict):
        codex = {}
        payload["codex"] = codex
    codex.update(
        {
            "enabled": True,
            "binary": str(job.codex_binary),
            "config_dir": str(job.execution_codex_home.expanduser().resolve()),
            "model": job.model,
            "model_reasoning_effort": job.reasoning_effort,
            "approval_policy": "never",
            "sandbox_mode": "workspace-write",
            "mcp_tool_timeout_sec": 60,
            "profile": profile_name,
            "retry_on_failure": False,
            "retry_max_attempts": 1,
            "mcp_env_passthrough": [],
        }
    )
    runners_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return {
        "status": "ok",
        "path": str(runners_path),
        "sha256": _sha256(runners_path),
        "profile_path": str(profile_path),
        "profile_sha256": _sha256(profile_path),
    }


def configure_deepscientist_quest(
    job: TaskPriorAgentRound, quest_root: Path
) -> dict[str, str]:
    if job.framework != "deepscientist":
        raise ValueError("DeepScientist quest configuration requires that framework")
    import yaml

    root = quest_root.expanduser().resolve()
    quest_path = root / "quest.yaml"
    payload = yaml.safe_load(quest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DeepScientist quest config must be an object")
    starting_hash = _contract(job).get("starting_code_sha256")
    if (
        not isinstance(starting_hash, str)
        or re.fullmatch(r"[0-9a-f]{64}", starting_hash) is None
    ):
        raise ValueError("run contract starting code hash is invalid")
    baseline_ref = f"controller-frozen-starting-code:{starting_hash}"
    startup = payload.get("startup_contract")
    startup = dict(startup) if isinstance(startup, dict) else {}
    existing_ref = startup.get("external_baseline_ref")
    if existing_ref is not None and existing_ref != baseline_ref:
        raise ValueError("DeepScientist external baseline changed within the cell")
    startup.update(
        {
            "workspace_mode": "autonomous",
            "decision_policy": "autonomous",
            "launch_mode": "custom",
            "custom_profile": "continue_existing_state",
            "need_research_paper": False,
            "external_baseline_ref": baseline_ref,
            "baseline_waiver_reason": (
                "The controller owns the frozen baseline and owner-only evaluator, so no "
                "DeepScientist baseline registry entry is created inside the agent workspace."
            ),
            "entry_state_summary": (
                "The controller verified the frozen starting code, task contract, metric "
                "contract, and owner-only evaluator before this cell."
            ),
        }
    )
    payload.update(
        {
            "active_anchor": DEEPSCIENTIST_STAGE_SKILL,
            "baseline_gate": "waived",
            "confirmed_baseline_ref": None,
            "requested_baseline_ref": baseline_ref,
            "startup_contract": startup,
        }
    )
    quest_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

    state_path = root / ".ds" / "research_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
    else:
        state = {}
    if not isinstance(state, dict):
        state = {}
    state["current_workspace_root"] = str(job.workspace.expanduser().resolve())
    state["workspace_mode"] = "autonomous"
    state_path.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "status": "ok",
        "stage_skill": DEEPSCIENTIST_STAGE_SKILL,
        "baseline_ref": baseline_ref,
        "quest_sha256": _sha256(quest_path),
    }


def _contract(job: TaskPriorAgentRound) -> dict[str, Any]:
    path = job.workspace / "run_contract.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("valid run_contract.json is required") from exc
    if not isinstance(payload, dict):
        raise ValueError("run contract must be an object")
    return payload


def _relative_paths(value: object) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError("allowed_edit_surface must be a non-empty list")
    normalized: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError("allowed edit path must be a string")
        path = Path(item)
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError(f"unsafe allowed edit path: {item}")
        normalized.append(path.as_posix())
    return normalized


def _validate_job(job: TaskPriorAgentRound) -> dict[str, Any]:
    if job.framework not in ALLOWED_FRAMEWORKS:
        raise ValueError(f"unsupported framework: {job.framework}")
    if job.arm not in ALLOWED_ARMS:
        raise ValueError(f"unsupported arm: {job.arm}")
    if job.round_index < 1:
        raise ValueError("round index must be positive")
    contract = _contract(job)
    if contract.get("task_id") != job.task_id:
        raise ValueError("run contract task mismatch")
    if contract.get("arm") != job.arm:
        raise ValueError("run contract arm mismatch")
    if contract.get("round") != job.round_index:
        raise ValueError("run contract round mismatch")
    _relative_paths(contract.get("allowed_edit_surface"))
    return contract


def _embedded_round_context(
    job: TaskPriorAgentRound, contract: dict[str, Any]
) -> str:
    relative_paths = [
        "run_contract.json",
        "task_contract.json",
        "program.md",
        "feedback_history.json",
        "previous_metrics.json",
    ]
    if job.arm != "NO_PRIOR":
        relative_paths.extend(
            [
                "egab_prior/evidence.json",
                "egab_prior/prior.md",
                "egab_prior/prior.json",
            ]
        )
    relative_paths.extend(_relative_paths(contract["allowed_edit_surface"]))
    context: dict[str, str] = {}
    total_bytes = 0
    for relative in dict.fromkeys(relative_paths):
        path = job.workspace / relative
        if not path.is_file():
            continue
        content = path.read_bytes()
        total_bytes += len(content)
        if total_bytes > MAX_EMBEDDED_CONTEXT_BYTES:
            raise ValueError("agent-visible round context exceeds prompt size limit")
        try:
            context[relative] = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"agent-visible context must be UTF-8: {relative}") from exc
    return json.dumps(context, ensure_ascii=False, sort_keys=True)


def render_prompt(job: TaskPriorAgentRound) -> str:
    contract = _validate_job(job)
    edit_surface = ", ".join(
        f"`{path}`" for path in _relative_paths(contract["allowed_edit_surface"])
    )
    if job.arm == "NO_PRIOR":
        arm_instruction = (
            "The EGAB prior mount is intentionally absent. Do not search for, reconstruct, or "
            "infer a missing prior from sibling runs."
        )
    elif job.arm == "EVIDENCE_ONLY":
        arm_instruction = (
            "Read `egab_prior/evidence.json` and source files as needed. No compiled advisory "
            "artifact is available in this arm; work directly from the mounted evidence."
        )
    elif job.arm in {"UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"}:
        arm_instruction = (
            "Read the frozen pre-run prior in `egab_prior/prior.json` and `prior.md` before "
            "the first substantive decision. Treat route probabilities as initial task beliefs, "
            "not endpoint evidence or mandatory actions. EGAB will not update these probabilities; "
            "subsequent adaptation belongs to the research agent."
        )
    else:
        arm_instruction = (
            "Read `egab_prior/evidence.json`, then `egab_prior/prior.md` and `prior.json`. "
            "The compiled prior is advisory: test it against same-run public feedback and deviate "
            "when the task evidence supports a better route."
        )
    return "\n".join(
        [
            f"Execute exactly one bounded research round for task `{job.task_id}`.",
            f"Framework: {job.framework}. Arm: {job.arm}. Round: {job.round_index}.",
            "The controller-provided JSON block below is an exact round-start copy of the "
            "agent-visible contracts, task instructions, same-cell feedback, and editable files. "
            "Treat those files as already read; the local copies remain authoritative for audit.",
            arm_instruction,
            "If `previous_metrics.json` exists, use it only as same-cell public feedback.",
            "Use one tool call at a time. Keep file reads to bounded previews; do not print whole "
            "catalogs, datasets, or large source trees.",
            f"Edit only {edit_surface}. Keep the method simple, auditable, and within the stated task API.",
            "Do not run or inspect the evaluator, scorer, hidden data, remote server, SSH helpers, "
            "sibling arms, historical runs, or network search.",
            "Do not modify `program.md`, `run_contract.json`, task data, repository files outside "
            "the allowed edit surface, or anything under `egab_prior`.",
            "Validate syntax without importing the task module, then write `round_ledger.md` with "
            "the hypothesis, exact change, expected metric effect, and validation performed.",
            "Also write `prior_use_trace.json` using contract `egab.prior_use_trace.v2` with "
            "task_id, arm, round, artifact_bundle_sha256, prior_read, initial_route_id, decision, "
            "evidence_ids_used, deviation_reason, and route_switch_after_feedback. Copy the task, "
            "arm, round, and bundle hash from `run_contract.json`. This trace is "
            "for mechanism analysis; a missing or malformed trace does not invalidate the endpoint.",
            "Stop immediately after the method, ledger, and optional usage trace are complete.",
            "BEGIN_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON",
            _embedded_round_context(job, contract),
            "END_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON",
        ]
    )


def _sanitized_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("DS_JUMP_PASSWORD", None)
    environment.pop("DS_TARGET_PASSWORD", None)
    return environment


def build_command(job: TaskPriorAgentRound) -> tuple[list[str], dict[str, str]]:
    prompt = render_prompt(job)
    environment = _sanitized_environment()
    environment["CODEX_HOME"] = str(job.execution_codex_home.expanduser().resolve())
    if job.framework == "autoresearch":
        command = [
            str(job.codex_binary),
            "exec",
            "--ephemeral",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--color",
            "never",
            "--json",
            "--model",
            job.model,
            "--sandbox",
            "workspace-write",
            "--cd",
            str(job.workspace.expanduser().resolve()),
            "-c",
            f'model_reasoning_effort="{job.reasoning_effort}"',
            prompt,
        ]
        return command, environment

    if None in {
        job.python,
        job.deepscientist_src,
        job.deepscientist_home,
        job.quest_id,
    }:
        raise ValueError("DeepScientist round paths are incomplete")
    assert job.python is not None
    assert job.deepscientist_src is not None
    assert job.deepscientist_home is not None
    assert job.quest_id is not None
    environment["PYTHONUTF8"] = "1"
    environment["DS_DISABLE_ARTIFACT_INTERACT"] = "1"
    existing_pythonpath = environment.get("PYTHONPATH", "")
    source = str(job.deepscientist_src.expanduser().resolve())
    environment["PYTHONPATH"] = source + (
        os.pathsep + existing_pythonpath if existing_pythonpath else ""
    )
    command = [
        str(job.python),
        "-m",
        "deepscientist.cli",
        "--home",
        str(job.deepscientist_home.expanduser().resolve()),
        "--codex",
        str(job.codex_binary),
        "run",
        DEEPSCIENTIST_STAGE_SKILL,
        "--quest-id",
        job.quest_id,
        "--message",
        prompt,
        "--model",
        job.model,
        "--runner",
        "codex",
        "--prompt-version",
        "latest",
    ]
    return command, environment


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture_workspace_state(workspace: Path) -> dict[str, str]:
    root = workspace.expanduser().resolve()
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".ds" not in path.relative_to(root).parts
    }


def _prior_use_trace_status(job: TaskPriorAgentRound) -> str:
    path = job.workspace / "prior_use_trace.json"
    if not path.is_file():
        return "missing"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return "malformed"
    report = validate_prior_use_trace(payload, endpoint_status="complete")
    if report["trace_status"] != "valid":
        return str(report["trace_status"])
    contract = _contract(job)
    required = {
        "task_id": job.task_id,
        "arm": job.arm,
        "round": job.round_index,
        "artifact_bundle_sha256": contract.get("artifact_bundle_sha256"),
    }
    if any(payload.get(key) != value for key, value in required.items()):
        return "contract_mismatch"
    expected_prior_read = job.arm in {
        "SOFT_PRIOR", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
    }
    if payload.get("prior_read") is not expected_prior_read:
        return "malformed"
    if job.round_index == 1 and payload.get("route_switch_after_feedback") is not False:
        return "malformed"
    return "valid"


def _is_transient(relative: str) -> bool:
    path = Path(relative)
    return "__pycache__" in path.parts and path.suffix == ".pyc"


def _is_framework_runtime(job: TaskPriorAgentRound, relative: str) -> bool:
    if job.framework != "deepscientist":
        return False
    if relative in DEEPSCIENTIST_RUNTIME_FILES or relative == "artifacts/_index.jsonl":
        return True
    parts = Path(relative).parts
    return (
        len(parts) >= 3
        and parts[0] == "artifacts"
        and parts[1] in DEEPSCIENTIST_ARTIFACT_DIRS
    )


def validate_round_outputs(
    job: TaskPriorAgentRound,
    before: dict[str, str],
    *,
    return_code: int,
    stdout: str,
    stderr: str,
) -> dict[str, Any]:
    errors: list[str] = []
    try:
        contract = _validate_job(job)
    except ValueError as exc:
        contract = {}
        errors.append(str(exc))
    edit_surface = (
        set(_relative_paths(contract.get("allowed_edit_surface")))
        if contract
        else set()
    )
    if return_code != 0:
        errors.append("agent_process_failed")
    if re.search(r'"type"\s*:\s*"web_search(?:_call)?"', stdout + "\n" + stderr):
        errors.append("network_search_used")
    model_violations = scan_log_for_model_violation(stdout + "\n" + stderr, job.model)
    after = capture_workspace_state(job.workspace)
    all_paths = set(before) | set(after)
    allowed_changes = edit_surface | RUNTIME_OUTPUTS
    transient_files: list[str] = []
    framework_runtime_files: list[str] = []
    for relative in sorted(all_paths):
        if before.get(relative) == after.get(relative) or relative in allowed_changes:
            continue
        if _is_framework_runtime(job, relative):
            framework_runtime_files.append(relative)
            continue
        if relative not in before and relative in after and _is_transient(relative):
            transient_files.append(relative)
            continue
        errors.append(f"immutable_workspace_modified:{relative}")
    for relative in sorted(edit_surface):
        if relative not in after:
            errors.append(f"editable_file_missing:{relative}")
    if "round_ledger.md" not in after:
        errors.append("missing_round_ledger")
    elif before.get("round_ledger.md") == after.get("round_ledger.md"):
        errors.append("round_ledger_not_updated")
    trace_status = _prior_use_trace_status(job)
    return {
        "status": "ok" if not errors and not model_violations else "failed",
        "framework": job.framework,
        "task_id": job.task_id,
        "arm": job.arm,
        "round": job.round_index,
        "return_code": return_code,
        "model": job.model,
        "reasoning_effort": job.reasoning_effort,
        "errors": errors,
        "model_violations": model_violations,
        "prior_use_trace_status": trace_status,
        "transient_files": transient_files,
        "framework_runtime_files": framework_runtime_files,
    }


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
    completion_probe=None,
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
    stop = threading.Event()
    completed_output = threading.Event()
    monitor: threading.Thread | None = None
    if completion_probe is not None:

        def watch() -> None:
            while not stop.is_set() and process.poll() is None:
                if completion_probe():
                    completed_output.set()
                    if not stop.wait(5.0) and process.poll() is None:
                        _terminate_process_tree(process)
                    return
                stop.wait(0.25)

        monitor = threading.Thread(target=watch, daemon=True)
        monitor.start()
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process)
        stdout, stderr = process.communicate()
        if completed_output.is_set():
            return CapturedProcessResult(0, stdout, stderr, False, True)
        return CapturedProcessResult(124, stdout, stderr, True)
    finally:
        stop.set()
        if monitor is not None:
            monitor.join(timeout=7)
    if completed_output.is_set():
        return CapturedProcessResult(0, stdout, stderr, False, True)
    return CapturedProcessResult(process.returncode, stdout, stderr, False)


def _session_file_sizes(workspace: Path) -> dict[str, int]:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    if not sessions.is_dir():
        return {}
    try:
        return {
            str(path.resolve()): path.stat().st_size
            for path in sessions.rglob("*.jsonl")
            if path.is_file()
        }
    except OSError:
        return {}


def _session_task_complete(workspace: Path, baseline: dict[str, int]) -> bool:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    if not sessions.is_dir():
        return False
    try:
        for path in sessions.rglob("*.jsonl"):
            key = str(path.resolve())
            offset = baseline.get(key, 0)
            if path.stat().st_size <= offset:
                continue
            with path.open("rb") as stream:
                stream.seek(offset)
                content = stream.read().decode("utf-8", errors="replace")
            for line in content.splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                completed = event
                if event.get("type") == "event_msg":
                    payload = event.get("payload")
                    if not isinstance(payload, dict):
                        continue
                    completed = payload
                if (
                    completed.get("type") == "task_complete"
                    and completed.get("error") is None
                ):
                    return True
    except OSError:
        return False
    return False


def _session_delta_bytes(workspace: Path, baseline: dict[str, int]) -> bytes:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    if not sessions.is_dir():
        return b""
    chunks: list[bytes] = []
    for path in sorted(sessions.rglob("*.jsonl")):
        try:
            offset = min(baseline.get(str(path.resolve()), 0), path.stat().st_size)
            with path.open("rb") as stream:
                stream.seek(offset)
                chunk = stream.read()
            if chunk:
                chunks.append(chunk)
        except OSError:
            continue
    return b"".join(chunks)


def _all_session_bytes(workspace: Path) -> bytes:
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    if not sessions.is_dir():
        return b""
    chunks: list[bytes] = []
    for path in sorted(sessions.rglob("*.jsonl")):
        try:
            chunks.append(path.read_bytes())
        except OSError:
            continue
    return b"".join(chunks)


def _round_outputs_present(job: TaskPriorAgentRound, before: dict[str, str]) -> bool:
    try:
        contract = _validate_job(job)
        edit_surface = _relative_paths(contract.get("allowed_edit_surface"))
    except ValueError:
        return False
    if not all((job.workspace / relative).is_file() for relative in edit_surface):
        return False
    ledger = job.workspace / "round_ledger.md"
    if not ledger.is_file():
        return False
    try:
        return before.get("round_ledger.md") != _sha256(ledger)
    except OSError:
        return False


def _prepare_deepscientist(
    job: TaskPriorAgentRound, environment: dict[str, str]
) -> dict[str, Any]:
    if None in {job.python, job.deepscientist_home, job.quest_id}:
        raise ValueError("DeepScientist round paths are incomplete")
    assert job.python is not None
    assert job.deepscientist_home is not None
    assert job.quest_id is not None
    runner = configure_deepscientist_home(job)
    quest_root = job.deepscientist_home / "quests" / job.quest_id
    if not (quest_root / "quest.yaml").is_file():
        command = [
            str(job.python),
            "-m",
            "deepscientist.cli",
            "--home",
            str(job.deepscientist_home.resolve()),
            "new",
            "Execute isolated task-prior research rounds.",
            "--quest-id",
            job.quest_id,
        ]
        completed = subprocess.run(
            command,
            cwd=job.workspace,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"failed to initialize DeepScientist quest: {completed.stderr}"
            )
    quest = configure_deepscientist_quest(job, quest_root)
    return {"runner": runner, "quest": quest}


def run_agent_round(job: TaskPriorAgentRound) -> dict[str, Any]:
    _validate_job(job)
    model_home = inspect_model_home(
        job.execution_codex_home, job.model, job.reasoning_effort, True
    )
    if model_home["status"] != "ok":
        return {
            "status": "failed",
            "framework": job.framework,
            "errors": ["execution_model_home_failed"],
            "model_home": model_home,
        }
    provenance: dict[str, str] | None = None
    if job.framework == "autoresearch":
        if job.autoresearch_root is None:
            raise ValueError("AutoResearch checkout is required")
        provenance = inspect_autoresearch_checkout(job.autoresearch_root)

    command, environment = build_command(job)
    setup: dict[str, Any] | None = None
    if job.framework == "deepscientist":
        setup = _prepare_deepscientist(job, environment)
    before = capture_workspace_state(job.workspace)
    session_baseline = (
        _session_file_sizes(job.workspace) if job.framework == "deepscientist" else {}
    )
    started = time.perf_counter()
    captured = _run_captured(
        command,
        cwd=job.workspace,
        env=environment,
        timeout=job.timeout_seconds,
        completion_probe=(
            (
                lambda: _round_outputs_present(job, before)
                or _session_task_complete(job.workspace, session_baseline)
            )
            if job.framework == "deepscientist"
            else (lambda: _round_outputs_present(job, before))
        ),
    )
    wall_time = time.perf_counter() - started
    if job.framework == "autoresearch":
        stdout_path = job.workspace / "autoresearch_stdout.jsonl"
        stderr_path = job.workspace / "autoresearch_stderr.log"
    else:
        stdout_path = job.workspace / "deepscientist_stdout.log"
        stderr_path = job.workspace / "deepscientist_stderr.log"
        session_bytes = _session_delta_bytes(job.workspace, session_baseline)
        if not session_bytes:
            session_bytes = _all_session_bytes(job.workspace)
        (job.workspace / "deepscientist_session.jsonl").write_bytes(session_bytes)
    stdout_path.write_text(captured.stdout, encoding="utf-8")
    stderr_path.write_text(captured.stderr, encoding="utf-8")
    report = validate_round_outputs(
        job,
        before,
        return_code=captured.return_code,
        stdout=captured.stdout,
        stderr=captured.stderr,
    )
    report.update(
        {
            "command": command,
            "model_home": model_home,
            "usage": extract_token_usage(
                captured.stdout
                + (
                    (job.workspace / "deepscientist_session.jsonl").read_text(
                        encoding="utf-8", errors="replace"
                    )
                    if job.framework == "deepscientist"
                    else ""
                )
            ),
            "wall_time_seconds": wall_time,
            "timed_out": captured.timed_out,
            "completion_detected": captured.completion_detected,
            "provenance": provenance,
            "deepscientist_setup": setup,
        }
    )
    for relative in report["transient_files"]:
        transient = job.workspace / relative
        if transient.is_file():
            transient.unlink()
        parent = transient.parent
        if (
            parent.name == "__pycache__"
            and parent.is_dir()
            and not any(parent.iterdir())
        ):
            parent.rmdir()
    (job.workspace / "agent_round_status.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
