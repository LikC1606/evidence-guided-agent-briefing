#!/usr/bin/env python3
"""Freeze and run the two-task Hyperspectral sampled-state public campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.hyperspectral_spatial_contract import (
    ARMS,
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    STRATUM_QUOTAS,
    TASKS,
    TASKS_BY_ID,
    predictive_stratum,
    stratum_probabilities,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    _execution_codex_config_sha256,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "HYPERSPECTRAL_SPATIAL_STATE_CAMPAIGN_CONTRACT.json"
CONTRACT_VERSION = "egab.hyperspectral_spatial_state_campaign.v1"
PROTOCOL_ID = "egab-hyperspectral-spatial-state-v1"
ANALYSIS_NAME = "HYPERSPECTRAL_SPATIAL_STATE_PUBLIC_ANALYSIS.json"
FRAMEWORKS = ("autoresearch", "deepscientist")
TASK_ORDER = ("pavia", "salinas")
MAXIMUM_REPLICATE_ID = 100_000
RUNNER_PATH = Path(__file__)
ANALYZER_PATH = Path(__file__).with_name(
    "analyze_hyperspectral_spatial_state_campaign.py"
)
FIXED_RUNNER_PATH = Path(__file__).with_name("run_fixed_prior_agent_round.py")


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


def select_crn_replicates(
    *, task_id: str, framework: str, literature_probability: float
) -> tuple[list[dict[str, object]], int]:
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    counts = {name: 0 for name in STRATUM_QUOTAS}
    selected: list[dict[str, object]] = []
    for replicate_id in range(1, MAXIMUM_REPLICATE_ID + 1):
        startup_seed = fixed_startup_seed(task_id, framework, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = predictive_stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "task_id": task_id,
                "framework": framework,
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
    raise ValueError("unable to fill the frozen Hyperspectral CRN strata")


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    task = contract["tasks"][task_id]
    replicate_id = int(row["replicate_id"])
    arm = str(row["arm"])
    framework = str(contract["framework"])
    return FixedPriorCell(
        cell_id=(
            f"{PROTOCOL_ID}|public|{task_id}|{framework}|{arm}|"
            f"replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=framework,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="balanced_accuracy",
        baseline_metric=float(task["baseline_public_balanced_accuracy"]),
        evaluator_sha256=str(task["evaluator_sha256"]),
        counted=True,
        model=str(contract["model"]),
        reasoning_effort=str(contract["reasoning_effort"]),
    )


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "public" / f"cell-{digest}"


def _validate_autoresearch_gate(source: Path) -> dict[str, str]:
    contract_path = source / CONTRACT_NAME
    analysis_path = source / ANALYSIS_NAME
    contract = _load(contract_path)
    analysis = _load(analysis_path)
    hybrid_rate = analysis.get("mechanism_audit", {}).get(
        "literature_only_true_hybrid_rate"
    )
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("framework") != "autoresearch"
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("task_names") != list(TASK_ORDER)
        or analysis.get("status") != "public_gate_passed"
        or analysis.get("framework") != "autoresearch"
        or analysis.get("public_gate", {}).get("passed") is not True
        or analysis.get("all_candidates_valid") is not True
        or analysis.get("all_audits_passed") is not True
        or analysis.get("mechanism_audit", {}).get(
            "literature_only_true_candidates_preserve_central_spectrum"
        )
        is not True
        or not isinstance(hybrid_rate, (int, float))
        or isinstance(hybrid_rate, bool)
        or not math.isfinite(float(hybrid_rate))
        or float(hybrid_rate) < 0.5
    ):
        raise ValueError("DeepScientist requires a passed frozen AutoResearch block")
    return {
        CONTRACT_NAME: _sha256(contract_path),
        ANALYSIS_NAME: _sha256(analysis_path),
    }


def _validate_frozen_inputs(root: Path, contract: dict[str, Any]) -> None:
    for task_id, task in contract["tasks"].items():
        workspace = root / "tasks" / task_id / "workspace_seed"
        if _tree_sha256(workspace) != task["workspace_seed_sha256"]:
            raise ValueError(f"frozen workspace changed: {task_id}")
        for arm in ARMS:
            arm_root = root / "arms" / task_id / arm
            if _tree_sha256(arm_root) != task["arm_tree_sha256"][arm]:
                raise ValueError(f"frozen arm changed: {task_id}/{arm}")
    provenance = contract.get("copied_provenance_sha256", {})
    if not isinstance(provenance, dict):
        raise ValueError("frozen provenance map is invalid")
    for name, expected in provenance.items():
        path = root / "provenance" / str(name)
        if not path.is_file() or _sha256(path) != expected:
            raise ValueError(f"frozen provenance changed: {name}")


def _runtime_home_root(framework: str, experiment_root: Path) -> str:
    resolved = experiment_root.expanduser().resolve()
    block_id = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
    return f"D:/My work/.egab_hsi_{framework}_{block_id}"


def prepare(
    *,
    framework: str,
    benchmark_roots: dict[str, Path],
    prior_roots: dict[str, Path],
    execution_template: Path,
    output: Path,
    remote_root: str,
    source_autoresearch: Path | None = None,
    capacity_retry_budget: int = 0,
    capacity_retry_backoff_seconds: float = 0.0,
) -> dict[str, Any]:
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    if (
        type(capacity_retry_budget) is not int
        or capacity_retry_budget < 0
        or capacity_retry_budget > 3
    ):
        raise ValueError("capacity retry budget must be an integer from zero to three")
    if (
        type(capacity_retry_backoff_seconds) not in {int, float}
        or not math.isfinite(capacity_retry_backoff_seconds)
        or capacity_retry_backoff_seconds < 0
    ):
        raise ValueError("capacity retry backoff must be finite and non-negative")
    if framework == "autoresearch" and capacity_retry_budget:
        raise ValueError("the frozen AutoResearch block does not use capacity retry")
    if set(benchmark_roots) != set(TASK_ORDER) or set(prior_roots) != set(TASK_ORDER):
        raise ValueError("exactly the frozen Pavia and Salinas roots are required")
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not remote_root.startswith("/") or ".." in remote_root.split("/"):
        raise ValueError("remote root must be an absolute safe path")
    if not ANALYZER_PATH.is_file():
        raise FileNotFoundError(ANALYZER_PATH)
    execution = _load(execution_template.expanduser().resolve())
    if (
        execution.get("execution_model") != "gpt-5.6-terra"
        or execution.get("execution_reasoning_effort") != "medium"
    ):
        raise ValueError("unexpected frozen local-Codex execution template")

    copied_provenance: dict[str, str] = {}
    if framework == "deepscientist":
        if source_autoresearch is None:
            raise ValueError("DeepScientist preparation requires --source-autoresearch")
        source = source_autoresearch.expanduser().resolve()
        source_hashes = _validate_autoresearch_gate(source)
        provenance = destination / "provenance"
        provenance.mkdir(parents=True)
        for name, expected in source_hashes.items():
            shutil.copy2(source / name, provenance / name)
            observed = _sha256(provenance / name)
            if observed != expected:
                raise ValueError(f"copied AutoResearch provenance changed: {name}")
            copied_provenance[name] = observed
    elif source_autoresearch is not None:
        raise ValueError("AutoResearch must not depend on an earlier outcome block")

    probabilities = stratum_probabilities(LITERATURE_PROBABILITY_TRUE)
    expected_by_stratum = {
        "shared_true": {"UNIFORM_PRIOR": "true", "LITERATURE_PRIOR": "true"},
        "literature_only_true": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        },
        "shared_false": {"UNIFORM_PRIOR": "false", "LITERATURE_PRIOR": "false"},
    }
    frozen_tasks: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    order = 0
    maximum_scanned: dict[str, int] = {}
    for task_name in TASK_ORDER:
        task = TASKS[task_name]
        benchmark_root = benchmark_roots[task_name].expanduser().resolve()
        prior_root = prior_roots[task_name].expanduser().resolve()
        benchmark = _load(benchmark_root / "build_manifest.json")
        prior = _load(prior_root / "build_manifest.json")
        if (
            benchmark.get("contract_version")
            != "egab.hyperspectral_spatial_benchmark.v1"
            or benchmark.get("status")
            != "ready_for_additive_state_public_experiment"
            or benchmark.get("task_id") != task.task_id
            or benchmark.get("treatment_outcomes_seen") is not False
            or benchmark.get("hidden_baseline_computed") is not False
            or benchmark.get("hidden_treatment_metrics_seen") is not False
            or benchmark.get("target_spatial_increment_probe_computed") is not False
        ):
            raise ValueError(f"benchmark is not reusable: {task_name}")
        if (
            prior.get("contract_version") != "egab.hyperspectral_spatial_prior.v1"
            or prior.get("status") != "ready_for_frozen_public_experiment"
            or prior.get("task_id") != task.task_id
            or prior.get("factor_id") != FACTOR_ID
            or prior.get("literature_probability_true") != LITERATURE_PROBABILITY_TRUE
            or prior.get("hidden_outcomes_seen") is not False
            or prior.get("target_treatment_outcomes_seen") is not False
            or prior.get("target_spatial_increment_probe_computed") is not False
            or prior.get("target_specific_task_domain_sources_used") is not True
            or prior.get("target_labels_or_scores_used_in_prior") is not False
            or prior.get("property_is_incremental_not_exclusive") is not True
        ):
            raise ValueError(f"prior is not reusable: {task_name}")
        workspace = destination / "tasks" / task.task_id / "workspace_seed"
        shutil.copytree(benchmark_root / "agent_seed", workspace)
        for arm in ARMS:
            shutil.copytree(
                prior_root / "arms" / arm,
                destination / "arms" / task.task_id / arm,
            )
        selected, scanned = select_crn_replicates(
            task_id=task.task_id,
            framework=framework,
            literature_probability=LITERATURE_PROBABILITY_TRUE,
        )
        maximum_scanned[task.task_id] = scanned
        for pair_index, frozen in enumerate(selected, 1):
            replicate_id = int(frozen["replicate_id"])
            startup_seed = int(frozen["startup_seed"])
            stratum = str(frozen["stratum"])
            arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
            for arm in arm_order:
                predictive_prior = _load(
                    destination / "arms" / task.task_id / arm / "task_start_prior.json"
                )
                state_card, _ = sample_predictive_state(
                    task_id=task.task_id,
                    seed=startup_seed,
                    predictive_prior=predictive_prior,
                )
                sampled_state = str(state_card["factors"][0]["sampled_state"])
                if sampled_state != expected_by_stratum[stratum][arm]:
                    raise ValueError("sampled state does not match frozen CRN stratum")
                order += 1
                rows.append(
                    {
                        "order": order,
                        "task_name": task_name,
                        "task_id": task.task_id,
                        "pair_id": f"{task.task_id}|replicate_id={replicate_id}",
                        "framework": framework,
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
        frozen_tasks[task.task_id] = {
            "task_name": task_name,
            "task_id": task.task_id,
            "baseline_public_balanced_accuracy": float(benchmark["baseline_public_balanced_accuracy"]),
            "evaluator_sha256": str(benchmark["evaluator_sha256"]),
            "benchmark_manifest_sha256": _sha256(
                benchmark_root / "build_manifest.json"
            ),
            "prior_manifest_sha256": _sha256(prior_root / "build_manifest.json"),
            "workspace_seed_sha256": _tree_sha256(workspace),
            "arm_tree_sha256": {
                arm: _tree_sha256(destination / "arms" / task.task_id / arm)
                for arm in ARMS
            },
        }

    codex_path = Path(str(execution["codex_binary"])).expanduser().resolve()
    config_path = (
        Path(str(execution["execution_codex_home"])).expanduser().resolve()
        / "config.toml"
    )
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_public_agent_execution",
        "research_question": (
            "Does a task-relevant literature-derived additive property state improve "
            "the first open hyperspectral-learning hypothesis across Pavia and Salinas?"
        ),
        "null_hypothesis": "The equal-task family raw-candidate balanced accuracy effect is non-positive.",
        "alternative_hypothesis": "The equal-task family raw-candidate balanced accuracy effect is positive.",
        "framework": framework,
        "task_names": list(TASK_ORDER),
        "task_ids": [TASKS[name].task_id for name in TASK_ORDER],
        "tasks": frozen_tasks,
        "arms": list(ARMS),
        "rounds": 1,
        "pair_count_per_task": sum(STRATUM_QUOTAS.values()),
        "cell_count_per_task": 2 * sum(STRATUM_QUOTAS.values()),
        "cell_count": len(rows),
        "model": execution["execution_model"],
        "reasoning_effort": execution["execution_reasoning_effort"],
        "proposal_space": "open",
        "proposal_mechanism": "single_open_generation_without_controller_candidates",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "scientific_automatic_retry": False,
        "capacity_retry_budget": capacity_retry_budget,
        "capacity_retry_backoff_seconds": capacity_retry_backoff_seconds,
        "capacity_retry_trigger": (
            "exact capacity failure with no token usage and no scientific workspace change"
        ),
        "late_capacity_completion_policy": (
            "accept_without_new_model_call_only_after_all_stage_audits_pass"
        ),
        "target_specific_task_domain_literature_used": True,
        "target_labels_or_scores_used_in_prior": False,
        "target_spatial_increment_probe_used": False,
        "property_is_incremental_not_exclusive": True,
        "outcome_based_task_replacement_allowed": False,
        "primary_endpoint": "equal_task_mean_natural_stratum_weighted_raw_candidate_balanced_accuracy_delta",
        "raw_candidate_definition": "public_selection.candidate_metric from the single round-1 hypothesis",
        "mechanism_audit": (
            "Static AST audit of the frozen raw candidate method.py; spatial use is "
            "identified from scene, paired coordinates, or neighborhood operations, "
            "and central-spectrum preservation from band-column selection."
        ),
        "estimator": {
            "task_effect": "sum_h p(h) * mean_pair_delta(h)",
            "family_effect": "equal-weight mean of Pavia and Salinas task effects",
            "pair_delta": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "stratum_probabilities": probabilities,
            "stratum_quotas": dict(STRATUM_QUOTAS),
            "formal_significance_claim_allowed": False,
        },
        "public_gate": {
            "family_weighted_raw_candidate_delta_strictly_positive": True,
            "family_literature_only_true_delta_strictly_positive": True,
            "all_candidates_valid": True,
            "all_startup_trace_evaluator_and_frozen_input_audits_pass": True,
            "literature_only_true_candidates_preserve_central_spectrum": True,
            "literature_only_true_hybrid_rate_at_least_half": True,
            "outcome_based_task_replacement": False,
        },
        "factor_id": FACTOR_ID,
        "uniform_probability_true": 0.5,
        "literature_probability_true": LITERATURE_PROBABILITY_TRUE,
        "crn_selection_rule": (
            "Within each task and framework, scan positive replicate IDs and retain "
            "the earliest draws filling fixed 3 shared-true, 2 literature-only-true, "
            "and 1 shared-false quotas."
        ),
        "maximum_replicate_id_scanned": maximum_scanned,
        "remote_experiment_root": remote_root.rstrip("/"),
        "codex_binary": str(codex_path),
        "codex_binary_sha256": _sha256(codex_path),
        "execution_codex_home": execution["execution_codex_home"],
        "execution_codex_config_sha256": _execution_codex_config_sha256(config_path),
        "python": execution["python"],
        "deepscientist_src": execution["deepscientist_src"],
        "deepscientist_home_root": _runtime_home_root(framework, destination),
        "deepscientist_home_template": execution["deepscientist_home_template"],
        "autoresearch_root": execution["autoresearch_root"],
        "runner_script_sha256": _sha256(RUNNER_PATH),
        "analyzer_script_sha256": _sha256(ANALYZER_PATH),
        "fixed_prior_agent_round_sha256": _sha256(FIXED_RUNNER_PATH),
        "copied_provenance_sha256": copied_provenance,
        "source_autoresearch_outcomes_seen": framework == "deepscientist",
        "crn_selection_depends_on_source_outcomes": False,
        "rows": rows,
    }
    atomic_write_json(destination / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("status") != "frozen_before_public_agent_execution"
        or contract.get("framework") not in FRAMEWORKS
        or contract.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError("Hyperspectral campaign is not frozen public-only")
    for path, expected in {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_RUNNER_PATH: contract["fixed_prior_agent_round_sha256"],
    }.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen execution file changed: {path.name}")
    _validate_frozen_inputs(root, contract)
    rows = contract.get("rows")
    selected = (
        next(
            (
                row
                for row in rows
                if isinstance(row, dict) and row.get("order") == order
            ),
            None,
        )
        if isinstance(rows, list)
        else None
    )
    if selected is None:
        raise ValueError(f"unknown Hyperspectral campaign order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        status_path = _cell_root(root, _cell(row, contract)) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") not in {"complete", "failed"}:
            raise RuntimeError(f"prior campaign cell is not terminal: {row['order']}")
    for name in ("DS_JUMP_PASSWORD", "DS_TARGET_PASSWORD"):
        if not os.environ.get(name):
            raise RuntimeError(f"required remote credential is absent: {name}")
    codex_path = Path(str(contract["codex_binary"]))
    if _sha256(codex_path) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after campaign freeze")
    config_path = Path(str(contract["execution_codex_home"])) / "config.toml"
    if (
        _execution_codex_config_sha256(config_path)
        != contract["execution_codex_config_sha256"]
    ):
        raise ValueError("stable local Codex config changed after campaign freeze")
    cell = _cell(selected, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "public",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=codex_path,
        execution_codex_home=Path(str(contract["execution_codex_home"])),
        python=Path(str(contract["python"])),
        deepscientist_src=Path(str(contract["deepscientist_src"])),
        deepscientist_home_root=Path(str(contract["deepscientist_home_root"])),
        deepscientist_home_template=Path(str(contract["deepscientist_home_template"])),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root=str(contract["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
        capacity_retry_budget=int(contract.get("capacity_retry_budget", 0)),
        capacity_retry_backoff_seconds=float(
            contract.get("capacity_retry_backoff_seconds", 0.0)
        ),
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    atomic_write_json(
        root / f"RUN_ORDER_{order:02d}.json",
        {
            "contract_version": "egab.hyperspectral_spatial_run_order.v1",
            "order": order,
            "task_id": selected["task_id"],
            "pair_id": selected["pair_id"],
            "arm": selected["arm"],
            "status": report,
        },
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--framework", required=True, choices=FRAMEWORKS)
    prepare_parser.add_argument("--pavia-benchmark", required=True, type=Path)
    prepare_parser.add_argument("--pavia-prior", required=True, type=Path)
    prepare_parser.add_argument("--salinas-benchmark", required=True, type=Path)
    prepare_parser.add_argument("--salinas-prior", required=True, type=Path)
    prepare_parser.add_argument("--execution-template", required=True, type=Path)
    prepare_parser.add_argument("--output", required=True, type=Path)
    prepare_parser.add_argument("--remote-root", required=True)
    prepare_parser.add_argument("--source-autoresearch", type=Path)
    prepare_parser.add_argument("--capacity-retry-budget", type=int, default=0)
    prepare_parser.add_argument(
        "--capacity-retry-backoff-seconds", type=float, default=0.0
    )
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", required=True, type=Path)
    run_parser.add_argument("--order", required=True, type=int)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            framework=args.framework,
            benchmark_roots={
                "pavia": args.pavia_benchmark,
                "salinas": args.salinas_benchmark,
            },
            prior_roots={
                "pavia": args.pavia_prior,
                "salinas": args.salinas_prior,
            },
            execution_template=args.execution_template,
            output=args.output,
            remote_root=args.remote_root,
            source_autoresearch=args.source_autoresearch,
            capacity_retry_budget=args.capacity_retry_budget,
            capacity_retry_backoff_seconds=args.capacity_retry_backoff_seconds,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
