#!/usr/bin/env python3
"""Run a metric-blind control-model audit for one frozen hypothesis and diff."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.check_model_contract import scan_log_for_model_violation
from scripts.run_task_prior_agent_round import _run_captured
from scripts.task_belief_contracts import canonical_sha256, validate_hypothesis_registration
from scripts.task_prior_contracts import atomic_write_json


AUDIT_CONTRACT = "egab.attribution_audit.v1"
DECISION_CONTRACT = "egab.attribution_decision.v1"
INPUT_FILES = {
    "task_contract": "task_contract.json",
    "hypothesis_registration": "hypothesis_registration.json",
    "allowed_diff": "allowed_diff.patch",
}
DECISION_FIELDS = {
    "contract_version",
    "attributable",
    "reason_code",
    "primary_claim_isolated",
    "registration_matches_diff",
    "metric_definition_changed",
}
CONTROL_REASON_CODES = {
    "isolated_primary_claim",
    "multiple_mechanisms",
    "registration_diff_mismatch",
    "insufficient_isolation",
    "metric_definition_changed",
}
FORBIDDEN_RESULT_KEYS = {
    "metric_before",
    "metric_after",
    "observed_metric",
    "current_metric",
    "best_metric",
    "outcome_score",
    "evaluator_output",
    "test_score",
    "result_value",
    "hidden_labels",
}
FORBIDDEN_FILENAME_FRAGMENTS = {
    "current_metric",
    "metrics",
    "evaluator_output",
    "hidden_label",
    "test_label",
    "remote_result",
    "answer_key",
}
CONTROL_RUNTIME_DIRECTORIES = {".agents", ".git"}


@dataclass(frozen=True)
class AttributionAuditPlan:
    staging_directory: Path
    output_path: Path
    codex_binary: Path
    control_codex_home: Path
    model: str = "gpt-5.6"
    reasoning_effort: str = "xhigh"
    timeout_seconds: int = 600


@dataclass(frozen=True)
class AuditInvocationResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool


AuditInvoker = Callable[..., AuditInvocationResult]


def _load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid JSON object required: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _contains_forbidden_result_key(value: object) -> bool:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_").replace(" ", "_")
            if normalized in FORBIDDEN_RESULT_KEYS or _contains_forbidden_result_key(child):
                return True
    elif isinstance(value, list):
        return any(_contains_forbidden_result_key(child) for child in value)
    return False


def _validate_staging(plan: AttributionAuditPlan) -> tuple[dict[str, Any], dict[str, Any], str, dict[str, str]]:
    if plan.model != "gpt-5.6" or plan.reasoning_effort != "xhigh":
        raise ValueError("attribution audits require gpt-5.6 xhigh")
    if plan.timeout_seconds <= 0:
        raise ValueError("audit timeout must be positive")
    root = plan.staging_directory.expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"audit staging directory is missing: {root}")
    if any(path.is_symlink() for path in root.rglob("*")):
        raise ValueError("forbidden audit input: symlink")
    actual = {path.name for path in root.iterdir()}
    expected = set(INPUT_FILES.values())
    extras = sorted(actual - expected)
    missing = sorted(expected - actual)
    if extras:
        raise ValueError("forbidden audit input: " + ", ".join(extras))
    if missing:
        raise FileNotFoundError("missing audit input: " + ", ".join(missing))
    for name in actual:
        normalized = name.lower().replace("-", "_").replace(" ", "_")
        if any(fragment in normalized for fragment in FORBIDDEN_FILENAME_FRAGMENTS):
            raise ValueError(f"forbidden audit input: {name}")
    task = _load_json(root / INPUT_FILES["task_contract"])
    hypothesis = _load_json(root / INPUT_FILES["hypothesis_registration"])
    if _contains_forbidden_result_key(task) or _contains_forbidden_result_key(hypothesis):
        raise ValueError("forbidden audit input: current-round metric value")
    hypothesis_errors = validate_hypothesis_registration(hypothesis)
    if hypothesis_errors:
        raise ValueError("invalid hypothesis registration: " + "; ".join(hypothesis_errors))
    if task.get("task_id") not in {None, hypothesis.get("task_id")}:
        raise ValueError("task and hypothesis registration do not match")
    task_edits = task.get("allowed_edit_surface")
    if isinstance(task_edits, list) and task_edits != hypothesis.get("allowed_edit_surface"):
        raise ValueError("task and hypothesis edit surfaces do not match")
    diff = (root / INPUT_FILES["allowed_diff"]).read_text(
        encoding="utf-8", errors="strict"
    )
    hashes = {
        "task_contract": canonical_sha256(task),
        "hypothesis_registration": canonical_sha256(hypothesis),
        "allowed_diff": _file_sha256(root / INPUT_FILES["allowed_diff"]),
    }
    return task, hypothesis, diff, hashes


def _diff_paths(diff: str) -> set[str]:
    paths: set[str] = set()
    for line in diff.splitlines():
        if not line.startswith("+++ "):
            continue
        value = line[4:].split("\t", 1)[0].strip()
        if value == "/dev/null":
            continue
        if value.startswith("b/"):
            value = value[2:]
        paths.add(Path(value).as_posix())
    return paths


def _metric_definition_path(path: str) -> bool:
    name = Path(path).name.lower().replace("-", "_")
    return any(token in name for token in ("evaluator", "scorer", "metric", "label"))


def _claim_edit_guard_violations(
    hypothesis: dict[str, Any], diff: str
) -> list[str]:
    markers = hypothesis.get("forbidden_edit_markers")
    if not isinstance(markers, list):
        return []
    changed = "\n".join(
        line[1:]
        for line in diff.splitlines()
        if line.startswith(("+", "-"))
        and not line.startswith(("+++", "---"))
    ).casefold()
    return sorted(
        {
            str(marker)
            for marker in markers
            if str(marker).casefold() in changed
        }
    )


def render_audit_prompt(plan: AttributionAuditPlan) -> str:
    return "\n".join(
        [
            "Audit whether one frozen claim-linked hypothesis is isolated by its allowed code diff.",
            "Read only `task_contract.json`, `hypothesis_registration.json`, and `allowed_diff.patch`.",
            "Do not inspect metrics, evaluator output, hidden labels, repository history, sibling runs, remote systems, or the network.",
            "Judge mechanism attribution from the preregistered statement and code diff, not from experiment success.",
            "Mark non-attributable if the diff changes multiple primary mechanisms, fails to implement the registration, or changes a metric definition.",
            "Write only `control_attribution.json` with exact fields: contract_version, attributable, reason_code, primary_claim_isolated, registration_matches_diff, metric_definition_changed.",
            "Use contract_version `egab.attribution_decision.v1` and a reason_code from: isolated_primary_claim, multiple_mechanisms, registration_diff_mismatch, insufficient_isolation, metric_definition_changed.",
            "Do not edit any input file. Stop after writing the decision.",
        ]
    )


def _sanitized_environment(plan: AttributionAuditPlan) -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("DS_JUMP_PASSWORD", None)
    environment.pop("DS_TARGET_PASSWORD", None)
    environment["CODEX_HOME"] = str(plan.control_codex_home.expanduser().resolve())
    return environment


def build_audit_command(
    plan: AttributionAuditPlan,
) -> tuple[list[str], dict[str, str]]:
    command = [
        str(plan.codex_binary),
        "exec",
        "--ephemeral",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--color",
        "never",
        "--json",
        "--model",
        plan.model,
        "--sandbox",
        "workspace-write",
        "--cd",
        str(plan.staging_directory.expanduser().resolve()),
        "-c",
        f'model_reasoning_effort="{plan.reasoning_effort}"',
        "-c",
        "features.apps=false",
        "-c",
        "features.plugins=false",
        "-c",
        "features.remote_plugin=false",
        render_audit_prompt(plan),
    ]
    return command, _sanitized_environment(plan)


def invoke_subprocess(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
) -> AuditInvocationResult:
    result = _run_captured(command, cwd=cwd, env=env, timeout=timeout)
    return AuditInvocationResult(
        result.return_code,
        result.stdout,
        result.stderr,
        result.timed_out,
    )


def _base_report(
    plan: AttributionAuditPlan,
    hypothesis: dict[str, Any],
    input_hashes: dict[str, str],
) -> dict[str, Any]:
    return {
        "contract_version": AUDIT_CONTRACT,
        "status": "failed",
        "task_id": hypothesis["task_id"],
        "round": hypothesis["round"],
        "hypothesis_id": hypothesis["hypothesis_id"],
        "primary_claim_id": hypothesis["primary_claim_id"],
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "attributable": False,
        "reason_code": "not_run",
        "primary_claim_isolated": False,
        "registration_matches_diff": False,
        "metric_definition_changed": False,
        "metric_revealed": False,
        "input_hashes": input_hashes,
        "model": plan.model,
        "reasoning_effort": plan.reasoning_effort,
        "model_invocations": 0,
        "automatic_retry": False,
        "return_code": None,
        "timed_out": False,
        "stdout": "",
        "stderr": "",
        "control_output_sha256": None,
        "runtime_artifacts": [],
        "guard_violations": [],
        "errors": [],
    }


def _freeze_report(plan: AttributionAuditPlan, report: dict[str, Any]) -> dict[str, Any]:
    atomic_write_json(plan.output_path.expanduser().resolve(), report)
    return report


def _preflight_outcome(
    plan: AttributionAuditPlan,
    report: dict[str, Any],
    reason_code: str,
    *,
    metric_definition_changed: bool = False,
) -> dict[str, Any]:
    report.update(
        {
            "status": "ok",
            "reason_code": reason_code,
            "metric_definition_changed": metric_definition_changed,
        }
    )
    return _freeze_report(plan, report)


def _write_logs(root: Path, result: AuditInvocationResult) -> None:
    (root / "control_audit.stdout.log").write_bytes(result.stdout.encode("utf-8"))
    (root / "control_audit.stderr.log").write_bytes(result.stderr.encode("utf-8"))


def _decision_errors(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if set(payload) != DECISION_FIELDS or payload.get("contract_version") != DECISION_CONTRACT:
        errors.append("invalid_control_decision_contract")
    for field in (
        "attributable",
        "primary_claim_isolated",
        "registration_matches_diff",
        "metric_definition_changed",
    ):
        if not isinstance(payload.get(field), bool):
            errors.append(f"invalid_control_decision_{field}")
    if payload.get("reason_code") not in CONTROL_REASON_CODES:
        errors.append("invalid_control_decision_reason_code")
    return errors


def run_attribution_audit(
    plan: AttributionAuditPlan,
    *,
    invoke: AuditInvoker = invoke_subprocess,
) -> dict[str, Any]:
    _, hypothesis, diff, input_hashes = _validate_staging(plan)
    report = _base_report(plan, hypothesis, input_hashes)
    if hypothesis.get("origin") != "claim_linked":
        return _preflight_outcome(plan, report, "native_unlinked")
    if not diff.strip():
        return _preflight_outcome(plan, report, "missing_diff")
    changed_paths = _diff_paths(diff)
    if any(_metric_definition_path(path) for path in changed_paths):
        return _preflight_outcome(
            plan,
            report,
            "metric_definition_changed",
            metric_definition_changed=True,
        )
    allowed_paths = set(str(path) for path in hypothesis["allowed_edit_surface"])
    if not changed_paths or not changed_paths <= allowed_paths:
        return _preflight_outcome(plan, report, "registration_diff_mismatch")
    guard_violations = _claim_edit_guard_violations(hypothesis, diff)
    if guard_violations:
        report["guard_violations"] = guard_violations
        return _preflight_outcome(plan, report, "claim_edit_guard_violated")

    root = plan.staging_directory.expanduser().resolve()
    command, environment = build_audit_command(plan)
    result = invoke(
        command,
        cwd=root,
        env=environment,
        timeout=plan.timeout_seconds,
    )
    report.update(
        {
            "model_invocations": 1,
            "return_code": result.return_code,
            "timed_out": result.timed_out,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    )
    artifacts_after_model = {path.name for path in root.iterdir()}
    _write_logs(root, result)
    if result.return_code != 0:
        report.update(reason_code="control_process_failed", errors=["control_process_failed"])
        return _freeze_report(plan, report)
    runtime_errors = scan_log_for_model_violation(
        result.stdout + "\n" + result.stderr, plan.model
    )
    if re.search(r'"type"\s*:\s*"web_search(?:_call)?"', result.stdout + "\n" + result.stderr):
        runtime_errors.append("network_search_used")
    runtime_artifacts = sorted(
        artifacts_after_model & CONTROL_RUNTIME_DIRECTORIES
    )
    report["runtime_artifacts"] = runtime_artifacts
    allowed_artifacts = {
        *INPUT_FILES.values(),
        "control_attribution.json",
        *CONTROL_RUNTIME_DIRECTORIES,
    }
    unexpected = sorted(artifacts_after_model - allowed_artifacts)
    for name in runtime_artifacts:
        path = root / name
        try:
            valid_empty_directory = (
                path.is_dir()
                and not path.is_symlink()
                and next(path.iterdir(), None) is None
            )
        except OSError:
            valid_empty_directory = False
        if not valid_empty_directory:
            unexpected.append(name)
    unexpected.sort()
    if unexpected:
        runtime_errors.append("unexpected_control_artifact:" + ",".join(unexpected))
    current_hashes = {
        "task_contract": canonical_sha256(_load_json(root / INPUT_FILES["task_contract"])),
        "hypothesis_registration": canonical_sha256(
            _load_json(root / INPUT_FILES["hypothesis_registration"])
        ),
        "allowed_diff": _file_sha256(root / INPUT_FILES["allowed_diff"]),
    }
    if current_hashes != input_hashes:
        runtime_errors.append("audit_input_modified")
    if runtime_errors:
        report.update(reason_code="control_runtime_violation", errors=runtime_errors)
        return _freeze_report(plan, report)
    decision_path = root / "control_attribution.json"
    try:
        decision = _load_json(decision_path)
    except ValueError:
        report.update(
            reason_code="malformed_control_output",
            errors=["malformed_control_output"],
        )
        return _freeze_report(plan, report)
    decision_errors = _decision_errors(decision)
    if decision_errors:
        report.update(reason_code="malformed_control_output", errors=decision_errors)
        return _freeze_report(plan, report)
    report["control_output_sha256"] = canonical_sha256(decision)
    isolated = bool(decision["primary_claim_isolated"])
    matches = bool(decision["registration_matches_diff"])
    metric_changed = bool(decision["metric_definition_changed"])
    attributable = bool(decision["attributable"])
    logically_attributable = isolated and matches and not metric_changed
    if attributable != logically_attributable:
        report.update(
            reason_code="inconsistent_control_decision",
            errors=["inconsistent_control_decision"],
            primary_claim_isolated=isolated,
            registration_matches_diff=matches,
            metric_definition_changed=metric_changed,
        )
        return _freeze_report(plan, report)
    report.update(
        {
            "status": "ok",
            "attributable": attributable,
            "reason_code": decision["reason_code"],
            "primary_claim_isolated": isolated,
            "registration_matches_diff": matches,
            "metric_definition_changed": metric_changed,
        }
    )
    return _freeze_report(plan, report)
