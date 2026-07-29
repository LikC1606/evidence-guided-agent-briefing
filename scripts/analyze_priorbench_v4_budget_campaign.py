#!/usr/bin/env python3
"""Freeze and apply the PriorBench-v4 budget pilot analysis contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_priorbench_v4_budget_campaign import CAMPAIGN_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


PLAN_CONTRACT = "egab.priorbench_v4_budget_analysis_plan.v1"
ANALYSIS_CONTRACT = "egab.priorbench_v4_budget_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze_plan(*, campaign_path: Path, output: Path) -> dict[str, object]:
    campaign_file = campaign_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    campaign = _load(campaign_file)
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v4 budget campaign contract")
    if campaign.get("target_agent_calls_seen") is not False:
        raise ValueError("analysis plan must precede target agent calls")
    if campaign.get("target_metrics_computed") is not False:
        raise ValueError("analysis plan must precede target metrics")
    report = {
        "contract_version": PLAN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "campaign_sha256": _sha256(campaign_file),
        "analyzer_sha256": _sha256(Path(__file__).resolve()),
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "estimator": "equal_weight_mean_of_four_task_arm_mean_differences",
        "replicates_per_task_arm": 2,
        "raw_candidate_invalid_policy": "frozen_starter_hidden_roc_auc_itt_fallback",
        "infrastructure_failure_policy": (
            "frozen_starter_hidden_roc_auc_itt_fallback_with_failure_reported"
        ),
        "cell_exclusion_allowed": False,
        "task_exclusion_allowed": False,
        "state_exclusion_allowed": False,
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "secondary_comparisons": [
            "LITERATURE_PRIOR_minus_NATIVE",
            "EVIDENCE_ONLY_minus_NATIVE",
        ],
        "pilot_gate": campaign["pilot_gate"],
        "inferential_claim_allowed": False,
        "next_action_if_passed": "run_same_frozen_tasks_with_deepscientist",
        "next_action_if_failed": (
            "diagnose_without_reusing_tasks_for_repaired_efficacy"
        ),
    }
    atomic_write_json(destination, report)
    return report


def _cell_root(run_root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return run_root / "cells" / f"cell-{digest}"


def analyze(
    *, campaign_path: Path, plan_path: Path, run_root: Path
) -> dict[str, object]:
    campaign_file = campaign_path.expanduser().resolve()
    plan_file = plan_path.expanduser().resolve()
    root = run_root.expanduser().resolve()
    campaign = _load(campaign_file)
    plan = _load(plan_file)
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v4 budget campaign contract")
    if plan.get("contract_version") != PLAN_CONTRACT:
        raise ValueError("invalid PriorBench-v4 budget analysis plan")
    if plan.get("campaign_sha256") != _sha256(campaign_file):
        raise ValueError("analysis plan is not bound to the campaign")
    if plan.get("analyzer_sha256") != _sha256(Path(__file__).resolve()):
        raise ValueError("frozen PriorBench-v4 budget analyzer changed")
    ledger = _load(root / "PRIORBENCH_V4_BUDGET_RUN_LEDGER.json")
    ledger_by_id = {str(row["cell_id"]): row for row in ledger["cells"]}
    cells: list[dict[str, object]] = []
    for row in campaign["cells"]:
        cell_id = str(row["cell_id"])
        ledger_row = ledger_by_id.get(cell_id, {})
        complete = ledger_row.get("status", {}).get("status") == "complete"
        evaluation_path = (
            _cell_root(root, cell_id) / "rounds" / "round_001" / "evaluation.json"
        )
        evaluation = (
            _load(evaluation_path) if complete and evaluation_path.is_file() else {}
        )
        metric = evaluation.get("metric_value")
        infrastructure_failure = not complete
        if isinstance(metric, bool) or not isinstance(metric, (int, float)):
            metric = float(row["baseline_metric"])
            infrastructure_failure = True
        raw_invalid = bool(
            evaluation.get("metrics", {}).get("raw_candidate_invalid", False)
        )
        cells.append(
            {
                "execution_order": row["execution_order"],
                "cell_id": cell_id,
                "task_id": row["task_id"],
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "primary_metric": float(metric),
                "baseline_metric": float(row["baseline_metric"]),
                "raw_candidate_invalid": raw_invalid,
                "infrastructure_failure": infrastructure_failure,
                "itt_fallback": raw_invalid or infrastructure_failure,
            }
        )
    if len(cells) != int(campaign["cell_count"]):
        raise ValueError("PriorBench-v4 budget analysis cell count mismatch")

    task_rows: list[dict[str, object]] = []
    task_ids = sorted({str(row["task_id"]) for row in cells})
    if len(task_ids) != 4:
        raise ValueError("PriorBench-v4 budget analysis requires four tasks")
    for task_id in task_ids:
        means: dict[str, float] = {}
        values: dict[str, list[float]] = {}
        for arm in campaign["arms"]:
            arm_task_values = [
                float(row["primary_metric"])
                for row in cells
                if row["task_id"] == task_id and row["arm"] == arm
            ]
            if len(arm_task_values) != int(campaign["replicates_per_task_arm"]):
                raise ValueError("PriorBench-v4 task-arm replicate count mismatch")
            values[arm] = arm_task_values
            means[arm] = statistics.fmean(arm_task_values)
        task_rows.append(
            {
                "task_id": task_id,
                "arm_values": values,
                "arm_means": means,
                "literature_minus_uniform": means["LITERATURE_PRIOR"]
                - means["UNIFORM_PRIOR"],
                "literature_minus_native": means["LITERATURE_PRIOR"]
                - means["NATIVE"],
                "evidence_minus_native": means["EVIDENCE_ONLY"] - means["NATIVE"],
            }
        )
    literature_minus_uniform = statistics.fmean(
        float(row["literature_minus_uniform"]) for row in task_rows
    )
    literature_minus_native = statistics.fmean(
        float(row["literature_minus_native"]) for row in task_rows
    )
    evidence_minus_native = statistics.fmean(
        float(row["evidence_minus_native"]) for row in task_rows
    )
    invalid_rates = {
        arm: sum(
            row["raw_candidate_invalid"] or row["infrastructure_failure"]
            for row in cells
            if row["arm"] == arm
        )
        / sum(row["arm"] == arm for row in cells)
        for arm in campaign["arms"]
    }
    positive_task_count = sum(
        float(row["literature_minus_uniform"]) > 0 for row in task_rows
    )
    checks = {
        "literature_minus_uniform_mean_positive": literature_minus_uniform > 0,
        "literature_minus_native_mean_positive": literature_minus_native > 0,
        "positive_task_count_for_literature_minus_uniform": positive_task_count
        >= int(
            plan["pilot_gate"][
                "positive_task_count_for_literature_minus_uniform"
            ]
        ),
        "literature_invalid_rate_minus_uniform_at_most": (
            invalid_rates["LITERATURE_PRIOR"] - invalid_rates["UNIFORM_PRIOR"]
            <= float(
                plan["pilot_gate"][
                    "literature_invalid_rate_minus_uniform_at_most"
                ]
            )
        ),
    }
    return {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "campaign_sha256": _sha256(campaign_file),
        "analysis_plan_sha256": _sha256(plan_file),
        "cell_count": len(cells),
        "literature_minus_uniform": literature_minus_uniform,
        "literature_minus_native": literature_minus_native,
        "evidence_minus_native": evidence_minus_native,
        "positive_task_count_literature_minus_uniform": positive_task_count,
        "invalid_or_failure_rates": invalid_rates,
        "infrastructure_failure_count": sum(
            row["infrastructure_failure"] for row in cells
        ),
        "raw_candidate_invalid_count": sum(
            row["raw_candidate_invalid"] for row in cells
        ),
        "pilot_gate_checks": checks,
        "pilot_gate_passed": all(checks.values()),
        "inferential_claim_allowed": False,
        "tasks": task_rows,
        "cells": cells,
        "next_action": (
            plan["next_action_if_passed"]
            if all(checks.values())
            else plan["next_action_if_failed"]
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    freeze = subparsers.add_parser("freeze-plan")
    freeze.add_argument("--campaign", type=Path, required=True)
    freeze.add_argument("--output", type=Path, required=True)
    run = subparsers.add_parser("analyze")
    run.add_argument("--campaign", type=Path, required=True)
    run.add_argument("--plan", type=Path, required=True)
    run.add_argument("--run-root", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze-plan":
        report = freeze_plan(campaign_path=args.campaign, output=args.output)
    else:
        destination = args.output.expanduser().resolve()
        if destination.exists():
            raise FileExistsError(destination)
        report = analyze(
            campaign_path=args.campaign,
            plan_path=args.plan,
            run_root=args.run_root,
        )
        atomic_write_json(destination, report)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
