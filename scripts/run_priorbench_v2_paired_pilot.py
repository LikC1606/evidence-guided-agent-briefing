#!/usr/bin/env python3
"""Prepare, run, and analyze the excluded PriorBench v2 paired pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.run_fixed_prior_agent_round as fixed_runner
import scripts.run_priorbench_v1_campaign as priorbench_runner
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "PILOT_CONTRACT.json"
ANALYSIS_NAME = "PILOT_ANALYSIS.json"
CONTRACT = "egab.priorbench_v2_paired_pilot.v1"
ANALYSIS_CONTRACT = "egab.priorbench_v2_paired_pilot_analysis.v1"
TASK_IDS = ("priorbench-rule-02-v1", "priorbench-sequence-02-v1")
FRAMEWORK = "autoresearch"
ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_order(task_id: str, arm: str) -> str:
    return hashlib.sha256(
        f"priorbench-v2-paired-pilot|{task_id}|{arm}".encode("utf-8")
    ).hexdigest()


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|counted=false|{row['task_id']}|"
            f"{row['framework']}|{row['arm']}|replicate=1"
        ),
        task_id=str(row["task_id"]),
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=tuple(str(value) for value in row["allowed_edit_surface"]),
        metric_key="roc_auc",
        baseline_metric=float(row["baseline_public_roc_auc"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def _validate_superseded_failure(pilot_root: Path) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract_path = root / CONTRACT_NAME
    contract = _load(contract_path)
    first = next(row for row in contract["rows"] if int(row["order"]) == 1)
    cell = _cell(first, contract)
    cell_root = _cell_root(root, cell)
    status_path = cell_root / "cell_status.json"
    status = _load(status_path)
    stage = status.get("stage_report")
    if (
        status.get("status") != "failed"
        or status.get("failure_stage") != "agent"
        or status.get("completed_rounds") != []
        or not isinstance(stage, dict)
        or stage.get("errors") != ["undeclared_shell_command"]
        or stage.get("model_invocations") != 1
        or not isinstance(stage.get("model_tokens"), int)
        or int(stage["model_tokens"]) <= 0
    ):
        raise ValueError("superseded pilot is not the expected compliance failure")
    if (cell_root / "rounds").exists() or (
        cell_root / "workspace" / fixed_runner.CANDIDATE_EDIT_SURFACE_NAME
    ).exists():
        raise ValueError("superseded pilot reached candidate implementation")
    return {
        "root": str(root),
        "contract_sha256": _sha256(contract_path),
        "failed_status": str(status_path),
        "failed_status_sha256": _sha256(status_path),
        "failure_class": "pre_implementation_skill_resolution_compliance_failure",
        "failed_order": 1,
        "proposal_output_seen": True,
        "implementation_seen": False,
        "public_candidate_metric_seen": False,
        "hidden_metric_seen": False,
        "automatic_retry_used": False,
    }


def prepare(
    *,
    source_root: Path,
    output_root: Path,
    supersedes_pilot: Path | None = None,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    campaign_path = source / "PRIORBENCH_192_CELL_MANIFEST.json"
    baseline_path = source / "baseline_evaluations" / "PRIORBENCH_BASELINES.json"
    execution_path = source / "PRIORBENCH_EXECUTION_CONTRACT.json"
    campaign = _load(campaign_path)
    baselines = _load(baseline_path)
    execution = _load(execution_path)
    recovery = (
        _validate_superseded_failure(supersedes_pilot)
        if supersedes_pilot is not None
        else None
    )
    if campaign.get("contract_version") != "egab.priorbench_v2_campaign.v1":
        raise ValueError("paired pilot requires a frozen PriorBench v2 campaign")
    if campaign.get("prior_delivery_mode") != "full_probability_distribution":
        raise ValueError("paired pilot requires full-distribution priors")
    if execution.get("status") != "frozen_before_first_counted_agent_call":
        raise ValueError("source execution environment is not frozen")
    package_root = Path(str(campaign["package_root"])).resolve()
    baseline_rows = {str(row["task_id"]): row for row in baselines["tasks"]}
    campaign_rows = {
        (str(row["task_id"]), str(row["framework"]), str(row["arm"])): row
        for row in campaign["cells"]
        if int(row["replicate_id"]) == 1
    }

    rows: list[dict[str, Any]] = []
    for task_id in TASK_IDS:
        baseline = baseline_rows[task_id]
        task_contract = _load(package_root / task_id / "agent_seed" / "task_contract.json")
        shutil.copytree(
            package_root / task_id / "agent_seed",
            output / "tasks" / task_id / "workspace_seed",
        )
        for arm in ARMS:
            source_row = campaign_rows[(task_id, FRAMEWORK, arm)]
            shutil.copytree(
                package_root / str(source_row["arm_bundle_path"]),
                output / "arms" / task_id / arm,
            )
            rows.append(
                {
                    "task_id": task_id,
                    "framework": FRAMEWORK,
                    "arm": arm,
                    "replicate_id": 1,
                    "rounds": 1,
                    "counted": False,
                    "allowed_edit_surface": task_contract["allowed_edit_surface"],
                    "baseline_public_roc_auc": baseline["public"]["roc_auc"],
                    "evaluator_sha256": baseline["evaluator_sha256"],
                    "source_cell_id": source_row["cell_id"],
                    "source_arm_manifest_sha256": source_row["arm_manifest_sha256"],
                    "prior_delivery_mode": "full_probability_distribution",
                }
            )
    ordered = sorted(rows, key=lambda row: _stable_order(str(row["task_id"]), str(row["arm"])))
    for order, row in enumerate(ordered, start=1):
        row["order"] = order
    contract = {
        "contract_version": CONTRACT,
        "protocol_id": (
            "priorbench-v2-full-distribution-paired-pilot-r2-20260726"
            if recovery is not None
            else "priorbench-v2-full-distribution-paired-pilot-20260726"
        ),
        "pilot_root": str(output),
        "status": "frozen_before_development_execution",
        "tier": "auxiliary_development_mechanism_pilot",
        "confirmatory_claim_allowed": False,
        "task_selection": (
            "Two previously observed PB1 tasks selected for public-only development "
            "because their frozen starters have the most optimization headroom."
        ),
        "research_question": (
            "Does an agent-visible reference-class probability distribution change "
            "open hypothesis generation and improve first-round public ROC-AUC over "
            "the matched uniform-probability control?"
        ),
        "task_ids": list(TASK_IDS),
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "rounds": 1,
        "primary_endpoint": "mean_paired_raw_candidate_public_roc_auc_delta",
        "go_gate": (
            "All four cells valid; hypotheses differ within both pairs; mean "
            "Literature-minus-Uniform raw candidate public ROC-AUC is positive; "
            "and Literature wins on at least one task."
        ),
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "supersedes_pre_implementation_failure": recovery,
        "task_or_arm_selection_changed_after_failure": False,
        "target_model_calls_expected": len(rows) * 2,
        "source_campaign_sha256": _sha256(campaign_path),
        "source_baselines_sha256": _sha256(baseline_path),
        "source_execution_contract_sha256": _sha256(execution_path),
        "source_package_root": str(package_root),
        "codex_binary": execution["codex_binary"],
        "codex_binary_sha256": execution["codex_binary_sha256"],
        "execution_codex_home": execution["execution_codex_home"],
        "execution_codex_config_sha256": execution[
            "execution_codex_config_sha256"
        ],
        "deepscientist_root": execution["deepscientist_root"],
        "deepscientist_python": execution["deepscientist_python"],
        "deepscientist_source_tree_sha256": execution[
            "deepscientist_source_tree_sha256"
        ],
        "deepscientist_home_template": execution["deepscientist_home_template"],
        "deepscientist_template_config_sha256": execution[
            "deepscientist_template_config_sha256"
        ],
        "autoresearch_root": execution["autoresearch_root"],
        "owner_python": execution["owner_python"],
        "owner_timeout_seconds": execution["owner_timeout_seconds"],
        "runner_script_sha256": _sha256(Path(__file__)),
        "rows": ordered,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def _validate_frozen_runtime(contract: dict[str, Any]) -> None:
    if contract.get("status") != "frozen_before_development_execution":
        raise ValueError("paired pilot contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("paired pilot must remain public-only")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("paired pilot runner changed after protocol freeze")
    if _sha256(Path(str(contract["codex_binary"]))) != contract[
        "codex_binary_sha256"
    ]:
        raise ValueError("local Codex binary changed after pilot freeze")
    execution_home = Path(str(contract["execution_codex_home"]))
    if priorbench_runner.campaign_runner._execution_codex_config_sha256(
        execution_home / "config.toml"
    ) != contract["execution_codex_config_sha256"]:
        raise ValueError("Codex configuration changed after pilot freeze")
    deepscientist_root = Path(str(contract["deepscientist_root"]))
    if priorbench_runner._deepscientist_tree_sha256(deepscientist_root) != contract[
        "deepscientist_source_tree_sha256"
    ]:
        raise ValueError("DeepScientist source changed after pilot freeze")
    template = Path(str(contract["deepscientist_home_template"]))
    if priorbench_runner._template_config_sha256(template) != contract[
        "deepscientist_template_config_sha256"
    ]:
        raise ValueError("DeepScientist template changed after pilot freeze")
    for row in contract["rows"]:
        arm_manifest = (
            Path(str(contract["pilot_root"]))
            / "arms"
            / str(row["task_id"])
            / str(row["arm"])
            / "arm_manifest.json"
        )
        if _sha256(arm_manifest) != row["source_arm_manifest_sha256"]:
            raise ValueError("paired pilot arm bundle changed after freeze")


def run_order(*, pilot_root: Path, order: int) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    _validate_frozen_runtime(contract)
    selected = next((row for row in contract["rows"] if row["order"] == order), None)
    if selected is None:
        raise ValueError(f"unknown paired pilot order: {order}")
    for row in contract["rows"]:
        if int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior paired pilot cell is incomplete: {row['order']}")

    cell = _cell(selected, contract)
    cell_root = _cell_root(root, cell)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(str(contract["codex_binary"])),
        execution_codex_home=Path(str(contract["execution_codex_home"])),
        python=Path(str(contract["deepscientist_python"])),
        deepscientist_src=Path(str(contract["deepscientist_root"])),
        deepscientist_home_root=root / "runtime" / "deepscientist_homes",
        deepscientist_home_template=Path(str(contract["deepscientist_home_template"])),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root="local-owner-public-only",
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=int(contract["owner_timeout_seconds"]),
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
        stage_cooldown_seconds=0.0,
        round_cooldown_seconds=0.0,
    )
    observed: dict[str, Any] = {}

    def agent(job):
        report = fixed_runner.run_fixed_prior_agent_round(
            job,
            validate=priorbench_runner._public_validator(
                contract=contract,
                package_root=Path(str(contract["source_package_root"])),
                cell=cell,
                cell_root=cell_root,
                round_index=job.round_index,
            ),
            stage_cooldown_seconds=0.0,
        )
        observed["agent_report"] = report
        return report

    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        del plan
        report = observed.get("agent_report")
        selection = report.get("public_selection") if isinstance(report, dict) else None
        if not isinstance(selection, dict):
            raise ValueError("paired pilot agent report lacks public selection")
        candidate = selection.get("candidate_metric")
        candidate_valid = (
            not isinstance(candidate, bool) and isinstance(candidate, (int, float))
        )
        metric = float(candidate) if candidate_valid else cell.baseline_metric
        return {
            "contract_version": "egab.priorbench_v2_paired_public_evaluation.v1",
            "status": "ok",
            "task_id": cell.task_id,
            "cell_id": cell.cell_id,
            "round": 1,
            "phase": "development",
            "metric_key": "roc_auc",
            "metric_value": metric,
            "evaluator_sha256": cell.evaluator_sha256,
            "hidden_metrics_used": False,
            "metrics": {
                "roc_auc": metric,
                "raw_candidate_public_roc_auc": (
                    float(candidate) if candidate_valid else None
                ),
                "raw_candidate_invalid": not candidate_valid,
            },
        }

    report = run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=evaluate,
        max_new_rounds=1,
    )
    return {**report, "pilot_order": order}


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def analyze(*, pilot_root: Path) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    cells: list[dict[str, Any]] = []
    for row in contract["rows"]:
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        evaluation = _load(cell_root / "rounds" / "round_001" / "evaluation.json")
        hypothesis_path = cell_root / "rounds" / "round_001" / "scientific_hypothesis.json"
        hypothesis = _load(hypothesis_path)
        trace = _load(cell_root / "rounds" / "round_001" / "evidence_use_trace.json")
        errors: list[str] = []
        if status.get("status") != "complete":
            errors.append("cell_not_complete")
        if evaluation.get("hidden_metrics_used") is not False:
            errors.append("hidden_metric_used")
        metric = _finite(evaluation.get("metric_value"), "candidate public ROC-AUC")
        cells.append(
            {
                "task_id": row["task_id"],
                "arm": row["arm"],
                "candidate_public_roc_auc": metric,
                "candidate_valid": not errors,
                "errors": errors,
                "hypothesis_sha256": _sha256(hypothesis_path),
                "hypothesis": hypothesis,
                "prior_decision": trace.get("prior_decision"),
                "property_ids_used": trace.get("property_ids_used"),
            }
        )
    pairs: list[dict[str, Any]] = []
    for task_id in TASK_IDS:
        by_arm = {
            str(row["arm"]): row for row in cells if row["task_id"] == task_id
        }
        if set(by_arm) != set(ARMS):
            raise ValueError(f"paired pilot arm set is incomplete: {task_id}")
        literature = by_arm["LITERATURE_PRIOR"]
        uniform = by_arm["UNIFORM_PRIOR"]
        pairs.append(
            {
                "task_id": task_id,
                "literature_candidate_public_roc_auc": literature[
                    "candidate_public_roc_auc"
                ],
                "uniform_candidate_public_roc_auc": uniform[
                    "candidate_public_roc_auc"
                ],
                "delta": literature["candidate_public_roc_auc"]
                - uniform["candidate_public_roc_auc"],
                "hypotheses_distinct": literature["hypothesis_sha256"]
                != uniform["hypothesis_sha256"],
            }
        )
    mean_delta = sum(float(row["delta"]) for row in pairs) / len(pairs)
    all_valid = all(bool(row["candidate_valid"]) for row in cells)
    all_distinct = all(bool(row["hypotheses_distinct"]) for row in pairs)
    win_count = sum(float(row["delta"]) > 0.0 for row in pairs)
    gate = all_valid and all_distinct and mean_delta > 0.0 and win_count >= 1
    result = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "mechanism_gate_passed" if gate else "mechanism_gate_failed",
        "tier": contract["tier"],
        "confirmatory_claim_allowed": False,
        "cell_count": len(cells),
        "pair_count": len(pairs),
        "mean_paired_delta": mean_delta,
        "win_count": win_count,
        "all_candidates_valid": all_valid,
        "all_hypotheses_distinct": all_distinct,
        "hidden_metrics_used": False,
        "mechanism_gate_passed": gate,
        "pairs": pairs,
        "cells": cells,
        "source_contract_sha256": _sha256(root / CONTRACT_NAME),
    }
    atomic_write_json(root / ANALYSIS_NAME, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--source-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    prepare_parser.add_argument("--supersedes-pilot", type=Path)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--pilot-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    analyze_parser = commands.add_parser("analyze")
    analyze_parser.add_argument("--pilot-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            source_root=args.source_root,
            output_root=args.output_root,
            supersedes_pilot=args.supersedes_pilot,
        )
    elif args.command == "run":
        report = run_order(pilot_root=args.pilot_root, order=args.order)
    else:
        report = analyze(pilot_root=args.pilot_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
