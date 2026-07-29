#!/usr/bin/env python3
"""Analyze complete EGAB V15 trajectories under a frozen paper-facing contract."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.task_prior_contracts import atomic_write_json


INPUT_CONTRACT = "egab.predictive_prior_v15_analysis_input.v1"
OUTPUT_CONTRACT = "egab.predictive_prior_v15_analysis.v1"
ARMS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)
COMPARISONS = (
    ("primary", "LITERATURE_PRIOR", "NATIVE"),
    ("mechanism", "LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    ("mechanism", "LITERATURE_PRIOR", "EVIDENCE_ONLY"),
    ("mechanism", "LITERATURE_PRIOR", "PERMUTED_PRIOR"),
)
METRIC_DIRECTIONS = {
    "target_attained": "higher",
    "restricted_rounds_to_target": "lower",
    "restricted_cost_to_target": "lower",
    "best_so_far_auc": "higher",
    "final_endpoint": "higher",
    "invalid_proposal_rate": "lower",
}
PRIOR_DECISIONS = {"used", "modified", "rejected", "not_available"}


def _number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _trajectory_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row["task_id"]),
        str(row["framework"]),
        str(row["replicate_id"]),
        str(row["arm"]),
    )


def _validate_input(payload: object) -> tuple[dict[str, Any], list[str]]:
    if not isinstance(payload, dict) or payload.get("contract_version") != INPUT_CONTRACT:
        return {}, ["invalid V15 analysis input contract"]
    errors: list[str] = []
    required = {
        "contract_version",
        "round_budget",
        "target_normalized_utility",
        "bootstrap_seed",
        "bootstrap_samples",
        "known_factor_ids_by_task",
        "rows",
    }
    if set(payload) != required:
        errors.append("V15 analysis input fields do not match")
    budget = payload.get("round_budget")
    if type(budget) is not int or budget < 3:
        errors.append("V15 analysis requires a round budget of at least three")
        budget = 0
    if not _number(payload.get("target_normalized_utility")):
        errors.append("V15 analysis target utility must be finite")
    if type(payload.get("bootstrap_seed")) is not int or int(payload.get("bootstrap_seed", -1)) < 0:
        errors.append("V15 analysis bootstrap seed is invalid")
    if type(payload.get("bootstrap_samples")) is not int or int(payload.get("bootstrap_samples", 0)) < 1000:
        errors.append("V15 analysis requires at least 1000 bootstrap samples")
    factors = payload.get("known_factor_ids_by_task")
    if not isinstance(factors, dict) or not factors:
        errors.append("V15 analysis requires known factor IDs by task")
        factors = {}
    for task_id, ids in factors.items():
        if (
            not _text(task_id)
            or not isinstance(ids, list)
            or not ids
            or not all(_text(value) for value in ids)
            or len(ids) != len(set(ids))
        ):
            errors.append(f"V15 analysis factor IDs are invalid: {task_id}")
    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        return payload, [*errors, "V15 analysis requires round rows"]
    expected_fields = {
        "task_id",
        "framework",
        "replicate_id",
        "arm",
        "round",
        "normalized_utility",
        "cumulative_cost",
        "proposal_valid",
        "prior_available",
        "prior_decision",
        "factor_ids_used",
    }
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict) or set(row) != expected_fields:
            errors.append("V15 analysis round row fields do not match")
            continue
        if not all(_text(row.get(field)) for field in ("task_id", "framework", "replicate_id")):
            errors.append("V15 analysis round identity is invalid")
        if row.get("arm") not in ARMS:
            errors.append("V15 analysis arm is invalid")
        if type(row.get("round")) is not int or not 1 <= int(row["round"]) <= budget:
            errors.append("V15 analysis round index is invalid")
        if not _number(row.get("normalized_utility")) or not _number(row.get("cumulative_cost")) or float(row.get("cumulative_cost", -1)) < 0:
            errors.append("V15 analysis utility or cost is invalid")
        if type(row.get("proposal_valid")) is not bool or type(row.get("prior_available")) is not bool:
            errors.append("V15 analysis proposal or prior availability is invalid")
        if row.get("prior_decision") not in PRIOR_DECISIONS:
            errors.append("V15 analysis prior decision is invalid")
        ids = row.get("factor_ids_used")
        if not isinstance(ids, list) or not all(_text(value) for value in ids) or len(ids) != len(set(ids)):
            errors.append("V15 analysis factor use is invalid")
            ids = []
        known = set(factors.get(str(row.get("task_id")), []))
        if not set(ids) <= known:
            errors.append("V15 analysis references an unknown factor")
        if row.get("prior_decision") in {"used", "modified"} and not ids:
            errors.append("V15 analysis used prior requires factor IDs")
        if row.get("prior_decision") in {"rejected", "not_available"} and ids:
            errors.append("V15 analysis rejected prior cannot claim factor use")
        if not row.get("prior_available") and row.get("prior_decision") != "not_available":
            errors.append("V15 analysis unavailable prior decision is inconsistent")
        grouped[_trajectory_key(row)].append(row)
    units_by_arm: dict[str, set[tuple[str, str, str]]] = {arm: set() for arm in ARMS}
    for key, trajectory in grouped.items():
        rounds = sorted(int(row["round"]) for row in trajectory)
        if rounds != list(range(1, budget + 1)):
            errors.append(f"V15 analysis trajectory is incomplete: {'|'.join(key)}")
        costs = [float(row["cumulative_cost"]) for row in sorted(trajectory, key=lambda value: int(value["round"]))]
        if any(after < before for before, after in zip(costs, costs[1:])):
            errors.append(f"V15 analysis cumulative cost decreases: {'|'.join(key)}")
        units_by_arm[key[3]].add(key[:3])
    if any(units_by_arm[arm] != units_by_arm[ARMS[0]] for arm in ARMS[1:]):
        errors.append("V15 analysis arms are not paired on identical units")
    return payload, errors


def _summarize_trajectory(
    rows: list[dict[str, Any]], *, target: float, budget: int, known_factor_ids: list[str]
) -> dict[str, object]:
    ordered = sorted(rows, key=lambda row: int(row["round"]))
    frontier: list[float] = []
    best = -math.inf
    target_round: int | None = None
    target_cost: float | None = None
    used_ids: set[str] = set()
    prior_available_rounds = 0
    prior_use_rounds = 0
    prior_rejection_rounds = 0
    for row in ordered:
        best = max(best, float(row["normalized_utility"]))
        frontier.append(best)
        if target_round is None and best >= target:
            target_round = int(row["round"])
            target_cost = float(row["cumulative_cost"])
        if bool(row["prior_available"]):
            prior_available_rounds += 1
            if row["prior_decision"] in {"used", "modified"}:
                prior_use_rounds += 1
            elif row["prior_decision"] == "rejected":
                prior_rejection_rounds += 1
        used_ids.update(str(value) for value in row["factor_ids_used"])
    final_cost = float(ordered[-1]["cumulative_cost"])
    return {
        "task_id": str(ordered[0]["task_id"]),
        "framework": str(ordered[0]["framework"]),
        "replicate_id": str(ordered[0]["replicate_id"]),
        "arm": str(ordered[0]["arm"]),
        "round_budget": budget,
        "target_attained": target_round is not None,
        "rounds_to_target": target_round,
        "cost_to_target": target_cost,
        "restricted_rounds_to_target": target_round if target_round is not None else budget + 1,
        "restricted_cost_to_target": target_cost if target_cost is not None else final_cost,
        "best_so_far_auc": statistics.fmean(frontier),
        "final_endpoint": frontier[-1],
        "invalid_proposal_rate": sum(not bool(row["proposal_valid"]) for row in ordered) / budget,
        "prior_use_rate": prior_use_rounds / prior_available_rounds if prior_available_rounds else None,
        "prior_rejection_rate": prior_rejection_rounds / prior_available_rounds if prior_available_rounds else None,
        "factor_coverage": len(used_ids) / len(known_factor_ids),
        "factor_ids_used": sorted(used_ids),
    }


def _mean(values: list[float]) -> float:
    return statistics.fmean(values)


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _comparison(
    trajectories: list[dict[str, object]],
    *,
    role: str,
    treatment: str,
    control: str,
    bootstrap_seed: int,
    bootstrap_samples: int,
) -> dict[str, object]:
    by_key = {
        (str(row["task_id"]), str(row["framework"]), str(row["replicate_id"]), str(row["arm"])): row
        for row in trajectories
    }
    units = sorted({key[:3] for key in by_key if key[3] == treatment})
    task_ids = sorted({unit[0] for unit in units})
    metrics: dict[str, object] = {}
    for metric, direction in METRIC_DIRECTIONS.items():
        task_deltas: dict[str, float] = {}
        paired_deltas: list[float] = []
        for task_id in task_ids:
            values = [
                float(by_key[(*unit, treatment)][metric])
                - float(by_key[(*unit, control)][metric])
                for unit in units
                if unit[0] == task_id
            ]
            task_deltas[task_id] = _mean(values)
            paired_deltas.extend(values)
        estimate = _mean(list(task_deltas.values()))
        rng = random.Random(f"{bootstrap_seed}|{treatment}|{control}|{metric}")
        draws = [
            _mean([task_deltas[rng.choice(task_ids)] for _ in task_ids])
            for _ in range(bootstrap_samples)
        ]
        metrics[metric] = {
            "direction": direction,
            "paired_unit_count": len(paired_deltas),
            "task_count": len(task_ids),
            "mean_delta_treatment_minus_control": estimate,
            "mean_improvement": estimate if direction == "higher" else -estimate,
            "bootstrap_95_ci_delta": [_percentile(draws, 0.025), _percentile(draws, 0.975)],
            "task_mean_deltas": task_deltas,
        }
    return {
        "role": role,
        "treatment": treatment,
        "control": control,
        "estimator": "equal_weight_task_mean_of_paired_unit_differences",
        "metrics": metrics,
    }


def analyze_v15_trajectories(payload: object) -> dict[str, object]:
    data, errors = _validate_input(payload)
    if errors:
        raise ValueError("; ".join(dict.fromkeys(errors)))
    budget = int(data["round_budget"])
    target = float(data["target_normalized_utility"])
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in data["rows"]:
        grouped[_trajectory_key(row)].append(row)
    trajectories = [
        _summarize_trajectory(
            rows,
            target=target,
            budget=budget,
            known_factor_ids=list(data["known_factor_ids_by_task"][key[0]]),
        )
        for key, rows in sorted(grouped.items())
    ]
    arms: dict[str, object] = {}
    for arm in ARMS:
        selected = [row for row in trajectories if row["arm"] == arm]
        arms[arm] = {
            "trajectory_count": len(selected),
            "target_attainment_rate": _mean([float(bool(row["target_attained"])) for row in selected]),
            "rounds_to_target_mean_among_attained": (
                _mean([float(row["rounds_to_target"]) for row in selected if row["rounds_to_target"] is not None])
                if any(row["rounds_to_target"] is not None for row in selected)
                else None
            ),
            "cost_to_target_mean_among_attained": (
                _mean([float(row["cost_to_target"]) for row in selected if row["cost_to_target"] is not None])
                if any(row["cost_to_target"] is not None for row in selected)
                else None
            ),
            "best_so_far_auc_mean": _mean([float(row["best_so_far_auc"]) for row in selected]),
            "final_endpoint_mean": _mean([float(row["final_endpoint"]) for row in selected]),
            "invalid_proposal_rate_mean": _mean([float(row["invalid_proposal_rate"]) for row in selected]),
            "prior_use_rate_mean": (
                _mean([float(row["prior_use_rate"]) for row in selected if row["prior_use_rate"] is not None])
                if any(row["prior_use_rate"] is not None for row in selected)
                else None
            ),
            "prior_rejection_rate_mean": (
                _mean([float(row["prior_rejection_rate"]) for row in selected if row["prior_rejection_rate"] is not None])
                if any(row["prior_rejection_rate"] is not None for row in selected)
                else None
            ),
            "factor_coverage_mean": _mean([float(row["factor_coverage"]) for row in selected]),
        }
    comparisons = [
        _comparison(
            trajectories,
            role=role,
            treatment=treatment,
            control=control,
            bootstrap_seed=int(data["bootstrap_seed"]),
            bootstrap_samples=int(data["bootstrap_samples"]),
        )
        for role, treatment, control in COMPARISONS
    ]
    return {
        "contract_version": OUTPUT_CONTRACT,
        "status": "complete",
        "round_budget": budget,
        "target_normalized_utility": target,
        "trajectory_count": len(trajectories),
        "primary_comparison": "LITERATURE_PRIOR_vs_NATIVE",
        "mechanism_comparisons": [
            "LITERATURE_PRIOR_vs_UNIFORM_PRIOR",
            "LITERATURE_PRIOR_vs_EVIDENCE_ONLY",
            "LITERATURE_PRIOR_vs_PERMUTED_PRIOR",
        ],
        "censoring_policy": "report_attainment_and_observed_target_metrics; use_budget_plus_one_and_final_cost_for_restricted_paired_estimands",
        "bootstrap_seed": int(data["bootstrap_seed"]),
        "bootstrap_samples": int(data["bootstrap_samples"]),
        "arms": arms,
        "comparisons": comparisons,
        "trajectories": trajectories,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    report = analyze_v15_trajectories(payload)
    atomic_write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
