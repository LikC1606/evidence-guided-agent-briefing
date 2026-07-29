#!/usr/bin/env python3
"""Run resume-safe multi-round cells for the frozen latent-prior experiment."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.run_latent_prior_agent_round import run_latent_prior_agent_round
from scripts.run_task_belief_agent_round import TaskBeliefAgentRound
from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


ARMS = {"NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED"}
FRAMEWORKS = {"deepscientist", "autoresearch"}
RUNTIME_FILES = {
    ".egab_query_stage_prompt.txt",
    ".egab_research_stage_prompt.txt",
    "evidence_queries.json",
    "retrieval_results.json",
    "startup_belief.json",
    "startup_sampling_audit.json",
    "scientific_hypothesis.json",
    "evidence_use_trace.json",
    "round_ledger.md",
    "latent_prior_agent_round_status.json",
    "plan-evidence-queries.stdout.log",
    "plan-evidence-queries.stderr.log",
    "propose-and-execute.stdout.log",
    "propose-and-execute.stderr.log",
}
ROUND_ARTIFACTS = (
    "evidence_queries.json",
    "retrieval_results.json",
    "startup_belief.json",
    "startup_sampling_audit.json",
    "scientific_hypothesis.json",
    "evidence_use_trace.json",
    "round_ledger.md",
    "public_validation_metrics.json",
)


@dataclass(frozen=True)
class LatentPriorCell:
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
    model: str = "gpt-5.4"
    reasoning_effort: str = "medium"


@dataclass(frozen=True)
class LatentPriorCampaignResources:
    campaign_root: Path
    workspace_seed: Path
    arm_bundle: Path
    codex_binary: Path
    execution_codex_home: Path
    python: Path
    deepscientist_src: Path
    deepscientist_home_root: Path
    deepscientist_home_template: Path
    autoresearch_root: Path
    remote_experiment_root: str
    agent_timeout_seconds: int = 900
    remote_timeout_seconds: int = 180


@dataclass(frozen=True)
class LatentPriorEvaluationPlan:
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


AgentRunner = Callable[[TaskBeliefAgentRound], dict[str, Any]]
EvaluationRunner = Callable[[LatentPriorEvaluationPlan], dict[str, Any]]


def _safe_relative(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe relative path: {value}")
    return path.as_posix()


def _validate_cell(cell: LatentPriorCell, resources: LatentPriorCampaignResources) -> None:
    if cell.arm not in ARMS:
        raise ValueError(f"unsupported arm: {cell.arm}")
    if cell.framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {cell.framework}")
    if cell.phase not in {"smoke", "confirmatory"}:
        raise ValueError(f"unsupported phase: {cell.phase}")
    if cell.rounds < 1 or cell.seed < 0:
        raise ValueError("rounds must be positive and seed non-negative")
    if cell.model != "gpt-5.4" or cell.reasoning_effort != "medium":
        raise ValueError("downstream cells require gpt-5.4 medium")
    if not cell.allowed_edit_surface:
        raise ValueError("allowed edit surface must not be empty")
    for relative in cell.allowed_edit_surface:
        _safe_relative(relative)
    if not math.isfinite(cell.baseline_metric):
        raise ValueError("baseline metric must be finite")
    if len(cell.evaluator_sha256) != 64:
        raise ValueError("evaluator_sha256 must be a sha256")
    if not resources.workspace_seed.is_dir() or not resources.arm_bundle.is_dir():
        raise FileNotFoundError("workspace seed and arm bundle are required")


def _cell_root(cell: LatentPriorCell, resources: LatentPriorCampaignResources) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return resources.campaign_root.expanduser().resolve() / f"cell-{digest}"


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _identity(cell: LatentPriorCell) -> dict[str, Any]:
    payload = asdict(cell)
    payload["allowed_edit_surface"] = list(cell.allowed_edit_surface)
    return payload


def _status(
    cell: LatentPriorCell,
    root: Path,
    *,
    state: str,
    completed_rounds: list[int],
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "contract_version": "egab.latent_prior_campaign.v1",
        "status": state,
        "cell_id": cell.cell_id,
        "cell_root": str(root),
        "task_id": cell.task_id,
        "framework": cell.framework,
        "arm": cell.arm,
        "seed": cell.seed,
        "round_budget": cell.rounds,
        "completed_rounds": completed_rounds,
        "baseline_metric": cell.baseline_metric,
        "counted": cell.counted,
        "automatic_retry": False,
    }
    payload.update(extra)
    return payload


def _initialize(
    cell: LatentPriorCell, resources: LatentPriorCampaignResources, root: Path
) -> tuple[Path, dict[str, Any]]:
    resources.campaign_root.mkdir(parents=True, exist_ok=True)
    status_path = root / "cell_status.json"
    if root.exists():
        manifest = _load_json(root / "cell_manifest.json")
        if manifest.get("cell") != _identity(cell):
            raise ValueError("existing cell identity does not match")
        return root / "workspace", _load_json(status_path)
    root.mkdir()
    workspace = root / "workspace"
    shutil.copytree(resources.workspace_seed.resolve(), workspace)
    for relative in cell.allowed_edit_surface:
        if not workspace.joinpath(*Path(relative).parts).is_file():
            raise FileNotFoundError(f"editable workspace file missing: {relative}")
    atomic_write_json(
        root / "cell_manifest.json",
        {
            "contract_version": "egab.latent_prior_cell.v1",
            "cell": _identity(cell),
            "workspace_seed": str(resources.workspace_seed.resolve()),
            "arm_bundle": str(resources.arm_bundle.resolve()),
        },
    )
    status = _status(cell, root, state="running", completed_rounds=[])
    atomic_write_json(status_path, status)
    return workspace, status


def _clean_workspace(workspace: Path) -> None:
    mount = workspace / "egab_belief"
    if mount.exists():
        mount.resolve().relative_to(workspace.resolve())
        shutil.rmtree(mount)
    for name in RUNTIME_FILES:
        path = workspace / name
        if path.is_file():
            path.unlink()


def startup_seed(task_id: str, framework: str, seed: int, round_index: int) -> int:
    payload = f"{task_id}|{framework}|{seed}|{round_index}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (2**31)


def _agent_job(
    cell: LatentPriorCell,
    resources: LatentPriorCampaignResources,
    workspace: Path,
    round_index: int,
) -> TaskBeliefAgentRound:
    short = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    round_identity = f"{short}-r{round_index:03d}"
    return TaskBeliefAgentRound(
        framework=cell.framework,
        arm=cell.arm,
        task_id=cell.task_id,
        round_index=round_index,
        workspace=workspace,
        treatment_bundle=resources.arm_bundle,
        allowed_edit_surface=cell.allowed_edit_surface,
        codex_binary=resources.codex_binary,
        execution_codex_home=resources.execution_codex_home,
        model=cell.model,
        reasoning_effort=cell.reasoning_effort,
        native_timeout_seconds=resources.agent_timeout_seconds,
        execution_timeout_seconds=resources.agent_timeout_seconds,
        public_validation_timeout_seconds=resources.remote_timeout_seconds,
        agent_public_evaluation_budget=2,
        python=resources.python,
        deepscientist_src=resources.deepscientist_src,
        deepscientist_home=resources.deepscientist_home_root / round_identity,
        deepscientist_home_template=resources.deepscientist_home_template,
        quest_id=f"egab-latent-{round_identity}",
        autoresearch_root=resources.autoresearch_root,
        startup_seed=startup_seed(
            cell.task_id, cell.framework, cell.seed, round_index
        ),
    )


def _evaluation_plan(
    cell: LatentPriorCell,
    resources: LatentPriorCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
) -> LatentPriorEvaluationPlan:
    return LatentPriorEvaluationPlan(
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
    )


def evaluate_remote_round(plan: LatentPriorEvaluationPlan) -> dict[str, Any]:
    remote = RemoteRoundPlan(
        experiment_root=plan.remote_experiment_root,
        task_id=plan.task_id,
        job_id=plan.cell_id,
        phase=plan.phase,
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
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("remote evaluation did not return metrics")
        actual_evaluator_sha256 = metrics.get("evaluator_sha256")
        if actual_evaluator_sha256 != plan.evaluator_sha256:
            report.update(
                {
                    "status": "failed",
                    "failure_stage": "evaluator_integrity",
                    "expected_evaluator_sha256": plan.evaluator_sha256,
                    "actual_evaluator_sha256": actual_evaluator_sha256,
                }
            )
            return report
        report["metric_key"] = plan.metric_key
        report["metric_value"] = metrics.get(plan.metric_key)
        report["evaluator_sha256"] = plan.evaluator_sha256
    return report


def _metric(report: dict[str, Any], key: str) -> float:
    value = report.get("metric_value")
    if value is None and isinstance(report.get("metrics"), dict):
        value = report["metrics"].get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("evaluation metric is missing")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("evaluation metric is non-finite")
    return value


def _freeze_round(
    cell: LatentPriorCell,
    root: Path,
    workspace: Path,
    round_index: int,
    agent_report: dict[str, Any],
    evaluation_report: dict[str, Any],
    metric_value: float,
) -> None:
    frozen = root / "rounds" / f"round_{round_index:03d}"
    frozen.mkdir(parents=True, exist_ok=False)
    missing = []
    for name in ROUND_ARTIFACTS:
        source = workspace / name
        if source.is_file():
            shutil.copy2(source, frozen / name)
        elif name not in {"public_validation_metrics.json"}:
            missing.append(name)
    if missing:
        raise FileNotFoundError("round artifacts missing: " + ", ".join(missing))
    for relative in cell.allowed_edit_surface:
        source = workspace.joinpath(*Path(relative).parts)
        destination = frozen.joinpath(*Path(relative).parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    atomic_write_json(frozen / "agent_report.json", agent_report)
    atomic_write_json(frozen / "evaluation.json", evaluation_report)
    atomic_write_json(
        frozen / "round_manifest.json",
        {
            "contract_version": "egab.latent_prior_round.v1",
            "task_id": cell.task_id,
            "framework": cell.framework,
            "arm": cell.arm,
            "seed": cell.seed,
            "round": round_index,
            "startup_seed": startup_seed(
                cell.task_id, cell.framework, cell.seed, round_index
            ),
            "metric_key": cell.metric_key,
            "metric_value": metric_value,
            "evaluator_sha256": cell.evaluator_sha256,
            "online_prior_update": False,
            "proposal_space": "open",
        },
    )


def _fail(
    cell: LatentPriorCell,
    root: Path,
    status: dict[str, Any],
    stage: str,
    error: str,
    *,
    stage_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    failed = _status(
        cell,
        root,
        state="failed",
        completed_rounds=[int(value) for value in status.get("completed_rounds", [])],
        failure_stage=stage,
        error=error,
        stage_report=stage_report,
    )
    atomic_write_json(root / "cell_status.json", failed)
    return failed


def run_cell(
    cell: LatentPriorCell,
    resources: LatentPriorCampaignResources,
    *,
    agent: AgentRunner = run_latent_prior_agent_round,
    evaluate: EvaluationRunner = evaluate_remote_round,
    max_new_rounds: int | None = None,
) -> dict[str, Any]:
    _validate_cell(cell, resources)
    root = _cell_root(cell, resources)
    workspace, status = _initialize(cell, resources, root)
    if status.get("status") in {"complete", "failed"}:
        return status
    completed = [int(value) for value in status.get("completed_rounds", [])]
    if completed != list(range(1, len(completed) + 1)):
        return _fail(cell, root, status, "resume", "non-sequential completed rounds")
    new_rounds = 0
    for round_index in range(len(completed) + 1, cell.rounds + 1):
        if max_new_rounds is not None and new_rounds >= max_new_rounds:
            return status
        try:
            _clean_workspace(workspace)
            agent_report = agent(_agent_job(cell, resources, workspace, round_index))
        except Exception as exc:
            return _fail(
                cell,
                root,
                status,
                "agent",
                f"{exc}\n{traceback.format_exc()}",
            )
        if agent_report.get("status") != "ok":
            return _fail(
                cell,
                root,
                status,
                "agent",
                "agent stage failed",
                stage_report=agent_report,
            )
        try:
            evaluation_report = evaluate(
                _evaluation_plan(cell, resources, root, workspace, round_index)
            )
            if evaluation_report.get("status") != "ok":
                return _fail(
                    cell,
                    root,
                    status,
                    "evaluator",
                    "evaluator stage failed",
                    stage_report=evaluation_report,
                )
            if evaluation_report.get("evaluator_sha256") != cell.evaluator_sha256:
                raise ValueError("evaluator hash mismatch")
            metric_value = _metric(evaluation_report, cell.metric_key)
            _freeze_round(
                cell,
                root,
                workspace,
                round_index,
                agent_report,
                evaluation_report,
                metric_value,
            )
        except Exception as exc:
            return _fail(
                cell,
                root,
                status,
                "evaluator",
                f"{exc}\n{traceback.format_exc()}",
            )
        completed.append(round_index)
        new_rounds += 1
        state = "complete" if round_index == cell.rounds else "running"
        status = _status(
            cell,
            root,
            state=state,
            completed_rounds=completed,
            last_metric=metric_value,
        )
        atomic_write_json(root / "cell_status.json", status)
    return status
