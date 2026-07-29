#!/usr/bin/env python3
"""Run resume-safe task-belief experiment cells without automatic repair."""

from __future__ import annotations

import copy
import difflib
import hashlib
import json
import math
import shutil
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.build_task_belief_packet import build_belief_packet, build_control_packet
from scripts.run_open_prior_agent_round import run_open_prior_agent_round
from scripts.run_task_belief_agent_round import TaskBeliefAgentRound
from scripts.run_task_belief_attribution_audit import (
    AttributionAuditPlan,
    run_attribution_audit,
)
from scripts.task_belief_contracts import (
    OBSERVATION_CONTRACT,
    UPDATE_CONTRACT,
    canonical_sha256,
    validate_belief_observation,
    validate_belief_state,
    validate_belief_update,
    validate_hypothesis_registration,
)
from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round
from scripts.update_task_beliefs import normalized_outcome_score, update_belief_state


ARMS = {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}
DYNAMIC_ARMS = {"DYNAMIC_EGAB"}
STATIC_PRIOR_ARMS = {"STATIC_EGAB", "SHUFFLED_DYNAMIC"}
EMPTY_SHA256 = "0" * 64
RUNTIME_OUTPUTS = {
    "hypothesis_registration.json",
    "open_prior_policy_trace.json",
    "round_ledger.md",
    "task_belief_agent_round_status.json",
    "propose-and-execute.stdout.log",
    "propose-and-execute.stderr.log",
}


@dataclass(frozen=True)
class TaskBeliefCell:
    cell_id: str
    task_id: str
    framework: str
    arm: str
    seed: int
    rounds: int
    phase: str
    allowed_edit_surface: tuple[str, ...]
    metric_key: str
    baseline_metric: float
    evaluator_sha256: str
    counted: bool = True
    reported_evaluator_sha256: str | None = None
    model: str = "gpt-5.4"
    reasoning_effort: str = "medium"


@dataclass(frozen=True)
class TaskBeliefCampaignResources:
    campaign_root: Path
    workspace_seed: Path
    arm_bundle: Path
    codex_binary: Path
    execution_codex_home: Path
    control_codex_home: Path
    python: Path
    deepscientist_src: Path
    deepscientist_home_root: Path
    deepscientist_home_template: Path
    autoresearch_root: Path
    remote_experiment_root: str
    agent_timeout_seconds: int = 900
    audit_timeout_seconds: int = 600
    remote_timeout_seconds: int = 120
    event_sink: Callable[[str], None] | None = None


@dataclass(frozen=True)
class TaskBeliefEvaluationPlan:
    task_id: str
    cell_id: str
    phase: str
    round_index: int
    workspace: Path
    output_directory: Path
    allowed_edit_surface: tuple[str, ...]
    metric_key: str
    evaluator_sha256: str
    remote_experiment_root: str
    timeout_seconds: int
    reported_evaluator_sha256: str | None = None


AgentRunner = Callable[[TaskBeliefAgentRound], dict[str, Any]]
AuditRunner = Callable[[AttributionAuditPlan], dict[str, Any]]
EvaluationRunner = Callable[[TaskBeliefEvaluationPlan], dict[str, Any]]


def _safe_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe relative path: {value}")
    return path.as_posix()


def _validate_cell(cell: TaskBeliefCell, resources: TaskBeliefCampaignResources) -> None:
    if cell.arm not in ARMS:
        raise ValueError(f"unsupported arm: {cell.arm}")
    if cell.framework not in {"deepscientist", "autoresearch"}:
        raise ValueError(f"unsupported framework: {cell.framework}")
    if cell.rounds < 1 or cell.seed < 0:
        raise ValueError("rounds must be positive and seed non-negative")
    if cell.model != "gpt-5.4" or cell.reasoning_effort != "medium":
        raise ValueError("downstream cells require gpt-5.4 medium")
    if not cell.allowed_edit_surface:
        raise ValueError("allowed edit surface must be non-empty")
    for path in cell.allowed_edit_surface:
        _safe_path(path)
    if not math.isfinite(cell.baseline_metric):
        raise ValueError("baseline metric must be finite")
    if len(cell.evaluator_sha256) != 64:
        raise ValueError("evaluator_sha256 is invalid")
    if (
        cell.reported_evaluator_sha256 is not None
        and len(cell.reported_evaluator_sha256) != 64
    ):
        raise ValueError("reported_evaluator_sha256 is invalid")
    if not resources.workspace_seed.is_dir() or not resources.arm_bundle.is_dir():
        raise FileNotFoundError("workspace seed and arm bundle are required")


def _cell_root(cell: TaskBeliefCell, resources: TaskBeliefCampaignResources) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return resources.campaign_root.expanduser().resolve() / f"cell-{digest}"


def _load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid JSON object required: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _emit(resources: TaskBeliefCampaignResources, value: str) -> None:
    if resources.event_sink is not None:
        resources.event_sink(value)


def _cell_identity(cell: TaskBeliefCell) -> dict[str, Any]:
    payload = asdict(cell)
    payload["allowed_edit_surface"] = list(cell.allowed_edit_surface)
    return payload


def _status_path(root: Path) -> Path:
    return root / "cell_status.json"


def _status_payload(
    cell: TaskBeliefCell,
    root: Path,
    *,
    status: str,
    completed_rounds: list[int],
    last_metric: float,
    **extra: Any,
) -> dict[str, Any]:
    canary_status = "not_applicable" if cell.counted else status
    payload: dict[str, Any] = {
        "contract_version": "egab.task_belief_campaign.v1",
        "status": status,
        "cell_id": cell.cell_id,
        "cell_root": str(root),
        "arm": cell.arm,
        "framework": cell.framework,
        "seed": cell.seed,
        "round_budget": cell.rounds,
        "completed_rounds": completed_rounds,
        "last_metric": last_metric,
        "automatic_retry": False,
        "counted": cell.counted,
        "uncounted_canary": not cell.counted,
        "primary_complete": status == "complete" and cell.counted,
        "canary_status": canary_status,
    }
    payload.update(extra)
    return payload


def _initialize_cell(
    cell: TaskBeliefCell, resources: TaskBeliefCampaignResources, root: Path
) -> tuple[Path, dict[str, Any]]:
    resources.campaign_root.mkdir(parents=True, exist_ok=True)
    if root.exists():
        manifest = _load_json(root / "cell_manifest.json")
        if manifest.get("cell") != _cell_identity(cell):
            raise ValueError("existing cell identity does not match")
        status = _load_json(_status_path(root))
        return root / "workspace", status
    root.mkdir()
    workspace = root / "workspace"
    shutil.copytree(resources.workspace_seed.expanduser().resolve(), workspace)
    if (workspace / "egab_belief").exists():
        raise ValueError("workspace seed contains a treatment mount")
    for relative in cell.allowed_edit_surface:
        if not workspace.joinpath(*Path(relative).parts).is_file():
            raise FileNotFoundError(f"editable workspace file is missing: {relative}")
    atomic_write_json(
        root / "cell_manifest.json",
        {
            "contract_version": "egab.task_belief_cell.v1",
            "cell": _cell_identity(cell),
            "workspace_seed": str(resources.workspace_seed.resolve()),
            "arm_bundle": str(resources.arm_bundle.resolve()),
        },
    )
    status = _status_payload(
        cell,
        root,
        status="running",
        completed_rounds=[],
        last_metric=cell.baseline_metric,
    )
    atomic_write_json(_status_path(root), status)
    return workspace, status


def _load_claim_inputs(
    cell: TaskBeliefCell, resources: TaskBeliefCampaignResources
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if cell.arm == "NATIVE":
        return None, None
    claims = _load_json(resources.arm_bundle / "claims.json")
    state = _load_json(resources.arm_bundle / "belief_states" / "round_000.json")
    fixture_mode = len(claims.get("claims", [])) < 5
    errors = validate_belief_state(state, claims, fixture_mode=fixture_mode)
    if errors:
        raise ValueError("invalid initial belief state: " + "; ".join(errors))
    if claims.get("task_id") != cell.task_id:
        raise ValueError("claim package task mismatch")
    return claims, state


def _display_state(state: dict[str, Any], round_before_packet: int) -> dict[str, Any]:
    displayed = copy.deepcopy(state)
    displayed["round"] = round_before_packet
    displayed["previous_state_sha256"] = (
        None if round_before_packet == 0 else canonical_sha256(state)
    )
    return displayed


def _prepare_treatment_bundle(
    cell: TaskBeliefCell,
    resources: TaskBeliefCampaignResources,
    root: Path,
    round_index: int,
    claims: dict[str, Any] | None,
    current_state: dict[str, Any] | None,
    initial_state: dict[str, Any] | None,
    available_capabilities: list[str] | None,
) -> tuple[Path, dict[str, Any]]:
    destination = root / "round_inputs" / f"round_{round_index:03d}"
    if destination.exists():
        raise FileExistsError(f"duplicate round input: {destination}")
    if cell.arm == "NATIVE":
        destination.mkdir(parents=True)
        packet = build_control_packet(cell.task_id, round_index)
        atomic_write_json(destination / "control_packet.json", packet)
        return destination, packet
    assert claims is not None and initial_state is not None
    shutil.copytree(resources.arm_bundle, destination)
    for name in ("belief_packet.json", "control_packet.json"):
        path = destination / name
        if path.exists():
            path.unlink()
    fixture_mode = len(claims["claims"]) < 5
    if cell.arm in STATIC_PRIOR_ARMS:
        packet_state = _display_state(initial_state, round_index - 1)
    else:
        assert current_state is not None
        if current_state.get("round") != round_index - 1:
            raise ValueError("stale dynamic belief state")
        packet_state = current_state
    packet = build_belief_packet(
        packet_state,
        claims,
        maximum_claims=2,
        available_capabilities=(
            None if cell.arm == "SHUFFLED_DYNAMIC" else available_capabilities
        ),
        fixture_mode=fixture_mode,
    )
    atomic_write_json(destination / "belief_packet.json", packet)
    return destination, packet


def _clean_round_workspace(workspace: Path) -> None:
    mount = workspace / "egab_belief"
    if mount.exists():
        resolved = mount.resolve()
        resolved.relative_to(workspace.resolve())
        shutil.rmtree(resolved)
    for relative in RUNTIME_OUTPUTS:
        path = workspace / relative
        if path.is_file():
            path.unlink()


def _snapshot_edits(workspace: Path, paths: tuple[str, ...]) -> dict[str, str]:
    return {
        relative: workspace.joinpath(*Path(relative).parts).read_text(
            encoding="utf-8", errors="replace"
        )
        for relative in paths
    }


def _allowed_diff(
    before: dict[str, str], workspace: Path, paths: tuple[str, ...]
) -> str:
    chunks: list[str] = []
    for relative in paths:
        after = workspace.joinpath(*Path(relative).parts).read_text(
            encoding="utf-8", errors="replace"
        )
        if before[relative] == after:
            continue
        chunks.append(f"diff --git a/{relative} b/{relative}\n")
        chunks.extend(
            difflib.unified_diff(
                before[relative].splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{relative}",
                tofile=f"b/{relative}",
            )
        )
    return "".join(chunks)


def _agent_job(
    cell: TaskBeliefCell,
    resources: TaskBeliefCampaignResources,
    workspace: Path,
    bundle: Path,
    round_index: int,
) -> TaskBeliefAgentRound:
    short = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return TaskBeliefAgentRound(
        framework=cell.framework,
        arm=cell.arm,
        task_id=cell.task_id,
        round_index=round_index,
        workspace=workspace,
        treatment_bundle=bundle,
        allowed_edit_surface=cell.allowed_edit_surface,
        codex_binary=resources.codex_binary,
        execution_codex_home=resources.execution_codex_home,
        model=cell.model,
        reasoning_effort=cell.reasoning_effort,
        native_timeout_seconds=resources.agent_timeout_seconds,
        execution_timeout_seconds=resources.agent_timeout_seconds,
        python=resources.python,
        deepscientist_src=resources.deepscientist_src,
        deepscientist_home=resources.deepscientist_home_root / short,
        deepscientist_home_template=resources.deepscientist_home_template,
        quest_id=f"egab-belief-{short}",
        autoresearch_root=resources.autoresearch_root,
    )


def _audit_plan(
    resources: TaskBeliefCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
    diff: str,
) -> AttributionAuditPlan:
    audit_root = root / "audit_inputs" / f"round_{round_index:03d}"
    audit_root.mkdir(parents=True, exist_ok=False)
    shutil.copy2(workspace / "task_contract.json", audit_root / "task_contract.json")
    shutil.copy2(
        workspace / "hypothesis_registration.json",
        audit_root / "hypothesis_registration.json",
    )
    (audit_root / "allowed_diff.patch").write_bytes(diff.encode("utf-8"))
    return AttributionAuditPlan(
        staging_directory=audit_root,
        output_path=root / "audit_outputs" / f"round_{round_index:03d}.json",
        codex_binary=resources.codex_binary,
        control_codex_home=resources.control_codex_home,
        timeout_seconds=resources.audit_timeout_seconds,
    )


def _evaluation_plan(
    cell: TaskBeliefCell,
    resources: TaskBeliefCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
) -> TaskBeliefEvaluationPlan:
    return TaskBeliefEvaluationPlan(
        task_id=cell.task_id,
        cell_id=hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16],
        phase=cell.phase,
        round_index=round_index,
        workspace=workspace,
        output_directory=root / "evaluations" / f"round_{round_index:03d}",
        allowed_edit_surface=cell.allowed_edit_surface,
        metric_key=cell.metric_key,
        evaluator_sha256=cell.evaluator_sha256,
        remote_experiment_root=resources.remote_experiment_root,
        timeout_seconds=resources.remote_timeout_seconds,
        reported_evaluator_sha256=cell.reported_evaluator_sha256,
    )


def evaluate_remote_round(plan: TaskBeliefEvaluationPlan) -> dict[str, Any]:
    phase = "confirmatory" if plan.phase == "confirmatory" else "smoke"
    remote = RemoteRoundPlan(
        experiment_root=plan.remote_experiment_root,
        task_id=plan.task_id,
        job_id=plan.cell_id,
        phase=phase,
        round_index=plan.round_index,
        local_workspace=plan.workspace,
        local_results=plan.output_directory,
        allowed_edit_surface=plan.allowed_edit_surface,
    )
    report = run_remote_round(
        remote,
        timeout=plan.timeout_seconds,
        reuse_workspace=plan.round_index > 1,
    )
    if report.get("status") == "ok":
        metrics = report.get("metrics", {})
        actual_reported_hash = (
            metrics.get("scorer_sha256") if isinstance(metrics, dict) else None
        )
        if (
            plan.reported_evaluator_sha256 is not None
            and actual_reported_hash != plan.reported_evaluator_sha256
        ):
            report.update(
                {
                    "status": "failed",
                    "failure_stage": "evaluator_integrity",
                    "expected_reported_evaluator_sha256": (
                        plan.reported_evaluator_sha256
                    ),
                    "actual_reported_evaluator_sha256": actual_reported_hash,
                }
            )
            return report
        report["metric_key"] = plan.metric_key
        report["metric_value"] = metrics.get(plan.metric_key)
        report["evaluator_sha256"] = plan.evaluator_sha256
    return report


def _metric_value(report: dict[str, Any], key: str) -> float:
    if report.get("metric_key") not in {None, key}:
        raise ValueError("evaluator metric key mismatch")
    value = report.get("metric_value")
    if value is None and isinstance(report.get("metrics"), dict):
        value = report["metrics"].get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError("evaluator metric is missing or non-finite")
    return float(value)


def _build_observation(
    cell: TaskBeliefCell,
    hypothesis: dict[str, Any],
    audit_report: dict[str, Any],
    evaluation_report: dict[str, Any],
    before: float,
    after: float,
) -> dict[str, Any]:
    if audit_report.get("metric_revealed") is not False:
        raise ValueError("attribution audit was not metric-blind")
    score = normalized_outcome_score(
        before,
        after,
        direction=str(hypothesis["predicted_direction"]),
        noise_threshold=float(hypothesis["falsification_threshold"]),
        normalization_scale=float(hypothesis["normalization_scale"]),
    )
    observation: dict[str, Any] = {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": cell.task_id,
        "round": hypothesis["round"],
        "hypothesis_id": hypothesis["hypothesis_id"],
        "primary_claim_id": hypothesis["primary_claim_id"],
        "metric_key": cell.metric_key,
        "metric_before": before,
        "metric_after": after,
        "metric_direction": hypothesis["predicted_direction"],
        "noise_threshold": hypothesis["falsification_threshold"],
        "normalization_scale": hypothesis["normalization_scale"],
        "outcome_score": score,
        "execution_status": "ok",
        "attributable": bool(audit_report.get("attributable")),
        "metric_revealed_during_audit": False,
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "attribution_audit_sha256": canonical_sha256(audit_report),
        "evaluator_sha256": evaluation_report["evaluator_sha256"],
    }
    errors = validate_belief_observation(observation)
    if errors:
        raise ValueError("invalid observation: " + "; ".join(errors))
    return observation


def _probability_for_claim(
    state: dict[str, Any] | None, primary_claim_id: object
) -> float | None:
    if state is None or not isinstance(primary_claim_id, str):
        return None
    matches = [
        row
        for row in state.get("claims", [])
        if isinstance(row, dict) and row.get("claim_id") == primary_claim_id
    ]
    return float(matches[0]["task_applicability"]) if len(matches) == 1 else None


def _no_update(
    cell: TaskBeliefCell,
    previous_state: dict[str, Any] | None,
    hypothesis: dict[str, Any],
    observation: dict[str, Any],
    *,
    advance_state: bool,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    next_state = copy.deepcopy(previous_state)
    if next_state is not None and advance_state:
        next_state["round"] = int(previous_state["round"]) + 1
        next_state["previous_state_sha256"] = canonical_sha256(previous_state)
    probability = _probability_for_claim(previous_state, hypothesis.get("primary_claim_id"))
    update: dict[str, Any] = {
        "contract_version": UPDATE_CONTRACT,
        "task_id": cell.task_id,
        "round": hypothesis["round"],
        "primary_claim_id": hypothesis.get("primary_claim_id"),
        "status": "not_updated",
        "previous_probability": probability,
        "outcome_score": observation["outcome_score"],
        "next_probability": probability,
        "previous_state_sha256": (
            canonical_sha256(previous_state) if previous_state is not None else EMPTY_SHA256
        ),
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "observation_sha256": canonical_sha256(observation),
        "next_state_sha256": (
            canonical_sha256(next_state) if next_state is not None else EMPTY_SHA256
        ),
    }
    errors = validate_belief_update(update)
    if errors:
        raise ValueError("invalid no-update record: " + "; ".join(errors))
    return next_state, update


def _next_packet(
    cell: TaskBeliefCell,
    claims: dict[str, Any] | None,
    initial_state: dict[str, Any] | None,
    next_state: dict[str, Any] | None,
    round_index: int,
    available_capabilities: list[str] | None,
) -> dict[str, Any]:
    if cell.arm == "NATIVE":
        return build_control_packet(cell.task_id, round_index + 1)
    assert claims is not None and initial_state is not None
    fixture_mode = len(claims["claims"]) < 5
    state = (
        _display_state(initial_state, round_index)
        if cell.arm in STATIC_PRIOR_ARMS
        else next_state
    )
    assert state is not None
    return build_belief_packet(
        state,
        claims,
        maximum_claims=2,
        available_capabilities=(
            None if cell.arm == "SHUFFLED_DYNAMIC" else available_capabilities
        ),
        fixture_mode=fixture_mode,
    )


def _task_available_capabilities(
    workspace: Path, *, required: bool
) -> list[str] | None:
    task = _load_json(workspace / "task_contract.json")
    raw = task.get("available_capabilities")
    if raw is None and not required:
        return None
    if not isinstance(raw, list) or not raw or not all(
        isinstance(item, str) and item.strip() for item in raw
    ):
        raise ValueError("task contract requires available_capabilities")
    return sorted({item.strip() for item in raw})


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _freeze_round(
    cell: TaskBeliefCell,
    resources: TaskBeliefCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
    agent_report: dict[str, Any],
    audit_report: dict[str, Any],
    evaluation_report: dict[str, Any],
    observation: dict[str, Any],
    update: dict[str, Any],
    next_state: dict[str, Any] | None,
    next_packet: dict[str, Any],
    previous_state: dict[str, Any] | None,
) -> Path:
    frozen = root / "rounds" / f"round_{round_index:03d}"
    if frozen.exists():
        raise FileExistsError(f"duplicate frozen round: {frozen}")
    frozen.mkdir(parents=True)
    for name in (
        "hypothesis_registration.json",
        "open_prior_policy_trace.json",
        "round_ledger.md",
    ):
        source = workspace / name
        if not source.is_file():
            raise FileNotFoundError(f"round artifact is missing: {name}")
        shutil.copy2(source, frozen / name)
    for relative in cell.allowed_edit_surface:
        source = workspace.joinpath(*Path(relative).parts)
        destination = frozen.joinpath(*Path(relative).parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    atomic_write_json(frozen / "agent_report.json", agent_report)
    atomic_write_json(frozen / "attribution_audit.json", audit_report)
    atomic_write_json(frozen / "evaluation.json", evaluation_report)
    atomic_write_json(frozen / "observation.json", observation)
    atomic_write_json(frozen / "belief_update.json", update)
    if next_state is not None:
        atomic_write_json(frozen / "next_belief_state.json", next_state)
    atomic_write_json(frozen / "next_packet.json", next_packet)
    claim_audit = resources.arm_bundle / "claim_audit.json"
    packet_name = "control_packet.json" if cell.arm == "NATIVE" else "belief_packet.json"
    startup_packet = _load_json(
        root / "round_inputs" / f"round_{round_index:03d}" / packet_name
    )
    atomic_write_json(frozen / "startup_prior_packet.json", startup_packet)
    policy_trace = _load_json(frozen / "open_prior_policy_trace.json")
    manifest = {
        "contract_version": "egab.open_prior_round.v1",
        "task_id": cell.task_id,
        "arm": cell.arm,
        "round": round_index,
        "proposal_space": "open",
        "bindings": {
            "claim_audit_sha256": (
                _file_sha256(claim_audit) if cell.arm != "NATIVE" else EMPTY_SHA256
            ),
            "previous_state_sha256": (
                canonical_sha256(previous_state)
                if previous_state is not None
                else EMPTY_SHA256
            ),
            "hypothesis_sha256": observation["hypothesis_sha256"],
            "startup_prior_packet_sha256": canonical_sha256(startup_packet),
            "open_prior_policy_trace_sha256": canonical_sha256(policy_trace),
            "attribution_audit_sha256": observation["attribution_audit_sha256"],
            "evaluator_sha256": observation["evaluator_sha256"],
            "observation_sha256": canonical_sha256(observation),
            "update_sha256": canonical_sha256(update),
            "next_packet_sha256": canonical_sha256(next_packet),
        },
    }
    atomic_write_json(frozen / "round_manifest.json", manifest)
    return frozen


def _append_history(root: Path, update: dict[str, Any]) -> None:
    path = root / "belief_history.jsonl"
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    rounds = [json.loads(line).get("round") for line in existing if line.strip()]
    if update["round"] in rounds:
        raise ValueError("duplicate belief history round")
    lines = [*existing, json.dumps(update, sort_keys=True, separators=(",", ":"))]
    temporary = path.with_name(".belief_history.jsonl.tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(path)


def _failure(
    cell: TaskBeliefCell,
    root: Path,
    status: dict[str, Any],
    stage: str,
    error: str,
    *,
    traceback_text: str | None = None,
    stage_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _status_payload(
        cell,
        root,
        status="failed",
        completed_rounds=list(status.get("completed_rounds", [])),
        last_metric=float(status.get("last_metric", cell.baseline_metric)),
        failure_stage=stage,
        error=error,
        traceback=traceback_text,
        stage_report=stage_report,
    )
    atomic_write_json(_status_path(root), payload)
    return payload


def run_cell(
    cell: TaskBeliefCell,
    resources: TaskBeliefCampaignResources,
    *,
    agent: AgentRunner = run_open_prior_agent_round,
    audit: AuditRunner = run_attribution_audit,
    evaluate: EvaluationRunner = evaluate_remote_round,
    max_new_rounds: int | None = None,
) -> dict[str, Any]:
    _validate_cell(cell, resources)
    root = _cell_root(cell, resources)
    workspace, status = _initialize_cell(cell, resources, root)
    if status.get("status") in {"complete", "failed"}:
        return status
    completed = [int(value) for value in status.get("completed_rounds", [])]
    if completed != list(range(1, len(completed) + 1)):
        return _failure(cell, root, status, "resume", "non-sequential completed rounds")
    try:
        claims, initial_state = _load_claim_inputs(cell, resources)
        available_capabilities = _task_available_capabilities(
            workspace, required=cell.arm != "NATIVE"
        )
    except Exception as exc:
        return _failure(
            cell,
            root,
            status,
            "setup",
            str(exc),
            traceback_text=traceback.format_exc(),
        )
    new_rounds = 0
    for round_index in range(len(completed) + 1, cell.rounds + 1):
        if max_new_rounds is not None and new_rounds >= max_new_rounds:
            return status
        frozen = root / "rounds" / f"round_{round_index:03d}"
        if frozen.exists():
            return _failure(cell, root, status, "resume", "duplicate round artifact")
        if cell.arm in DYNAMIC_ARMS and round_index > 1:
            current_state = _load_json(
                root
                / "rounds"
                / f"round_{round_index - 1:03d}"
                / "next_belief_state.json"
            )
        else:
            current_state = copy.deepcopy(initial_state)
        try:
            _clean_round_workspace(workspace)
            bundle, _ = _prepare_treatment_bundle(
                cell,
                resources,
                root,
                round_index,
                claims,
                current_state,
                initial_state,
                available_capabilities,
            )
            edit_before = _snapshot_edits(workspace, cell.allowed_edit_surface)
        except Exception as exc:
            return _failure(
                cell, root, status, "setup", str(exc), traceback_text=traceback.format_exc()
            )
        try:
            agent_report = agent(
                _agent_job(cell, resources, workspace, bundle, round_index)
            )
        except Exception as exc:
            return _failure(
                cell,
                root,
                status,
                "agent",
                str(exc),
                traceback_text=traceback.format_exc(),
            )
        if agent_report.get("status") != "ok":
            return _failure(
                cell, root, status, "agent", "agent stage failed", stage_report=agent_report
            )
        try:
            hypothesis = _load_json(workspace / "hypothesis_registration.json")
            errors = validate_hypothesis_registration(hypothesis)
            if errors or hypothesis.get("task_id") != cell.task_id or hypothesis.get("round") != round_index:
                raise ValueError("invalid frozen hypothesis registration")
            diff = _allowed_diff(edit_before, workspace, cell.allowed_edit_surface)
            audit_plan = _audit_plan(resources, root, workspace, round_index, diff)
            audit_report = audit(audit_plan)
        except Exception as exc:
            return _failure(
                cell,
                root,
                status,
                "audit",
                str(exc),
                traceback_text=traceback.format_exc(),
            )
        if audit_report.get("status") != "ok":
            return _failure(
                cell, root, status, "audit", "audit stage failed", stage_report=audit_report
            )
        try:
            evaluation_report = evaluate(
                _evaluation_plan(cell, resources, root, workspace, round_index)
            )
            if evaluation_report.get("status") != "ok":
                return _failure(
                    cell,
                    root,
                    status,
                    "evaluator",
                    "evaluator stage failed",
                    stage_report=evaluation_report,
                )
            if evaluation_report.get("evaluator_sha256") != cell.evaluator_sha256:
                raise ValueError("evaluator hash mismatch")
            metric_after = _metric_value(evaluation_report, cell.metric_key)
        except Exception as exc:
            return _failure(
                cell,
                root,
                status,
                "evaluator",
                str(exc),
                traceback_text=traceback.format_exc(),
            )
        try:
            metric_before = float(status["last_metric"])
            observation = _build_observation(
                cell,
                hypothesis,
                audit_report,
                evaluation_report,
                metric_before,
                metric_after,
            )
            if (
                cell.arm in DYNAMIC_ARMS
                and hypothesis.get("origin") == "claim_linked"
                and observation["attributable"] is True
            ):
                assert current_state is not None
                next_state, update = update_belief_state(
                    current_state, hypothesis, observation
                )
            elif cell.arm in DYNAMIC_ARMS:
                next_state, update = _no_update(
                    cell,
                    current_state,
                    hypothesis,
                    observation,
                    advance_state=True,
                )
            elif cell.arm in STATIC_PRIOR_ARMS:
                next_state, update = _no_update(
                    cell,
                    initial_state,
                    hypothesis,
                    observation,
                    advance_state=False,
                )
            else:
                next_state, update = _no_update(
                    cell,
                    None,
                    hypothesis,
                    observation,
                    advance_state=False,
                )
            _emit(resources, f"r{round_index}-update")
            packet = _next_packet(
                cell,
                claims,
                initial_state,
                next_state,
                round_index,
                available_capabilities,
            )
            _emit(resources, f"r{round_index}-packet")
            _freeze_round(
                cell,
                resources,
                root,
                workspace,
                round_index,
                agent_report,
                audit_report,
                evaluation_report,
                observation,
                update,
                next_state,
                packet,
                current_state if cell.arm in DYNAMIC_ARMS else initial_state,
            )
            _append_history(root, update)
        except Exception as exc:
            return _failure(
                cell,
                root,
                status,
                "update",
                str(exc),
                traceback_text=traceback.format_exc(),
            )
        completed.append(round_index)
        new_rounds += 1
        status_name = "complete" if round_index == cell.rounds else "running"
        status = _status_payload(
            cell,
            root,
            status=status_name,
            completed_rounds=completed,
            last_metric=metric_after,
        )
        atomic_write_json(_status_path(root), status)
    return status
