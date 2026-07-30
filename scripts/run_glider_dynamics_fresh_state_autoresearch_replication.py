#!/usr/bin/env python3
"""Freeze and run the independent glider AutoResearch replication."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_glider_dynamics_fresh_state_prior import (
    CONTRACT_VERSION as PRIOR_CONTRACT,
    EXPECTED_LITERATURE_PROBABILITY,
    FACTOR_ID,
    TASK_ID,
)
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    _execution_codex_config_sha256,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.run_task_belief_agent_round import StageInvocationResult
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


BENCHMARK_CONTRACT = "egab.open_dynamics_task.v1"
CONTRACT_NAME = "GLIDER_DYNAMICS_AUTORESEARCH_REPLICATION_CONTRACT.json"
CONTRACT_VERSION = "egab.glider_dynamics_autoresearch_replication.v1"
PROTOCOL_ID = "egab-glider-dynamics-autoresearch-replication-v1"
FRAMEWORK = "autoresearch"
SOURCE_CONTRACT_NAME = "GLIDER_DYNAMICS_FRESH_STATE_CONTRACT.json"
SOURCE_ERRATUM_NAME = "GLIDER_DYNAMICS_FRESH_STATE_AUDIT_ERRATUM.json"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STRATA = ("shared_true", "literature_only_true", "shared_false")
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
MAXIMUM_REPLICATE_ID = 100_000
DEEPSCIENTIST_ROOT = Path(r"D:\My work\DeepScientist-current")
DEEPSCIENTIST_HOME_TEMPLATE = Path(r"D:\My work\ds_local_codex_home")
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
AUTORESEARCH_ROOT = Path(r"D:\My work\external_benchmarks\autoresearch")
CONTROLLER_LABELS_RELATIVE = Path(
    "controller_private_public_evaluator/public/validation_labels.csv"
)
RUNNER_PATH = Path(__file__)
ANALYZER_PATH = Path(__file__).with_name(
    "analyze_glider_dynamics_fresh_state_autoresearch_replication.py"
)
FIXED_AGENT_PATH = Path(__file__).with_name("run_fixed_prior_agent_round.py")
FIXED_CAMPAIGN_PATH = Path(__file__).with_name("run_fixed_prior_campaign.py")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _public_evaluator_sha256(
    root: Path, *, validation_labels: Path | None = None
) -> str:
    digest = hashlib.sha256()
    for name in (
        "validate_public.py",
        "score_public.py",
        "public/validation_inputs.csv",
        "public/validation_labels.csv",
    ):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        source = (
            validation_labels
            if name == "public/validation_labels.csv" and validation_labels is not None
            else root / name
        )
        digest.update(source.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def stratum_probabilities(literature_probability: float) -> dict[str, float]:
    if not 0.5 < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    return {
        "shared_true": 0.5,
        "literature_only_true": literature_probability - 0.5,
        "shared_false": 1.0 - literature_probability,
    }


def _stratum(draw: float, literature_probability: float) -> str:
    if draw < 0.5:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"


def select_crn_replicates(
    *, task_id: str, literature_probability: float
) -> tuple[list[dict[str, object]], int]:
    counts = {name: 0 for name in STRATUM_QUOTAS}
    selected: list[dict[str, object]] = []
    for replicate_id in range(1, MAXIMUM_REPLICATE_ID + 1):
        startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "task_id": task_id,
                "framework": FRAMEWORK,
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "factor_id": FACTOR_ID,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
            }
        )
        if counts == STRATUM_QUOTAS:
            selected.sort(key=lambda row: int(row["replicate_id"]))
            return selected, replicate_id
    raise ValueError("unable to fill AutoResearch glider CRN strata")


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    replicate_id = int(row["replicate_id"])
    arm = str(row["arm"])
    return FixedPriorCell(
        cell_id=(
            f"{PROTOCOL_ID}|development|counted=true|{TASK_ID}|{FRAMEWORK}|"
            f"{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=TASK_ID,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="mean_nmse",
        baseline_metric=float(contract["baseline_public_mean_nmse"]),
        evaluator_sha256=str(contract["public_evaluator_sha256"]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def prepare(
    *, benchmark: Path, state_prior: Path, source_experiment: Path, output: Path
) -> dict[str, Any]:
    benchmark_root = benchmark.expanduser().resolve()
    prior_root = state_prior.expanduser().resolve()
    source_root = source_experiment.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    benchmark_manifest = _load(benchmark_root / "build_manifest.json")
    prior_manifest = _load(prior_root / "build_manifest.json")
    baseline_metrics = _load(
        benchmark_root / "workspace_seed" / "public_validation_metrics.json"
    )
    source_contract = _load(source_root / SOURCE_CONTRACT_NAME)
    source_erratum = _load(source_root / SOURCE_ERRATUM_NAME)
    if (
        benchmark_manifest.get("contract_version") != BENCHMARK_CONTRACT
        or benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("proposal_space") != "open"
        or not math.isfinite(float(baseline_metrics.get("mean_nmse", math.nan)))
        or baseline_metrics.get("status") != "ok"
        or benchmark_manifest.get("public_evaluator_sha256")
        != _public_evaluator_sha256(benchmark_root / "workspace_seed")
    ):
        raise ValueError("fresh glider benchmark is not reusable")
    if (
        prior_manifest.get("contract_version") != PRIOR_CONTRACT
        or prior_manifest.get("status") != "ready_for_frozen_public_development"
        or prior_manifest.get("task_id") != TASK_ID
        or prior_manifest.get("source_target_outcomes_seen") is not False
        or prior_manifest.get("hidden_outcomes_seen") is not False
        or prior_manifest.get("proposal_space") != "open"
        or prior_manifest.get("probability_visible_to_agent") is not False
    ):
        raise ValueError("fresh glider state prior is not ready")
    if (
        source_contract.get("task_id") != TASK_ID
        or source_contract.get("framework") != "deepscientist"
        or source_contract.get("hidden_evaluation_allowed") is not False
        or source_erratum.get("status")
        != "development_gate_passed_after_audit_erratum"
        or source_erratum.get("hidden_evaluation_allowed") is not False
        or source_erratum.get("confirmatory_claim_allowed") is not False
        or source_contract.get("benchmark_manifest_sha256")
        != _sha256(benchmark_root / "build_manifest.json")
        or source_contract.get("prior_manifest_sha256")
        != _sha256(prior_root / "build_manifest.json")
    ):
        raise ValueError("DeepScientist source result is not eligible for replication")
    codex = shutil.which("codex")
    python = DEEPSCIENTIST_ROOT / ".venv" / "Scripts" / "python.exe"
    required_paths = (
        ANALYZER_PATH,
        FIXED_AGENT_PATH,
        FIXED_CAMPAIGN_PATH,
        DEEPSCIENTIST_ROOT,
        DEEPSCIENTIST_HOME_TEMPLATE,
        EXECUTION_CODEX_HOME / "config.toml",
        AUTORESEARCH_ROOT,
        python,
    )
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    for path in required_paths:
        if not path.exists():
            raise FileNotFoundError(path)

    shutil.copytree(benchmark_root / "workspace_seed", destination / "workspace_seed")
    controller_labels = destination / CONTROLLER_LABELS_RELATIVE
    controller_labels.parent.mkdir(parents=True)
    agent_labels = destination / "workspace_seed" / "public" / "validation_labels.csv"
    shutil.copy2(agent_labels, controller_labels)
    agent_labels.unlink()
    for arm in ARMS:
        shutil.copytree(prior_root / "arms" / arm, destination / "arms" / TASK_ID / arm)
    provenance = destination / "provenance"
    provenance.mkdir()
    shutil.copy2(source_root / SOURCE_CONTRACT_NAME, provenance / SOURCE_CONTRACT_NAME)
    shutil.copy2(source_root / SOURCE_ERRATUM_NAME, provenance / SOURCE_ERRATUM_NAME)
    literature_probability = float(prior_manifest["literature_probability_true"])
    if abs(literature_probability - EXPECTED_LITERATURE_PROBABILITY) > 1e-12:
        raise ValueError("glider literature probability changed")
    probabilities = stratum_probabilities(literature_probability)
    selected, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID, literature_probability=literature_probability
    )
    expected_by_stratum = {
        "shared_true": {"UNIFORM_PRIOR": "true", "LITERATURE_PRIOR": "true"},
        "literature_only_true": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        },
        "shared_false": {"UNIFORM_PRIOR": "false", "LITERATURE_PRIOR": "false"},
    }
    rows: list[dict[str, Any]] = []
    order = 0
    for pair_index, frozen in enumerate(selected, start=1):
        replicate_id = int(frozen["replicate_id"])
        startup_seed = int(frozen["startup_seed"])
        stratum = str(frozen["stratum"])
        arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
        for arm in arm_order:
            prior = _load(
                destination / "arms" / TASK_ID / arm / "task_start_prior.json"
            )
            card, _ = sample_predictive_state(
                task_id=TASK_ID, seed=startup_seed, predictive_prior=prior
            )
            sampled_state = str(card["factors"][0]["sampled_state"])
            if sampled_state != expected_by_stratum[stratum][arm]:
                raise ValueError("sampled state does not match the frozen CRN stratum")
            order += 1
            rows.append(
                {
                    "order": order,
                    "pair_id": f"{TASK_ID}|replicate_id={replicate_id}",
                    "task_id": TASK_ID,
                    "framework": FRAMEWORK,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "startup_seed": startup_seed,
                    "common_random_number": frozen["common_random_number"],
                    "draw_sha256": frozen["draw_sha256"],
                    "stratum": stratum,
                    "stratum_rank": frozen["stratum_rank"],
                    "natural_stratum_probability": probabilities[stratum],
                    "pair_estimator_weight": (
                        probabilities[stratum] / STRATUM_QUOTAS[stratum]
                    ),
                    "expected_sampled_state": sampled_state,
                    "rounds": 1,
                    "counted": True,
                    "attempt": 1,
                }
            )
    codex_path = Path(codex).resolve()
    config_path = EXECUTION_CODEX_HOME / "config.toml"
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_autoresearch_replication",
        "tier": "independent_cross_framework_public_replication",
        "research_question": (
            "Does a source-derived prior-predictive task-start state improve "
            "AutoResearch's first open symbolic model under fresh framework-specific CRNs?"
        ),
        "null_hypothesis": (
            "The natural-stratum weighted paired Literature-minus-Uniform public "
            "NMSE improvement is non-positive."
        ),
        "alternative_hypothesis": (
            "The natural-stratum weighted paired Literature-minus-Uniform public "
            "NMSE improvement is positive."
        ),
        "task_id": TASK_ID,
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "rounds": 1,
        "pair_count": len(selected),
        "cell_count": len(rows),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "proposal_space": "open",
        "candidate_set_used": False,
        "controller_reranking_used": False,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "probability_visible_to_agent": False,
        "sources_downloaded_before_agent_calls": True,
        "controller_public_validation": "local_workspace_public_only",
        "hidden_evaluator_available_during_public_campaign": False,
        "agent_public_evaluation_budget": 0,
        "hidden_evaluation_allowed": False,
        "hidden_metrics_seen": False,
        "agent_workspace_validation_labels_present": False,
        "controller_validation_labels_sha256": _sha256(controller_labels),
        "automatic_retry": False,
        "development_result_not_confirmatory": True,
        "independent_cross_framework_public_replication": True,
        "source_deepscientist_outcomes_seen": True,
        "replication_crn_selection_depends_on_source_outcomes": False,
        "primary_endpoint": (
            "natural_stratum_weighted_paired_round_1_literature_minus_uniform_"
            "system_utility_nmse_improvement"
        ),
        "system_utility_definition": (
            "Uniform final public mean NMSE minus Literature final public mean NMSE; "
            "positive values favor Literature. Rejected or invalid candidates retain "
            "the controller-verified starter."
        ),
        "secondary_endpoints": [
            "discordant_stratum_nmse_improvement",
            "valid_candidate_nmse_improvement",
            "invalid_or_failed_rate_by_arm",
            "sampled_state_factor_use_by_arm",
        ],
        "estimator": {
            "formula": "sum_h p(h) * mean_pair_improvement(h)",
            "pair_improvement": "UNIFORM_PRIOR NMSE minus LITERATURE_PRIOR NMSE",
            "stratum_probabilities": probabilities,
            "stratum_quotas": dict(STRATUM_QUOTAS),
            "formal_significance_claim_allowed": False,
        },
        "public_gate": {
            "weighted_nmse_improvement_strictly_positive": True,
            "discordant_nmse_improvement_strictly_positive": True,
            "literature_invalid_or_failed_count_not_higher_than_uniform": True,
            "all_startup_state_and_public_execution_audits_pass": True,
        },
        "crn_selection_rule": (
            "Scan positive replicate IDs and retain the earliest draws filling "
            "the predeclared 3 shared-true, 2 literature-only-true, 1 shared-false quotas."
        ),
        "maximum_replicate_id_scanned": maximum_scanned,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": 0.5,
        "literature_probability_true": literature_probability,
        "baseline_public_mean_nmse": float(baseline_metrics["mean_nmse"]),
        "public_evaluator_sha256": benchmark_manifest["public_evaluator_sha256"],
        "hidden_evaluator_sha256": benchmark_manifest["evaluator_sha256"],
        "benchmark_manifest_sha256": _sha256(benchmark_root / "build_manifest.json"),
        "prior_manifest_sha256": _sha256(prior_root / "build_manifest.json"),
        "source_deepscientist_contract_sha256": _sha256(
            source_root / SOURCE_CONTRACT_NAME
        ),
        "source_deepscientist_erratum_sha256": _sha256(
            source_root / SOURCE_ERRATUM_NAME
        ),
        "copied_provenance_sha256": {
            SOURCE_CONTRACT_NAME: _sha256(provenance / SOURCE_CONTRACT_NAME),
            SOURCE_ERRATUM_NAME: _sha256(provenance / SOURCE_ERRATUM_NAME),
        },
        "workspace_seed_sha256": _tree_sha256(destination / "workspace_seed"),
        "arm_tree_sha256": {
            arm: _tree_sha256(destination / "arms" / TASK_ID / arm) for arm in ARMS
        },
        "codex_binary": str(codex_path),
        "codex_binary_sha256": _sha256(codex_path),
        "execution_codex_home": str(EXECUTION_CODEX_HOME.resolve()),
        "execution_codex_config_sha256": _execution_codex_config_sha256(config_path),
        "python": str(python.resolve()),
        "deepscientist_src": str(DEEPSCIENTIST_ROOT.resolve()),
        "deepscientist_home_template": str(DEEPSCIENTIST_HOME_TEMPLATE.resolve()),
        "autoresearch_root": str(AUTORESEARCH_ROOT.resolve()),
        "runner_script_sha256": _sha256(RUNNER_PATH),
        "analyzer_script_sha256": _sha256(ANALYZER_PATH),
        "fixed_prior_agent_round_sha256": _sha256(FIXED_AGENT_PATH),
        "fixed_prior_campaign_sha256": _sha256(FIXED_CAMPAIGN_PATH),
        "rows": rows,
    }
    atomic_write_json(destination / CONTRACT_NAME, contract)
    return contract


def evaluate_local_public_round(
    plan: FixedPriorEvaluationPlan,
    *,
    python: Path,
    validation_labels: Path | None = None,
) -> dict[str, Any]:
    if plan.phase not in {"smoke", "development"}:
        raise ValueError("fresh glider evaluation must remain public-only")
    if (
        _public_evaluator_sha256(
            plan.workspace, validation_labels=validation_labels
        )
        != plan.evaluator_sha256
    ):
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluator_integrity",
            "error": "public evaluator identity mismatch before execution",
        }
    plan.output_directory.mkdir(parents=True, exist_ok=False)
    command = [str(python), "validate_public.py"]
    environment = dict(os.environ)
    for key in (
        "DS_JUMP_PASSWORD",
        "DS_TARGET_PASSWORD",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        environment.pop(key, None)
    mounted_labels = plan.workspace / "public" / "validation_labels.csv"
    if validation_labels is not None:
        if mounted_labels.exists():
            raise ValueError("agent workspace unexpectedly contains validation labels")
        shutil.copy2(validation_labels, mounted_labels)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=plan.timeout_seconds,
            env=environment,
            cwd=plan.workspace,
        )
    finally:
        if validation_labels is not None:
            mounted_labels.unlink(missing_ok=True)
    if completed.returncode != 0:
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluation",
            "return_code": completed.returncode,
            "stdout": completed.stdout[-2000:],
            "stderr": completed.stderr[-2000:],
        }
    metrics_source = plan.workspace / "public_validation_metrics.json"
    submission_source = plan.workspace / "submission.public-validation.json"
    if not metrics_source.is_file():
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluation",
            "error": "public metrics file is missing",
            "return_code": completed.returncode,
        }
    shutil.copy2(metrics_source, plan.output_directory / "metrics.json")
    if submission_source.is_file():
        shutil.copy2(submission_source, plan.output_directory / submission_source.name)
    metrics = _load(metrics_source)
    metric = metrics.get(plan.metric_key)
    if (
        metrics.get("status") != "ok"
        or isinstance(metric, bool)
        or not isinstance(metric, (int, float))
        or not math.isfinite(float(metric))
    ):
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluator_integrity",
            "metrics": metrics,
        }
    return {
        "status": "ok",
        "evaluation_route": "local_workspace_public_only",
        "task_id": plan.task_id,
        "split": "public",
        "phase": "development",
        "round": plan.round_index,
        "metrics": metrics,
        "metric_key": plan.metric_key,
        "metric_value": metric,
        "evaluator_sha256": _public_evaluator_sha256(
            plan.workspace, validation_labels=validation_labels
        ),
        "return_code": completed.returncode,
        "stdout": completed.stdout[-2000:],
        "stderr": completed.stderr[-2000:],
    }


def _validate_frozen_execution(root: Path, contract: dict[str, Any]) -> None:
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("status") != "frozen_before_autoresearch_replication"
        or contract.get("framework") != FRAMEWORK
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("automatic_retry") is not False
    ):
        raise ValueError("fresh glider AutoResearch replication is not executable")
    frozen_files = {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_AGENT_PATH: contract["fixed_prior_agent_round_sha256"],
        FIXED_CAMPAIGN_PATH: contract["fixed_prior_campaign_sha256"],
    }
    for path, expected in frozen_files.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen execution file changed: {path.name}")
    codex = Path(str(contract["codex_binary"])).resolve()
    if _sha256(codex) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    config = Path(str(contract["execution_codex_home"])) / "config.toml"
    if _execution_codex_config_sha256(config) != contract[
        "execution_codex_config_sha256"
    ]:
        raise ValueError("stable local Codex config changed after freeze")
    for name, expected in contract["copied_provenance_sha256"].items():
        path = root / "provenance" / name
        if not path.is_file() or _sha256(path) != expected:
            raise ValueError(f"frozen replication provenance changed: {name}")
    controller_labels = root / CONTROLLER_LABELS_RELATIVE
    if (
        not controller_labels.is_file()
        or _sha256(controller_labels)
        != contract["controller_validation_labels_sha256"]
        or (root / "workspace_seed" / "public" / "validation_labels.csv").exists()
    ):
        raise ValueError("controller-private public labels are not isolated")
    if _tree_sha256(root / "workspace_seed") != contract["workspace_seed_sha256"]:
        raise ValueError("frozen replication workspace changed")
    for arm in ARMS:
        if _tree_sha256(root / "arms" / TASK_ID / arm) != contract[
            "arm_tree_sha256"
        ][arm]:
            raise ValueError(f"frozen replication arm changed: {arm}")
    if (root / "owner_eval").exists():
        raise ValueError("hidden evaluator must be absent from public campaign")


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    _validate_frozen_execution(root, contract)
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("frozen experiment rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown fresh glider AutoResearch order: {order}")
    cell = _cell(selected, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "workspace_seed",
        arm_bundle=root / "arms" / TASK_ID / cell.arm,
        codex_binary=Path(str(contract["codex_binary"])),
        execution_codex_home=Path(str(contract["execution_codex_home"])),
        python=Path(str(contract["python"])),
        deepscientist_src=Path(str(contract["deepscientist_src"])),
        deepscientist_home_root=Path(r"D:\.egabds\glider-dynamics-autoresearch"),
        deepscientist_home_template=Path(str(contract["deepscientist_home_template"])),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root=PROTOCOL_ID,
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=180,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    controller_python = Path(sys.executable).resolve()
    controller_labels = root / CONTROLLER_LABELS_RELATIVE

    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        return evaluate_local_public_round(
            plan,
            python=controller_python,
            validation_labels=controller_labels,
        )

    def agent(job: Any) -> dict[str, Any]:
        call_index = 0

        def validate(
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
                raise ValueError("local controller accepts only public validation")
            call_index += 1
            output = (
                root
                / "controller_public_validation"
                / hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
                / f"call_{call_index:02d}"
            )
            report = evaluate_local_public_round(
                FixedPriorEvaluationPlan(
                    task_id=cell.task_id,
                    cell_id=cell.cell_id,
                    phase="development",
                    round_index=1,
                    workspace=cwd,
                    output_directory=output,
                    allowed_edit_surface=cell.allowed_edit_surface,
                    metric_key=cell.metric_key,
                    evaluator_sha256=cell.evaluator_sha256,
                    remote_experiment_root=PROTOCOL_ID,
                    timeout_seconds=min(timeout, resources.remote_timeout_seconds),
                ),
                python=controller_python,
                validation_labels=controller_labels,
            )
            if report.get("status") != "ok":
                return StageInvocationResult(
                    1,
                    "",
                    json.dumps(report, ensure_ascii=True, sort_keys=True),
                    False,
                )
            return StageInvocationResult(
                0,
                json.dumps(report["metrics"], ensure_ascii=True, sort_keys=True),
                "",
                False,
            )

        return run_fixed_prior_agent_round(job, validate=validate)

    report = run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=evaluate,
        max_new_rounds=1,
    )
    ledger = {
        "contract_version": "egab.glider_dynamics_autoresearch_order.v1",
        "order": order,
        "pair_id": selected["pair_id"],
        "arm": selected["arm"],
        "status": report,
    }
    atomic_write_json(root / f"RUN_ORDER_{order:02d}.json", ledger)
    return report


def run_all(*, experiment_root: Path, maximum_workers: int = 2) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    _validate_frozen_execution(root, contract)
    if maximum_workers not in {1, 2}:
        raise ValueError("maximum_workers must be 1 or 2")
    orders = [int(row["order"]) for row in contract["rows"]]
    reports: dict[int, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=maximum_workers) as executor:
        future_by_order = {
            executor.submit(run_order, experiment_root=root, order=order): order
            for order in orders
        }
        for future in concurrent.futures.as_completed(future_by_order):
            order = future_by_order[future]
            try:
                reports[order] = future.result()
            except Exception as exc:
                reports[order] = {
                    "status": "dispatcher_failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
    summary = {
        "contract_version": "egab.glider_dynamics_autoresearch_dispatch.v1",
        "status": (
            "terminal"
            if all(
                report.get("status") in {"complete", "failed"}
                for report in reports.values()
            )
            else "dispatcher_failed"
        ),
        "maximum_workers": maximum_workers,
        "automatic_retry": False,
        "orders": [
            {"order": order, "status": reports[order].get("status")}
            for order in sorted(reports)
        ],
    }
    atomic_write_json(root / "DISPATCH_SUMMARY.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--benchmark", required=True, type=Path)
    prepare_parser.add_argument("--state-prior", required=True, type=Path)
    prepare_parser.add_argument("--source-experiment", required=True, type=Path)
    prepare_parser.add_argument("--output", required=True, type=Path)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", required=True, type=Path)
    run_parser.add_argument("--order", required=True, type=int)
    all_parser = commands.add_parser("run-all")
    all_parser.add_argument("--experiment-root", required=True, type=Path)
    all_parser.add_argument("--maximum-workers", type=int, default=2)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            benchmark=args.benchmark,
            state_prior=args.state_prior,
            source_experiment=args.source_experiment,
            output=args.output,
        )
    elif args.command == "run":
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    else:
        report = run_all(
            experiment_root=args.experiment_root,
            maximum_workers=args.maximum_workers,
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    if args.command == "prepare":
        return 0
    return 0 if report.get("status") in {"complete", "failed", "terminal"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
