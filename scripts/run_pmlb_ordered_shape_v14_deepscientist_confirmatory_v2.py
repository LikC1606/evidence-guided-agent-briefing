#!/usr/bin/env python3
"""Freeze and run the repaired public-only V14 DeepScientist CRN block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.run_pmlb_ordered_shape_v14_confirmatory import (
    ARMS,
    DS_ROOT,
    EXECUTION_CODEX_HOME,
    MODEL,
    REASONING_EFFORT,
    REMOTE_EXPERIMENT_ROOT,
    STRATA,
    _stable_codex_config_sha256,
    stratum_probabilities,
)
from scripts.startup_belief import sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


FRAMEWORK = "deepscientist"
EXECUTION_PHASE = "development"
CONTRACT_NAME = "DEEPSCIENTIST_CONFIRMATORY_V2_CONTRACT.json"
CONTRACT_VERSION = "egab.pmlb_ordered_shape_v14_deepscientist_confirmatory.v2"
AUDITOR_PATH = Path(__file__).with_name("run_fixed_prior_agent_round.py")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "confirmatory" / f"cell-{digest}"


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    arm = str(row["arm"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|confirmatory|counted=true|{task_id}|"
            f"{FRAMEWORK}|{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase=EXECUTION_PHASE,
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=float(contract["baseline_public_roc_auc"][task_id]),
        evaluator_sha256=str(contract["evaluator_sha256"][task_id]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _validate_crn(
    crn: dict[str, Any], *, task_ids: list[str]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if crn.get("status") != "frozen_before_deepscientist_treatment":
        raise ValueError("DeepScientist CRN protocol is not frozen")
    if crn.get("deepscientist_outcomes_seen") is not False:
        raise ValueError("DeepScientist CRNs were not frozen before outcomes")
    if crn.get("deepscientist_arms_executed") is not False:
        raise ValueError("DeepScientist CRNs were not frozen before treatment")
    if crn.get("framework") != FRAMEWORK:
        raise ValueError("CRN protocol belongs to another framework")
    if [str(value) for value in crn.get("task_ids", [])] != task_ids:
        raise ValueError("CRN and suite task identities disagree")
    rows = [row for row in crn.get("rows", []) if isinstance(row, dict)]
    quotas = {
        str(key): int(value)
        for key, value in crn.get("stratum_quotas_per_task", {}).items()
    }
    if set(quotas) != set(STRATA) or any(quotas[name] < 1 for name in STRATA):
        raise ValueError("each causal stratum requires a positive frozen quota")
    if len(rows) != len(task_ids) * sum(quotas.values()):
        raise ValueError("DeepScientist CRN row count is inconsistent")
    for task_id in task_ids:
        task_rows = [row for row in rows if str(row.get("task_id")) == task_id]
        counts = Counter(str(row.get("stratum")) for row in task_rows)
        if counts != Counter(quotas):
            raise ValueError(f"DeepScientist CRN quota mismatch: {task_id}")
        replicate_ids = [int(row["replicate_id"]) for row in task_rows]
        if len(replicate_ids) != len(set(replicate_ids)):
            raise ValueError(f"duplicate DeepScientist replicate: {task_id}")
    return rows, quotas


def prepare(
    *,
    suite_root: Path,
    arm_root: Path,
    frozen_crn_protocol: Path,
    excluded_pilot_analysis: Path,
    invalidated_v1_incident: Path,
    output_root: Path,
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    crn_path = frozen_crn_protocol.expanduser().resolve()
    pilot_path = excluded_pilot_analysis.expanduser().resolve()
    incident_path = invalidated_v1_incident.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)

    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    conditioned_path = suite / "ORDERED_SOURCE_CONDITIONED_PRIOR_BUILD.json"
    arm_build_path = arms / "ARM_BUILD_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    conditioned = _load(conditioned_path)
    arm_build = _load(arm_build_path)
    crn = _load(crn_path)
    pilot = _load(pilot_path)
    incident = _load(incident_path)
    if suite_manifest.get("status") != "ready_for_native_headroom":
        raise ValueError("ordered-shape suite is not frozen")
    if conditioned.get("status") != "ready":
        raise ValueError("source-conditioned prior is not ready")
    if arm_build.get("status") != "ready_for_paired_pilot":
        raise ValueError("V14 arm bundle is not ready")
    if (
        pilot.get("status") != "framework_transfer_gate_passed"
        or pilot.get("framework_transfer_gate_passed") is not True
        or pilot.get("hidden_metrics_used") is not False
        or int(pilot.get("cell_count", 0)) != 4
    ):
        raise ValueError("excluded DeepScientist pilot is not a valid public transfer pilot")
    if (
        incident.get("status") != "invalidated_before_analysis"
        or incident.get("all_v1_outcomes_excluded") is not True
        or incident.get("next_action") != "freeze_and_execute_fresh_v2_full_block"
    ):
        raise ValueError("V1 invalidation record is incomplete")

    task_ids = [str(value) for value in suite_manifest.get("task_ids", [])]
    if task_ids != [str(value) for value in arm_build.get("task_ids", [])]:
        raise ValueError("suite and arm task identities disagree")
    if len(task_ids) != 2:
        raise ValueError("full DeepScientist block requires exactly two tasks")
    crn_rows, quotas = _validate_crn(crn, task_ids=task_ids)
    literature_probability = float(crn["literature_probability_true"])
    if not math.isclose(
        literature_probability,
        float(conditioned["conditioned_probability_true"]),
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise ValueError("CRN and conditioned-prior probabilities disagree")
    probabilities = stratum_probabilities(literature_probability)

    build_manifests = {
        task_id: _load(suite / task_id / "build_manifest.json")
        for task_id in task_ids
    }
    for task_id in task_ids:
        target_seed = output / "tasks" / task_id / "workspace_seed"
        shutil.copytree(suite / task_id / "agent_seed", target_seed)
        task_contract_path = target_seed / "task_contract.json"
        task_contract = _load(task_contract_path)
        task_contract["round_budget"] = 1
        atomic_write_json(task_contract_path, task_contract)
        for arm in ARMS:
            shutil.copytree(arms / task_id / arm, output / "arms" / task_id / arm)

    expected_by_stratum = {
        "shared_true": {"UNIFORM_PRIOR": "true", "LITERATURE_PRIOR": "true"},
        "literature_only_true": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        },
        "shared_false": {"UNIFORM_PRIOR": "false", "LITERATURE_PRIOR": "false"},
    }
    rows: list[dict[str, object]] = []
    order = 0
    pair_index = 0
    replicates_per_task = sum(quotas.values())
    for replicate_rank in range(replicates_per_task):
        for task_id in task_ids:
            task_rows = sorted(
                (row for row in crn_rows if str(row.get("task_id")) == task_id),
                key=lambda row: int(row["replicate_id"]),
            )
            frozen = task_rows[replicate_rank]
            replicate_id = int(frozen["replicate_id"])
            startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
            if startup_seed != int(frozen["startup_seed"]):
                raise ValueError("frozen DeepScientist startup seed mismatch")
            stratum = str(frozen["stratum"])
            expected_states: dict[str, str] = {}
            for arm in ARMS:
                prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
                card, _ = sample_predictive_state(
                    task_id=task_id, seed=startup_seed, predictive_prior=prior
                )
                expected_states[arm] = str(card["factors"][0]["sampled_state"])
            if expected_states != expected_by_stratum[stratum]:
                raise ValueError("sampled states do not match the frozen CRN stratum")

            pair_index += 1
            arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
            pair_id = f"{task_id}|replicate_id={replicate_id}"
            pair_weight = probabilities[stratum] / quotas[stratum] / len(task_ids)
            for arm in arm_order:
                order += 1
                rows.append(
                    {
                        "order": order,
                        "pair_id": pair_id,
                        "task_id": task_id,
                        "framework": FRAMEWORK,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "startup_seed": startup_seed,
                        "common_random_number": frozen["common_random_number"],
                        "draw_sha256": frozen["draw_sha256"],
                        "stratum": stratum,
                        "stratum_rank": frozen["stratum_rank"],
                        "natural_stratum_probability": probabilities[stratum],
                        "pair_estimator_weight": pair_weight,
                        "expected_sampled_state": expected_states[arm],
                        "rounds": 1,
                        "counted": True,
                        "attempt": 1,
                        "fresh_execution_required": True,
                    }
                )

    if len(rows) != 24:
        raise ValueError("full DeepScientist block must contain exactly 24 cells")
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer_path = Path(__file__).with_name(
        "analyze_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2.py"
    )
    contract: dict[str, object] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": "pmlb-ordered-shape-v14-deepscientist-confirmatory-v2-20260724",
        "status": "frozen_before_deepscientist_confirmatory_execution",
        "tier": "main_framework_replication",
        "research_question": (
            "Does the source-conditioned task-start prior improve DeepScientist's "
            "first open hypothesis under the natural prior-predictive distribution?"
        ),
        "null_hypothesis": "The stratified marginal paired candidate AUC effect is non-positive.",
        "alternative_hypothesis": "The stratified marginal paired candidate AUC effect is positive.",
        "task_ids": task_ids,
        "task_independence_limit": (
            "The tasks are noisy and noiseless variants of one Hill-Valley dataset, "
            "so they are not independent scientific domains."
        ),
        "framework": FRAMEWORK,
        "deepscientist_profile": "egab-startup-prior-research",
        "deepscientist_workspace_mode": "copilot",
        "arms": list(ARMS),
        "replicates_per_task": replicates_per_task,
        "paired_block_count": len(rows) // 2,
        "cell_count": len(rows),
        "rounds": 1,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "execution_phase": EXECUTION_PHASE,
        "remote_evaluator_phase": "smoke",
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "primary_endpoint": "stratified_marginal_paired_candidate_public_roc_auc_delta",
        "secondary_endpoints": [
            "stratified_marginal_paired_final_public_roc_auc_delta",
            "discordant_stratum_candidate_public_roc_auc_delta",
            "same_state_conditional_candidate_public_roc_auc_delta",
            "ordered_shape_hypothesis_rate_by_state_and_arm",
            "candidate_invalid_rate_by_arm",
        ],
        "estimator": {
            "task_level": "sum_h p(h) * mean_pair_delta(task, h)",
            "overall": "mean of the two task-level estimates",
            "pair_delta": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "stratum_probabilities": probabilities,
            "stratum_quotas_per_task": quotas,
            "formal_significance_claim_allowed": False,
        },
        "confirmatory_go_gate": {
            "primary_weighted_candidate_delta_strictly_positive": True,
            "discordant_stratum_candidate_delta_strictly_positive": True,
            "literature_invalid_count_not_higher_than_uniform": True,
            "all_deepscientist_state_crn_and_stage_checks_pass": True,
            "all_cells_use_open_proposal_and_public_only_evaluation": True,
        },
        "baseline_public_roc_auc": {
            task_id: build_manifests[task_id]["baseline_metric"]["public"]
            for task_id in task_ids
        },
        "evaluator_sha256": {
            task_id: build_manifests[task_id]["evaluator_sha256"]
            for task_id in task_ids
        },
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_conditioned_prior_sha256": _sha256(conditioned_path),
        "source_arm_build_sha256": _sha256(arm_build_path),
        "source_deepscientist_crn_sha256": _sha256(crn_path),
        "excluded_deepscientist_pilot_analysis_sha256": _sha256(pilot_path),
        "invalidated_v1_incident_sha256": _sha256(incident_path),
        "v1_outputs_reused_as_v2": False,
        "pilot_outcomes_seen_before_full_block": True,
        "pilot_outputs_reused_as_confirmatory": False,
        "confirmatory_outcomes_seen": False,
        "codex_binary_sha256": _sha256(Path(codex)),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer_path),
        "fixed_prior_agent_round_sha256": _sha256(AUDITOR_PATH),
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_deepscientist_confirmatory_execution":
        raise ValueError("DeepScientist confirmatory contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist confirmatory block must remain public-only")
    if contract.get("execution_phase") != EXECUTION_PHASE:
        raise ValueError("DeepScientist confirmatory block is not on the public route")
    if contract.get("pilot_outputs_reused_as_confirmatory") is not False:
        raise ValueError("pilot output reuse is forbidden")
    if contract.get("v1_outputs_reused_as_v2") is not False:
        raise ValueError("invalidated V1 output reuse is forbidden")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("DeepScientist confirmatory runner changed after freeze")
    analyzer_path = Path(__file__).with_name(
        "analyze_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2.py"
    )
    if _sha256(analyzer_path) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist confirmatory analyzer changed after freeze")
    if _sha256(AUDITOR_PATH) != contract["fixed_prior_agent_round_sha256"]:
        raise ValueError("fixed-prior agent auditor changed after protocol freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("DeepScientist confirmatory rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown DeepScientist confirmatory order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(
                f"prior DeepScientist confirmatory cell is incomplete: {row['order']}"
            )

    cell = _cell(selected, contract)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    if _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after protocol freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("stable Codex config changed after protocol freeze")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "confirmatory",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\.egabds\pmlb-v14-ds-full-v2"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=root.name,
        agent_timeout_seconds=1200,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["deepscientist_confirmatory_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--frozen-crn-protocol", type=Path, required=True)
    prepare_parser.add_argument("--excluded-pilot-analysis", type=Path, required=True)
    prepare_parser.add_argument("--invalidated-v1-incident", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            frozen_crn_protocol=args.frozen_crn_protocol,
            excluded_pilot_analysis=args.excluded_pilot_analysis,
            invalidated_v1_incident=args.invalidated_v1_incident,
            output_root=args.output_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
