#!/usr/bin/env python3
"""Analyze paired hidden outcomes from the frozen PMLB GAMETES V13 pilot."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


PRIMARY_COMPARISONS = (
    ("LITERATURE_PRIOR", "NATIVE"),
    ("LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    ("EVIDENCE_ONLY", "NATIVE"),
    ("LITERATURE_PRIOR", "EVIDENCE_ONLY"),
)
SELECTED_ROLES = ("selected_round1", "selected_round2", "selected_round3")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _mean(values: list[float]) -> float:
    if not values:
        raise ValueError("cannot average an empty list")
    return float(statistics.fmean(values))


def analyze(*, freeze_root: Path, execution_root: Path, output: Path) -> dict[str, Any]:
    frozen = freeze_root.expanduser().resolve()
    executed = execution_root.expanduser().resolve()
    plan = _load(frozen / "HIDDEN_CONFIRMATORY_PLAN.json")
    audit = _load(executed / "HIDDEN_EXECUTION_AUDIT.json")
    if (
        plan.get("status") != "frozen"
        or audit.get("status") != "complete"
        or audit.get("model_calls") != 0
        or audit.get("row_count") != plan.get("row_count")
    ):
        raise ValueError("hidden freeze or execution is incomplete")
    audit_rows = audit.get("rows")
    if not isinstance(audit_rows, list):
        raise ValueError("hidden execution rows are missing")
    metrics_by_job: dict[str, dict[str, Any]] = {}
    for row in audit_rows:
        metrics = _load(Path(str(row["metrics_path"])))
        score = metrics.get("roc_auc")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"non-finite hidden score: {row['hidden_job_id']}")
        metrics_by_job[str(row["hidden_job_id"])] = metrics
    if len(metrics_by_job) != plan.get("row_count"):
        raise ValueError("hidden execution job IDs are not unique")

    baselines: dict[str, float] = {}
    observations: list[dict[str, Any]] = []
    plan_rows = plan.get("rows")
    if not isinstance(plan_rows, list):
        raise ValueError("hidden plan rows are missing")
    for row in plan_rows:
        metrics = metrics_by_job[str(row["hidden_job_id"])]
        score = float(metrics["roc_auc"])
        if row["kind"] == "baseline":
            baselines[str(row["task_id"])] = score
            continue
        task_id = str(row["task_id"])
        baseline = baselines.get(task_id)
        if baseline is None:
            raise ValueError(f"baseline precedes no trajectory rows for {task_id}")
        denominator = 1.0 - baseline
        if denominator <= 0:
            raise ValueError(f"invalid hidden baseline for normalization: {task_id}")
        observations.append(
            {
                "task_id": task_id,
                "arm": row["arm"],
                "replicate_id": int(row["replicate_id"]),
                "method_role": row["method_role"],
                "hidden_roc_auc": score,
                "hidden_normalized_improvement": (score - baseline) / denominator,
                "submission_status": metrics.get("status"),
                "submission_valid": metrics.get("submission_valid"),
                "method_sha256": row["method_sha256"],
                "source_cell_id": row.get("source_cell_id"),
                "round1_hypothesis_id": row.get("round1_hypothesis_id"),
                "round1_hypothesis_statement": row.get("round1_hypothesis_statement"),
                "round1_prior_decision": row.get("round1_prior_decision"),
                "round1_property_ids_used": row.get("round1_property_ids_used"),
            }
        )
    expected_observations = len(plan["task_ids"]) * len(plan["arms"]) * 3 * 4
    if len(observations) != expected_observations:
        raise ValueError("hidden trajectory observation count changed")
    index = {
        (row["task_id"], row["arm"], row["replicate_id"], row["method_role"]): row
        for row in observations
    }
    if len(index) != len(observations):
        raise ValueError("duplicate hidden trajectory observations")

    raw_summary: dict[str, dict[str, Any]] = {}
    fallback_summary: dict[str, dict[str, Any]] = {}
    endpoint_summary: dict[str, dict[str, Any]] = {}
    curves: dict[str, dict[str, Any]] = {}
    route_diversity: dict[str, dict[str, Any]] = {}
    for task_id in plan["task_ids"]:
        raw_summary[task_id] = {}
        fallback_summary[task_id] = {}
        endpoint_summary[task_id] = {}
        curves[task_id] = {}
        route_diversity[task_id] = {}
        for arm in plan["arms"]:
            raw = [
                index[(task_id, arm, replicate, "raw_round1_candidate")]
                for replicate in (1, 2, 3)
            ]
            fallback = [
                index[(task_id, arm, replicate, "selected_round1")]
                for replicate in (1, 2, 3)
            ]
            endpoint = [
                index[(task_id, arm, replicate, "selected_round3")]
                for replicate in (1, 2, 3)
            ]
            raw_summary[task_id][arm] = {
                "mean_hidden_roc_auc": _mean([row["hidden_roc_auc"] for row in raw]),
                "mean_hidden_normalized_improvement": _mean(
                    [row["hidden_normalized_improvement"] for row in raw]
                ),
                "invalid_count": sum(not bool(row["submission_valid"]) for row in raw),
            }
            fallback_summary[task_id][arm] = {
                "mean_hidden_roc_auc": _mean(
                    [row["hidden_roc_auc"] for row in fallback]
                ),
                "mean_hidden_normalized_improvement": _mean(
                    [row["hidden_normalized_improvement"] for row in fallback]
                ),
            }
            endpoint_summary[task_id][arm] = {
                "mean_hidden_roc_auc": _mean(
                    [row["hidden_roc_auc"] for row in endpoint]
                ),
                "mean_hidden_normalized_improvement": _mean(
                    [row["hidden_normalized_improvement"] for row in endpoint]
                ),
            }
            per_round = []
            for role in SELECTED_ROLES:
                values = [
                    index[(task_id, arm, replicate, role)]["hidden_roc_auc"]
                    for replicate in (1, 2, 3)
                ]
                per_round.append(_mean(values))
            best_so_far = [
                max(
                    index[(task_id, arm, replicate, role)]["hidden_roc_auc"]
                    for role in SELECTED_ROLES
                )
                for replicate in (1, 2, 3)
            ]
            curves[task_id][arm] = {
                "mean_selected_hidden_roc_auc_by_round": per_round,
                "mean_three_round_best_so_far_hidden_roc_auc": _mean(best_so_far),
            }
            hypothesis_ids = {
                str(row["round1_hypothesis_id"])
                for row in raw
                if row.get("round1_hypothesis_id")
            }
            route_diversity[task_id][arm] = {
                "unique_round1_hypothesis_count": len(hypothesis_ids),
                "replicate_count": 3,
                "all_literature_traces_use_prior": (
                    all(
                        row.get("round1_prior_decision") in {"used", "modified"}
                        and bool(row.get("round1_property_ids_used"))
                        for row in raw
                    )
                    if arm == "LITERATURE_PRIOR"
                    else None
                ),
            }

    comparisons: dict[str, dict[str, Any]] = {}
    task_gates: dict[str, dict[str, Any]] = {}
    for task_id in plan["task_ids"]:
        task_gates[task_id] = {}
        for treatment, control in PRIMARY_COMPARISONS:
            differences = [
                index[(task_id, treatment, replicate, "raw_round1_candidate")][
                    "hidden_normalized_improvement"
                ]
                - index[(task_id, control, replicate, "raw_round1_candidate")][
                    "hidden_normalized_improvement"
                ]
                for replicate in (1, 2, 3)
            ]
            key = f"{treatment}_minus_{control}"
            comparisons[f"{task_id}:{key}"] = {
                "task_id": task_id,
                "treatment": treatment,
                "control": control,
                "paired_normalized_differences": differences,
                "mean_paired_normalized_difference": _mean(differences),
                "wins": sum(value > 0 for value in differences),
                "ties": sum(value == 0 for value in differences),
                "losses": sum(value < 0 for value in differences),
            }
        lit_native = comparisons[f"{task_id}:LITERATURE_PRIOR_minus_NATIVE"]
        lit_uniform = comparisons[
            f"{task_id}:LITERATURE_PRIOR_minus_UNIFORM_PRIOR"
        ]
        endpoint_noninferior = (
            endpoint_summary[task_id]["LITERATURE_PRIOR"]["mean_hidden_roc_auc"]
            >= endpoint_summary[task_id]["NATIVE"]["mean_hidden_roc_auc"]
        )
        task_gates[task_id] = {
            "literature_raw_mean_above_native": lit_native[
                "mean_paired_normalized_difference"
            ]
            > 0,
            "literature_raw_mean_above_uniform": lit_uniform[
                "mean_paired_normalized_difference"
            ]
            > 0,
            "literature_wins_at_least_2_of_3_vs_native": lit_native["wins"] >= 2,
            "literature_wins_at_least_2_of_3_vs_uniform": lit_uniform["wins"] >= 2,
            "literature_endpoint_not_below_native": endpoint_noninferior,
            "all_raw_invalid_count": sum(
                raw_summary[task_id][arm]["invalid_count"] for arm in plan["arms"]
            ),
            "effect_not_single_extreme_route_hit": (
                lit_native["wins"] >= 2 and lit_uniform["wins"] >= 2
            ),
            "literature_prior_trace_complete": route_diversity[task_id][
                "LITERATURE_PRIOR"
            ]["all_literature_traces_use_prior"],
        }
        task_gates[task_id]["pass"] = all(
            value is True
            for key, value in task_gates[task_id].items()
            if key != "all_raw_invalid_count"
        ) and task_gates[task_id]["all_raw_invalid_count"] == 0
    pilot_pass = all(gate["pass"] for gate in task_gates.values())
    result = {
        "contract_version": "egab.pmlb_gametes_v13_hidden_analysis.v1",
        "status": "complete",
        "decision": (
            "pass_v13_zero_to_one_and_prepare_independent_replication"
            if pilot_pass
            else "stop_expansion_and_diagnose_v13_pilot"
        ),
        "pilot_pass": pilot_pass,
        "primary_endpoint": "raw_round1_candidate_hidden_normalized_improvement",
        "normalization": plan["normalization"],
        "baseline_hidden_roc_auc": baselines,
        "primary_raw_summary": raw_summary,
        "secondary_fallback_summary": fallback_summary,
        "secondary_endpoint_summary": endpoint_summary,
        "secondary_three_round_curves": curves,
        "paired_primary_comparisons": comparisons,
        "route_diversity": route_diversity,
        "task_gates": task_gates,
        "observations": observations,
        "limitations": [
            "This is a two-task, three-replicate 0-to-1 pilot, not confirmatory paper-scale evidence.",
            "No confidence interval is interpreted as confirmatory with only three paired trajectories per task.",
            "The two tasks share one generated benchmark family and therefore do not establish cross-domain generality.",
        ],
    }
    atomic_write_json(output.expanduser().resolve(), result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-root", type=Path, required=True)
    parser.add_argument("--execution-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        freeze_root=args.freeze_root,
        execution_root=args.execution_root,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
