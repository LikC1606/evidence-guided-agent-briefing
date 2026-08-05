#!/usr/bin/env python3
"""Run resumable V3 fixed-prior cells with frozen cross-round identities."""

from __future__ import annotations

import hashlib
import inspect
import json
import math
import re
import shutil
import time
import traceback
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import scripts.run_fixed_prior_agent_round as fixed_runner
import scripts.run_task_belief_agent_round as task_belief_runner
import scripts.run_task_prior_agent_round as task_prior_runner
import scripts.check_model_contract as model_contract
from scripts.generate_fixed_prior_arms import SUPPORTED_ARMS
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_task_belief_agent_round import StageInvocationResult, TaskBeliefAgentRound
from scripts.task_prior_contracts import atomic_write_json
from scripts import task_prior_remote_controller as remote_controller
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


ARMS = set(SUPPORTED_ARMS)
FRAMEWORKS = {"deepscientist", "autoresearch"}
RUNTIME_FILES = {
    fixed_runner.PROPOSAL_PROMPT_NAME,
    fixed_runner.IMPLEMENTATION_PROMPT_NAME,
    fixed_runner.REPAIR_PROMPT_NAME,
    "evidence_packet.json",
    "evidence_store.json",
    "evidence_store",
    "factor_decision_bridge.json",
    "task_start_prior.json",
    fixed_runner.PREDICTIVE_STATE_CARD_NAME,
    fixed_runner.DECISION_STARTUP_CONTEXT_NAME,
    fixed_runner.LEGACY_STARTUP_DRAW_NAME,
    "public_feedback.json",
    "scientific_hypothesis.json",
    "evidence_use_trace.json",
    fixed_runner.EVIDENCE_TRACE_CORRECTION_NAME,
    fixed_runner.IMPLEMENTATION_TRACE_NAME,
    "round_ledger.md",
    "fixed_prior_agent_round_status.json",
    f"{fixed_runner.PROPOSAL_STAGE}.stdout.log",
    f"{fixed_runner.PROPOSAL_STAGE}.stderr.log",
    f"{fixed_runner.IMPLEMENTATION_STAGE}.stdout.log",
    f"{fixed_runner.IMPLEMENTATION_STAGE}.stderr.log",
    f"{fixed_runner.REPAIR_STAGE}.stdout.log",
    f"{fixed_runner.REPAIR_STAGE}.stderr.log",
    "public_validation_metrics.json",
    "submission.public-validation.csv",
    "submission.public-validation.json",
    fixed_runner.CANDIDATE_EDIT_SURFACE_NAME,
    fixed_runner.INITIAL_CANDIDATE_EDIT_SURFACE_NAME,
}
OPTIONAL_ROUND_ARTIFACTS = {
    "evidence_packet.json",
    "task_start_prior.json",
    fixed_runner.PREDICTIVE_STATE_CARD_NAME,
    fixed_runner.DECISION_STARTUP_CONTEXT_NAME,
    fixed_runner.EVIDENCE_TRACE_CORRECTION_NAME,
    "public_validation_metrics.json",
    "submission.public-validation.csv",
    "submission.public-validation.json",
    fixed_runner.REPAIR_PROMPT_NAME,
    f"{fixed_runner.REPAIR_STAGE}.stdout.log",
    f"{fixed_runner.REPAIR_STAGE}.stderr.log",
}
REQUIRED_ROUND_ARTIFACTS = {
    fixed_runner.PROPOSAL_PROMPT_NAME,
    fixed_runner.IMPLEMENTATION_PROMPT_NAME,
    "public_feedback.json",
    "public_history.json",
    "scientific_hypothesis.json",
    "evidence_use_trace.json",
    fixed_runner.IMPLEMENTATION_TRACE_NAME,
    "round_ledger.md",
    "fixed_prior_agent_round_status.json",
}
REQUIRED_ROUND_DIRECTORIES = {fixed_runner.CANDIDATE_EDIT_SURFACE_NAME}
OPTIONAL_ROUND_DIRECTORIES = {fixed_runner.INITIAL_CANDIDATE_EDIT_SURFACE_NAME}
IDENTITY_FIELDS = (
    "evidence_packet_sha256",
    "task_start_prior_sha256",
    "startup_draw_sha256",
    "startup_prior_context_sha256",
    "factor_text_sha256",
    "reference_cases_sha256",
    "predictive_prior_sha256",
    "scope_audit_sha256",
    "posterior_audit_sha256",
    "visible_observations_sha256",
    "likelihood_calibration_sha256",
    "benchmark_admission_sha256",
    "evidence_store_sha256",
    "decision_bridge_sha256",
    "admission_audit_sha256",
    "runner_code_sha256",
    "campaign_code_sha256",
    "prompt_template_sha256",
    "open_proposal_skill_sha256",
    "environment_contract_sha256",
)


@dataclass(frozen=True)
class FixedPriorCell:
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
    model: str = fixed_runner.FIXED_PRIOR_EXECUTION_MODEL
    reasoning_effort: str = fixed_runner.FIXED_PRIOR_REASONING_EFFORT


@dataclass(frozen=True)
class FixedPriorCampaignResources:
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
    remote_job_namespace: str = ""
    agent_timeout_seconds: int = 900
    remote_timeout_seconds: int = 180
    controller_public_validation: bool = False
    agent_public_evaluation_budget: int = 2
    stage_cooldown_seconds: float = 0.0
    round_cooldown_seconds: float = 0.0
    capacity_retry_budget: int = 0
    capacity_retry_backoff_seconds: float = 0.0
    metric_blind_repair_budget: int = 0


@dataclass(frozen=True)
class FixedPriorEvaluationPlan:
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
EvaluationRunner = Callable[[FixedPriorEvaluationPlan], dict[str, Any]]


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _runner_code_sha256() -> str:
    modules = {
        "check_model_contract": model_contract,
        "run_fixed_prior_agent_round": fixed_runner,
        "run_task_belief_agent_round": task_belief_runner,
        "run_task_prior_agent_round": task_prior_runner,
    }
    payload = {}
    for name, module in modules.items():
        assert module.__file__ is not None
        payload[name] = hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
    return _canonical_sha256(payload)


def _campaign_code_sha256() -> str:
    assert remote_controller.__file__ is not None
    return _canonical_sha256(
        {
            "run_fixed_prior_campaign": hashlib.sha256(
                Path(__file__).read_bytes()
            ).hexdigest(),
            "task_prior_remote_controller": hashlib.sha256(
                Path(remote_controller.__file__).read_bytes()
            ).hexdigest(),
        }
    )


def _prompt_template_sha256() -> str:
    source = "\n".join(
        inspect.getsource(function)
        for function in (
            fixed_runner._agent_prior_context,
            fixed_runner._proposal_instructions,
            fixed_runner._implementation_instructions,
            fixed_runner._proposal_context,
            fixed_runner._implementation_context,
            fixed_runner.render_fixed_prior_prompt,
        )
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def fixed_startup_seed(task_id: str, framework: str, replicate_id: int) -> int:
    payload = f"{task_id}|{framework}|{replicate_id}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (2**31)


def _execution_codex_config_sha256(config_path: Path) -> str | None:
    """Hash stable Codex settings while ignoring runtime-managed project trust."""
    if not config_path.is_file():
        return None
    raw = config_path.read_bytes()
    try:
        config = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return hashlib.sha256(raw).hexdigest()
    stable_config = {
        key: value for key, value in config.items() if key != "projects"
    }
    return _canonical_sha256(stable_config)


def _environment_contract_sha256(
    cell: FixedPriorCell, resources: FixedPriorCampaignResources
) -> str:
    config_path = resources.execution_codex_home.expanduser().resolve() / "config.toml"
    config_sha256 = _execution_codex_config_sha256(config_path)
    return _canonical_sha256(
        {
            "framework": cell.framework,
            "model": cell.model,
            "reasoning_effort": cell.reasoning_effort,
            "codex_binary": str(resources.codex_binary),
            "python": str(resources.python),
            "deepscientist_src": str(resources.deepscientist_src),
            "agent_timeout_seconds": resources.agent_timeout_seconds,
            "remote_timeout_seconds": resources.remote_timeout_seconds,
            "controller_public_validation": resources.controller_public_validation,
            "agent_public_evaluation_budget": resources.agent_public_evaluation_budget,
            "stage_cooldown_seconds": resources.stage_cooldown_seconds,
            "round_cooldown_seconds": resources.round_cooldown_seconds,
            "capacity_retry_budget": resources.capacity_retry_budget,
            "capacity_retry_backoff_seconds": resources.capacity_retry_backoff_seconds,
            "metric_blind_repair_budget": resources.metric_blind_repair_budget,
            "remote_job_namespace": resources.remote_job_namespace,
            "execution_codex_config_sha256": config_sha256,
        }
    )


def _safe_relative(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe relative path: {value}")
    return path.as_posix()


def _validate_cell(
    cell: FixedPriorCell, resources: FixedPriorCampaignResources
) -> None:
    if cell.arm not in ARMS:
        raise ValueError(f"unsupported fixed-prior arm: {cell.arm}")
    if cell.framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {cell.framework}")
    if cell.phase not in {"smoke", "development", "confirmatory"}:
        raise ValueError(f"unsupported phase: {cell.phase}")
    if cell.counted and cell.phase != "confirmatory":
        raise ValueError("counted fixed-prior cells must be confirmatory")
    if cell.rounds < 1 or cell.seed < 0:
        raise ValueError("rounds must be positive and seed non-negative")
    if (
        cell.model != fixed_runner.FIXED_PRIOR_EXECUTION_MODEL
        or cell.reasoning_effort != fixed_runner.FIXED_PRIOR_REASONING_EFFORT
    ):
        raise ValueError(
            "fixed-prior cells require "
            f"{fixed_runner.FIXED_PRIOR_EXECUTION_MODEL} "
            f"{fixed_runner.FIXED_PRIOR_REASONING_EFFORT}"
        )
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
    if (
        type(resources.metric_blind_repair_budget) is not int
        or resources.metric_blind_repair_budget not in {0, 1}
    ):
        raise ValueError("metric-blind repair budget must be zero or one")
    if cell.phase == "confirmatory" and resources.metric_blind_repair_budget != 0:
        raise ValueError(
            "confirmatory fixed-prior cells require metric-blind repair budget zero"
        )
    contract = _load_json(resources.workspace_seed / "task_contract.json")
    declared_round_budget = contract.get("round_budget")
    if contract.get("contract_version") == "egab.priorbench_v1_task.v1":
        main_budget = contract.get("main_round_budget")
        maximum_budget = contract.get("maximum_persistence_round_budget")
        declared_round_budget = main_budget if cell.rounds == 1 else maximum_budget
    if declared_round_budget != cell.rounds:
        raise ValueError("cell round budget does not match the frozen task contract")
    if not 0 <= resources.agent_public_evaluation_budget <= 10:
        raise ValueError("agent public evaluation budget must be in [0, 10]")
    if (
        not math.isfinite(resources.stage_cooldown_seconds)
        or resources.stage_cooldown_seconds < 0
        or not math.isfinite(resources.round_cooldown_seconds)
        or resources.round_cooldown_seconds < 0
    ):
        raise ValueError("fixed-prior cooldowns must be finite and non-negative")
    if resources.remote_job_namespace and re.fullmatch(
        r"[A-Za-z0-9._-]+", resources.remote_job_namespace
    ) is None:
        raise ValueError("remote job namespace is unsafe")


def _cell_root(cell: FixedPriorCell, resources: FixedPriorCampaignResources) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return resources.campaign_root.expanduser().resolve() / f"cell-{digest}"


def _remote_cell_id(
    cell: FixedPriorCell, resources: FixedPriorCampaignResources
) -> str:
    identity = cell.cell_id
    if resources.remote_job_namespace:
        identity = f"{resources.remote_job_namespace}\0{identity}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _identity(cell: FixedPriorCell) -> dict[str, Any]:
    payload = asdict(cell)
    payload["allowed_edit_surface"] = list(cell.allowed_edit_surface)
    return payload


def _status(
    cell: FixedPriorCell,
    root: Path,
    *,
    state: str,
    completed_rounds: list[int],
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "contract_version": "egab.fixed_prior_campaign.v1",
        "status": state,
        "cell_id": cell.cell_id,
        "cell_root": str(root),
        "task_id": cell.task_id,
        "framework": cell.framework,
        "arm": cell.arm,
        "seed": cell.seed,
        "replicate_id": cell.seed,
        "model_sampling_seed": None,
        "round_budget": cell.rounds,
        "completed_rounds": completed_rounds,
        "baseline_metric": cell.baseline_metric,
        "counted": cell.counted,
        "automatic_retry": False,
    }
    payload.update(extra)
    return payload


def _initialize(
    cell: FixedPriorCell, resources: FixedPriorCampaignResources, root: Path
) -> tuple[Path, dict[str, Any]]:
    resources.campaign_root.mkdir(parents=True, exist_ok=True)
    status_path = root / "cell_status.json"
    if root.exists():
        manifest = _load_json(root / "cell_manifest.json")
        if manifest.get("cell") != _identity(cell):
            raise ValueError("existing fixed-prior cell identity does not match")
        if manifest.get("remote_job_namespace", "") != resources.remote_job_namespace:
            raise ValueError("existing fixed-prior remote namespace does not match")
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
            "contract_version": "egab.fixed_prior_cell.v1",
            "cell": _identity(cell),
            "replicate_id": cell.seed,
            "model_sampling_seed": None,
            "workspace_seed": str(resources.workspace_seed.resolve()),
            "arm_bundle": str(resources.arm_bundle.resolve()),
            "remote_job_namespace": resources.remote_job_namespace,
            "stage_cooldown_seconds": resources.stage_cooldown_seconds,
            "round_cooldown_seconds": resources.round_cooldown_seconds,
            "metric_blind_repair_budget": resources.metric_blind_repair_budget,
        },
    )
    status = _status(cell, root, state="running", completed_rounds=[])
    atomic_write_json(status_path, status)
    return workspace, status


def _clean_workspace(workspace: Path) -> None:
    for name in RUNTIME_FILES:
        path = workspace / name
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)


def _agent_job(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    workspace: Path,
    round_index: int,
) -> TaskBeliefAgentRound:
    short = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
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
        execution_timeout_seconds=resources.agent_timeout_seconds,
        public_validation_timeout_seconds=resources.remote_timeout_seconds,
        agent_public_evaluation_budget=resources.agent_public_evaluation_budget,
        python=resources.python,
        deepscientist_src=resources.deepscientist_src,
        deepscientist_home=resources.deepscientist_home_root / short,
        deepscientist_home_template=resources.deepscientist_home_template,
        quest_id=f"egab-fixed-{short}",
        autoresearch_root=resources.autoresearch_root,
        startup_seed=fixed_startup_seed(cell.task_id, cell.framework, cell.seed),
    )


def _evaluation_plan(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
) -> FixedPriorEvaluationPlan:
    phase = cell.phase
    if cell.phase == "confirmatory" and round_index < cell.rounds:
        phase = "development"
    return FixedPriorEvaluationPlan(
        task_id=cell.task_id,
        cell_id=_remote_cell_id(cell, resources),
        phase=phase,
        round_index=round_index,
        workspace=workspace,
        output_directory=root / "evaluations" / f"round_{round_index:03d}",
        allowed_edit_surface=cell.allowed_edit_surface,
        metric_key=cell.metric_key,
        evaluator_sha256=cell.evaluator_sha256,
        remote_experiment_root=resources.remote_experiment_root,
        timeout_seconds=resources.remote_timeout_seconds,
    )


def _controller_public_validation_invoker(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    root: Path,
    round_index: int,
) -> Callable[..., StageInvocationResult]:
    call_index = 0

    def invoke(
        command: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        timeout: int,
        stage: str,
    ) -> StageInvocationResult:
        nonlocal call_index
        del command, env
        if stage != "public-validation":
            raise ValueError("controller validation invoker only accepts public-validation")
        call_index += 1
        short = _remote_cell_id(cell, resources)
        job_id = f"{short}-pv-r{round_index:03d}-c{call_index:02d}"
        output = (
            root
            / "controller_public_validation"
            / f"round_{round_index:03d}"
            / f"call_{call_index:02d}"
        )
        report = run_remote_round(
            RemoteRoundPlan(
                experiment_root=resources.remote_experiment_root,
                task_id=cell.task_id,
                job_id=job_id,
                phase="development",
                round_index=1,
                local_workspace=cwd,
                local_results=output,
                allowed_edit_surface=cell.allowed_edit_surface,
            ),
            timeout=min(timeout, resources.remote_timeout_seconds),
            reuse_workspace=False,
        )
        if report.get("status") != "ok":
            return StageInvocationResult(
                1,
                "",
                json.dumps(report, ensure_ascii=True, sort_keys=True),
                report.get("evaluation", {}).get("return_code") == 124
                if isinstance(report.get("evaluation"), dict)
                else False,
            )
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("controller public validation returned no metrics")
        if metrics.get("evaluator_sha256") != cell.evaluator_sha256:
            raise ValueError("controller public validation evaluator hash mismatch")
        return StageInvocationResult(
            0,
            json.dumps(metrics, ensure_ascii=True, sort_keys=True),
            "",
            False,
        )

    return invoke


def evaluate_remote_round(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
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
        actual_hash = metrics.get("evaluator_sha256")
        if actual_hash != plan.evaluator_sha256:
            report.update(
                {
                    "status": "failed",
                    "failure_stage": "evaluator_integrity",
                    "expected_evaluator_sha256": plan.evaluator_sha256,
                    "actual_evaluator_sha256": actual_hash,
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
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("evaluation metric is non-finite")
    return number


def _fixed_identity(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    agent_report: dict[str, Any],
) -> dict[str, object]:
    return {
        "evidence_packet_sha256": agent_report.get("evidence_packet_sha256"),
        "task_start_prior_sha256": agent_report.get("task_start_prior_sha256"),
        "startup_draw_sha256": agent_report.get("startup_draw_sha256"),
        "startup_prior_context_sha256": agent_report.get(
            "startup_prior_context_sha256"
        ),
        "factor_text_sha256": agent_report.get("factor_text_sha256"),
        "reference_cases_sha256": agent_report.get("reference_cases_sha256"),
        "predictive_prior_sha256": agent_report.get("predictive_prior_sha256"),
        "scope_audit_sha256": agent_report.get("scope_audit_sha256"),
        "posterior_audit_sha256": agent_report.get("posterior_audit_sha256"),
        "visible_observations_sha256": agent_report.get("visible_observations_sha256"),
        "likelihood_calibration_sha256": agent_report.get("likelihood_calibration_sha256"),
        "benchmark_admission_sha256": agent_report.get("benchmark_admission_sha256"),
        "evidence_store_sha256": agent_report.get("evidence_store_sha256"),
        "decision_bridge_sha256": agent_report.get("decision_bridge_sha256"),
        "admission_audit_sha256": agent_report.get("admission_audit_sha256"),
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "open_proposal_skill_sha256": agent_report.get(
            "open_proposal_skill_sha256", fixed_runner.OPEN_PROPOSAL_SKILL_SHA256
        ),
        "environment_contract_sha256": _environment_contract_sha256(cell, resources),
    }


def _freeze_round(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    root: Path,
    workspace: Path,
    round_index: int,
    agent_report: dict[str, Any],
    evaluation_report: dict[str, Any],
    metric_value: float,
) -> None:
    identity = _fixed_identity(cell, resources, agent_report)
    previous_path = root / "rounds" / f"round_{round_index - 1:03d}" / "round_manifest.json"
    if previous_path.is_file():
        previous = _load_json(previous_path)
        changed = [field for field in IDENTITY_FIELDS if previous.get(field) != identity[field]]
        if changed:
            raise ValueError(
                "fixed task-start identity changed across rounds: " + ", ".join(changed)
            )
    frozen = root / "rounds" / f"round_{round_index:03d}"
    frozen.mkdir(parents=True, exist_ok=False)
    missing = []
    for name in sorted(REQUIRED_ROUND_ARTIFACTS | OPTIONAL_ROUND_ARTIFACTS):
        source = workspace / name
        if source.is_file():
            shutil.copy2(source, frozen / name)
        elif name in REQUIRED_ROUND_ARTIFACTS:
            missing.append(name)
    if missing:
        raise FileNotFoundError("fixed-prior round artifacts missing: " + ", ".join(missing))
    for name in sorted(REQUIRED_ROUND_DIRECTORIES):
        source = workspace / name
        if not source.is_dir():
            raise FileNotFoundError(f"fixed-prior round directory missing: {name}")
        shutil.copytree(source, frozen / name)
    for name in sorted(OPTIONAL_ROUND_DIRECTORIES):
        source = workspace / name
        if source.is_dir():
            shutil.copytree(source, frozen / name)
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
            "contract_version": "egab.fixed_prior_round.v1",
            "task_id": cell.task_id,
            "framework": cell.framework,
            "arm": cell.arm,
            "seed": cell.seed,
            "replicate_id": cell.seed,
            "model_sampling_seed": None,
            "startup_seed": agent_report.get("startup_seed"),
            "startup_sampled_true_ids": agent_report.get("startup_sampled_true_ids", []),
            "startup_sampled_false_ids": agent_report.get("startup_sampled_false_ids", []),
            "startup_state_card_contract": agent_report.get(
                "startup_state_card_contract"
            ),
            "startup_private_audit_contract": agent_report.get(
                "startup_private_audit_contract"
            ),
            "prior_conditioning_mode": agent_report.get("prior_conditioning_mode"),
            "round": round_index,
            "metric_key": cell.metric_key,
            "metric_value": metric_value,
            "evaluator_sha256": cell.evaluator_sha256,
            "online_prior_update": False,
            "proposal_space": "open",
            "prompt_sha256": agent_report.get("prompt_sha256"),
            **identity,
        },
    )


def _fail(
    cell: FixedPriorCell,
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


def run_fixed_cell(
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    *,
    agent: AgentRunner | None = None,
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
        if new_rounds > 0 and resources.round_cooldown_seconds > 0:
            time.sleep(resources.round_cooldown_seconds)
        try:
            _clean_workspace(workspace)
            job = _agent_job(cell, resources, workspace, round_index)
            if agent is not None:
                agent_report = agent(job)
            elif resources.controller_public_validation:
                agent_report = run_fixed_prior_agent_round(
                    job,
                    validate=_controller_public_validation_invoker(
                        cell, resources, root, round_index
                    ),
                    stage_cooldown_seconds=resources.stage_cooldown_seconds,
                    capacity_retry_budget=resources.capacity_retry_budget,
                    capacity_retry_backoff_seconds=(
                        resources.capacity_retry_backoff_seconds
                    ),
                    metric_blind_repair_budget=(
                        resources.metric_blind_repair_budget
                    ),
                )
            else:
                agent_report = run_fixed_prior_agent_round(
                    job,
                    stage_cooldown_seconds=resources.stage_cooldown_seconds,
                    capacity_retry_budget=resources.capacity_retry_budget,
                    capacity_retry_backoff_seconds=(
                        resources.capacity_retry_backoff_seconds
                    ),
                    metric_blind_repair_budget=(
                        resources.metric_blind_repair_budget
                    ),
                )
        except Exception as exc:
            return _fail(cell, root, status, "agent", f"{exc}\n{traceback.format_exc()}")
        if agent_report.get("status") != "ok":
            return _fail(
                cell,
                root,
                status,
                "agent",
                "fixed-prior agent stage failed",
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
                resources,
                root,
                workspace,
                round_index,
                agent_report,
                evaluation_report,
                metric_value,
            )
        except Exception as exc:
            return _fail(
                cell, root, status, "evaluator", f"{exc}\n{traceback.format_exc()}"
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
