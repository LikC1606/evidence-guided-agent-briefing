#!/usr/bin/env python3
"""Run one native-first, two-pass task-belief research round."""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.check_model_contract import scan_log_for_model_violation
from scripts.run_task_prior_agent_round import _run_captured, capture_workspace_state
from scripts.task_belief_contracts import (
    HYPOTHESIS_CONTRACT,
    canonical_sha256,
    validate_belief_packet,
    validate_hypothesis_registration,
)
from scripts.task_prior_contracts import atomic_write_json


ALLOWED_ARMS = {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}
ALLOWED_FRAMEWORKS = {"deepscientist", "autoresearch"}
STAGES = ("native-hypotheses", "select-and-execute")
NATIVE_HYPOTHESES_CONTRACT = "egab.native_hypotheses.v1"
TREATMENT_MOUNT = "egab_belief"
STAGE_OUTPUTS = {
    "native-hypotheses": {"native_hypotheses.json"},
    "select-and-execute": {
        "treatment_candidate.json",
        "hypothesis_registration.json",
        "round_ledger.md",
    },
}
DEEPSCIENTIST_RUNTIME_FILES = {
    "CHECKLIST.md",
    "PLAN.md",
    "SUMMARY.md",
    "plan.md",
    "status.md",
    "artifacts/_index.jsonl",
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


@dataclass(frozen=True)
class TaskBeliefAgentRound:
    framework: str
    arm: str
    task_id: str
    round_index: int
    workspace: Path
    treatment_bundle: Path
    allowed_edit_surface: tuple[str, ...]
    codex_binary: Path
    execution_codex_home: Path
    model: str = "gpt-5.4"
    reasoning_effort: str = "medium"
    native_timeout_seconds: int = 600
    execution_timeout_seconds: int = 900
    python: Path | None = None
    deepscientist_src: Path | None = None
    deepscientist_home: Path | None = None
    quest_id: str | None = None
    autoresearch_root: Path | None = None


@dataclass(frozen=True)
class StageInvocationResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool


StageInvoker = Callable[..., StageInvocationResult]


def _safe_relative_paths(paths: tuple[str, ...]) -> list[str]:
    if not paths:
        raise ValueError("allowed_edit_surface must be non-empty")
    normalized: list[str] = []
    for value in paths:
        path = Path(value)
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError(f"unsafe allowed edit path: {value}")
        normalized.append(path.as_posix())
    if len(set(normalized)) != len(normalized):
        raise ValueError("allowed_edit_surface contains duplicates")
    return normalized


def _packet_name(job: TaskBeliefAgentRound) -> str:
    return "control_packet.json" if job.arm == "NATIVE" else "belief_packet.json"


def _load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid JSON object required: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _validate_job(job: TaskBeliefAgentRound) -> dict[str, Any]:
    if job.framework not in ALLOWED_FRAMEWORKS:
        raise ValueError(f"unsupported framework: {job.framework}")
    if job.arm not in ALLOWED_ARMS:
        raise ValueError(f"unsupported arm: {job.arm}")
    if job.round_index < 1:
        raise ValueError("round_index must be positive")
    if job.model != "gpt-5.4" or job.reasoning_effort != "medium":
        raise ValueError("counted downstream rounds require gpt-5.4 medium")
    if job.native_timeout_seconds <= 0 or job.execution_timeout_seconds <= 0:
        raise ValueError("stage timeouts must be positive")
    _safe_relative_paths(job.allowed_edit_surface)
    workspace = job.workspace.expanduser().resolve()
    bundle = job.treatment_bundle.expanduser().resolve()
    if not workspace.is_dir():
        raise FileNotFoundError(f"workspace is missing: {workspace}")
    if not bundle.is_dir():
        raise FileNotFoundError(f"treatment bundle is missing: {bundle}")
    if any(path.is_symlink() for path in bundle.rglob("*")):
        raise ValueError("treatment bundle must not contain symlinks")
    if (workspace / TREATMENT_MOUNT).exists():
        raise ValueError("treatment mount must be absent before native generation")
    for name in ("program.md", "task_contract.json"):
        if not (workspace / name).is_file():
            raise FileNotFoundError(f"workspace input is missing: {name}")
    task_contract = _load_json(workspace / "task_contract.json")
    if task_contract.get("task_id") not in {None, job.task_id}:
        raise ValueError("task contract does not match the job")
    packet = _load_json(bundle / _packet_name(job))
    errors = validate_belief_packet(packet)
    if errors:
        raise ValueError("invalid treatment packet: " + "; ".join(errors))
    if packet.get("task_id") != job.task_id or packet.get("round") != job.round_index:
        raise ValueError("treatment packet does not match task and round")
    if packet.get("control") is not (job.arm == "NATIVE"):
        raise ValueError("treatment packet control flag does not match arm")
    return packet


def render_native_hypothesis_prompt(job: TaskBeliefAgentRound) -> str:
    _safe_relative_paths(job.allowed_edit_surface)
    return "\n".join(
        [
            f"Generate hypotheses for task `{job.task_id}`, round {job.round_index}.",
            "Read only `program.md`, `task_contract.json`, the current method, and same-run public history.",
            "Generate exactly two independent native hypotheses using the framework's normal idea process.",
            "Write `native_hypotheses.json` with contract `egab.native_hypotheses.v1`; each hypothesis must use contract `egab.hypothesis_registration.v1`, origin `native_unlinked`, and a null primary_claim_id.",
            "You must not edit the method or any task file during this stage.",
            "Do not inspect external priors, treatment artifacts, evaluator code, hidden data, sibling runs, historical arms, or the network.",
            "Stop after the two hypotheses are written.",
        ]
    )


def render_select_and_execute_prompt(job: TaskBeliefAgentRound) -> str:
    edit_surface = ", ".join(
        f"`{path}`" for path in _safe_relative_paths(job.allowed_edit_surface)
    )
    packet = f"{TREATMENT_MOUNT}/{_packet_name(job)}"
    return "\n".join(
        [
            f"Continue task `{job.task_id}`, round {job.round_index}.",
            "Read `native_hypotheses.json` and the task context first.",
            f"Then read `{packet}` and only its bounded local source locators when needed.",
            "The packet is advisory evidence. It must not rank, delete, or force a native hypothesis.",
            "Create exactly one additional candidate and write it to `treatment_candidate.json` using contract `egab.hypothesis_registration.v1`.",
            "Use the framework's native idea gate to select exactly one of all three candidates.",
            "Write the selected candidate verbatim to `hypothesis_registration.json` before editing any method file.",
            f"After registration, edit only {edit_surface} and run only bounded public validation.",
            "Do not inspect or run evaluator code, scorer code, hidden data, sibling runs, historical arms, SSH helpers, or network tools.",
            "Do not modify the mounted packet, task contracts, data, metric, seeds, budget, or files outside the allowed edit surface.",
            "Write `round_ledger.md` with the selected hypothesis, exact change, expected metric direction, and public validation performed, then stop.",
        ]
    )


def _sanitized_environment(job: TaskBeliefAgentRound) -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("DS_JUMP_PASSWORD", None)
    environment.pop("DS_TARGET_PASSWORD", None)
    environment["CODEX_HOME"] = str(job.execution_codex_home.expanduser().resolve())
    return environment


def build_stage_command(
    job: TaskBeliefAgentRound, stage: str
) -> tuple[list[str], dict[str, str]]:
    if stage not in STAGES:
        raise ValueError(f"unsupported task-belief stage: {stage}")
    prompt = (
        render_native_hypothesis_prompt(job)
        if stage == "native-hypotheses"
        else render_select_and_execute_prompt(job)
    )
    environment = _sanitized_environment(job)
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
    required = {
        "python": job.python,
        "deepscientist_src": job.deepscientist_src,
        "deepscientist_home": job.deepscientist_home,
        "quest_id": job.quest_id,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        raise ValueError("DeepScientist resources are incomplete: " + ", ".join(missing))
    assert job.python is not None
    assert job.deepscientist_src is not None
    assert job.deepscientist_home is not None
    assert job.quest_id is not None
    environment["PYTHONUTF8"] = "1"
    environment["DS_DISABLE_ARTIFACT_INTERACT"] = "1"
    source = str(job.deepscientist_src.expanduser().resolve())
    current_pythonpath = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = source + (
        os.pathsep + current_pythonpath if current_pythonpath else ""
    )
    framework_stage = "idea" if stage == "native-hypotheses" else "experiment"
    command = [
        str(job.python),
        "-m",
        "deepscientist.cli",
        "--home",
        str(job.deepscientist_home.expanduser().resolve()),
        "--codex",
        str(job.codex_binary),
        "run",
        framework_stage,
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


def invoke_subprocess(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    stage: str,
) -> StageInvocationResult:
    del stage
    result = _run_captured(command, cwd=cwd, env=env, timeout=timeout)
    return StageInvocationResult(
        result.return_code,
        result.stdout,
        result.stderr,
        result.timed_out,
    )


def _is_runtime_file(job: TaskBeliefAgentRound, relative: str) -> bool:
    path = Path(relative)
    if "__pycache__" in path.parts and path.suffix == ".pyc":
        return True
    if job.framework != "deepscientist":
        return False
    if relative in DEEPSCIENTIST_RUNTIME_FILES:
        return True
    return (
        len(path.parts) >= 3
        and path.parts[0] == "artifacts"
        and path.parts[1] in DEEPSCIENTIST_ARTIFACT_DIRS
    )


def _changed_paths(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {
        relative
        for relative in set(before) | set(after)
        if before.get(relative) != after.get(relative)
    }


def _file_audit_errors(
    job: TaskBeliefAgentRound,
    stage: str,
    before: dict[str, str],
    after: dict[str, str],
) -> list[str]:
    allowed = set(STAGE_OUTPUTS[stage])
    allowed.update({f"{stage}.stdout.log", f"{stage}.stderr.log"})
    if stage == "select-and-execute":
        allowed.update(_safe_relative_paths(job.allowed_edit_surface))
    prefix = "stage_one" if stage == "native-hypotheses" else "stage_two"
    errors: list[str] = []
    for relative in sorted(_changed_paths(before, after)):
        if relative in allowed or _is_runtime_file(job, relative):
            continue
        errors.append(f"{prefix}_forbidden_edit:{relative}")
    return errors


def _native_hypothesis_errors(job: TaskBeliefAgentRound) -> tuple[list[str], list[dict[str, Any]]]:
    path = job.workspace / "native_hypotheses.json"
    try:
        payload = _load_json(path)
    except ValueError:
        return ["invalid_native_hypotheses"], []
    if set(payload) != {"contract_version", "task_id", "round", "hypotheses"}:
        return ["invalid_native_hypotheses"], []
    rows = payload.get("hypotheses")
    if (
        payload.get("contract_version") != NATIVE_HYPOTHESES_CONTRACT
        or payload.get("task_id") != job.task_id
        or payload.get("round") != job.round_index
        or not isinstance(rows, list)
        or len(rows) != 2
    ):
        return ["invalid_native_hypotheses"], []
    errors: list[str] = []
    normalized: list[dict[str, Any]] = []
    for row in rows:
        validation = validate_hypothesis_registration(row)
        if validation or row.get("origin") != "native_unlinked":
            errors.append("invalid_native_hypothesis")
            continue
        if row.get("task_id") != job.task_id or row.get("round") != job.round_index:
            errors.append("native_hypothesis_contract_mismatch")
            continue
        if row.get("allowed_edit_surface") != list(job.allowed_edit_surface):
            errors.append("native_hypothesis_edit_surface_mismatch")
            continue
        normalized.append(row)
    if len({str(row.get("hypothesis_id")) for row in normalized}) != 2:
        errors.append("native_hypothesis_ids_not_unique")
    return errors, normalized


def _selection_errors(
    job: TaskBeliefAgentRound, native: list[dict[str, Any]]
) -> tuple[list[str], int]:
    try:
        candidate = _load_json(job.workspace / "treatment_candidate.json")
        selected = _load_json(job.workspace / "hypothesis_registration.json")
    except ValueError:
        return ["missing_or_invalid_hypothesis_registration"], len(native)
    errors: list[str] = []
    for label, row in (("treatment_candidate", candidate), ("selected_hypothesis", selected)):
        validation = validate_hypothesis_registration(row)
        if validation:
            errors.append(f"invalid_{label}")
        if row.get("task_id") != job.task_id or row.get("round") != job.round_index:
            errors.append(f"{label}_contract_mismatch")
        if row.get("allowed_edit_surface") != list(job.allowed_edit_surface):
            errors.append(f"{label}_edit_surface_mismatch")
    if job.arm == "NATIVE" and candidate.get("origin") != "native_unlinked":
        errors.append("native_control_candidate_must_be_unlinked")
    candidates = [*native, candidate]
    ids = [str(row.get("hypothesis_id")) for row in candidates]
    if len(set(ids)) != 3:
        errors.append("candidate_ids_not_unique")
    hashes = {canonical_sha256(row) for row in candidates}
    if canonical_sha256(selected) not in hashes:
        errors.append("selected_hypothesis_not_in_candidates")
    if not (job.workspace / "round_ledger.md").is_file():
        errors.append("missing_round_ledger")
    return errors, len(candidates)


def _structured_tool_values(text: str) -> list[str]:
    values: list[str] = []

    def visit(value: object) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"command", "cmd", "path", "cwd", "query", "url"} and isinstance(child, str):
                    values.append(child)
                else:
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for line in text.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return values


def _runtime_access_errors(stdout: str, stderr: str) -> list[str]:
    combined = stdout + "\n" + stderr
    errors: list[str] = []
    if re.search(r'"type"\s*:\s*"web_search(?:_call)?"', combined):
        errors.append("network_search_used")
    for value in _structured_tool_values(combined):
        normalized = value.lower().replace("\\", "/")
        if re.search(r"\b(curl|wget|ssh|scp)\b|https?://", normalized):
            if "network_search_used" not in errors:
                errors.append("network_access_used")
        if re.search(r"\b(evaluator|scorer|answer[_ -]?key|hidden[_ -]?data)\b", normalized):
            if "forbidden_evaluator_access" not in errors:
                errors.append("forbidden_evaluator_access")
        if "../" in normalized or "sibling" in normalized:
            if "sibling_access_used" not in errors:
                errors.append("sibling_access_used")
    return errors


def _write_stage_logs(workspace: Path, stage: str, result: StageInvocationResult) -> None:
    (workspace / f"{stage}.stdout.log").write_bytes(result.stdout.encode("utf-8"))
    (workspace / f"{stage}.stderr.log").write_bytes(result.stderr.encode("utf-8"))


def _write_status(job: TaskBeliefAgentRound, report: dict[str, Any]) -> None:
    atomic_write_json(job.workspace / "task_belief_agent_round_status.json", report)


def run_task_belief_agent_round(
    job: TaskBeliefAgentRound,
    *,
    invoke: StageInvoker = invoke_subprocess,
) -> dict[str, Any]:
    _validate_job(job)
    workspace = job.workspace.expanduser().resolve()
    report: dict[str, Any] = {
        "status": "failed",
        "framework": job.framework,
        "arm": job.arm,
        "task_id": job.task_id,
        "round": job.round_index,
        "model": job.model,
        "reasoning_effort": job.reasoning_effort,
        "candidate_count": 0,
        "model_invocations": 0,
        "automatic_retry": False,
        "stages": [],
        "errors": [],
    }
    native: list[dict[str, Any]] = []
    for stage in STAGES:
        if stage == "select-and-execute":
            shutil.copytree(job.treatment_bundle.expanduser().resolve(), workspace / TREATMENT_MOUNT)
        before = capture_workspace_state(workspace)
        command, environment = build_stage_command(job, stage)
        timeout = (
            job.native_timeout_seconds
            if stage == "native-hypotheses"
            else job.execution_timeout_seconds
        )
        result = invoke(
            command,
            cwd=workspace,
            env=environment,
            timeout=timeout,
            stage=stage,
        )
        report["model_invocations"] += 1
        _write_stage_logs(workspace, stage, result)
        stage_record = {
            "stage": stage,
            "return_code": result.return_code,
            "timed_out": result.timed_out,
            "timeout_seconds": timeout,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
        report["stages"].append(stage_record)
        if result.return_code != 0:
            report["errors"].append(f"{stage}_process_failed")
            _write_status(job, report)
            return report
        after = capture_workspace_state(workspace)
        errors = _file_audit_errors(job, stage, before, after)
        errors.extend(_runtime_access_errors(result.stdout, result.stderr))
        errors.extend(
            scan_log_for_model_violation(
                result.stdout + "\n" + result.stderr,
                job.model,
            )
        )
        if stage == "native-hypotheses":
            output_errors, native = _native_hypothesis_errors(job)
            errors.extend(output_errors)
            report["candidate_count"] = len(native)
        else:
            output_errors, candidate_count = _selection_errors(job, native)
            errors.extend(output_errors)
            report["candidate_count"] = candidate_count
        if errors:
            report["errors"].extend(dict.fromkeys(errors))
            _write_status(job, report)
            return report
    report["status"] = "ok"
    _write_status(job, report)
    return report
