#!/usr/bin/env python3
"""Analyze endpoint effects of startup priors on an open proposal policy."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


ARMS = ("NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC")


def _finite(value: object, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError(f"{field} must be finite")
    return float(value)


def _normalized_row(row: object) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError("each experiment row must be an object")
    required = {
        "task_id",
        "seed",
        "arm",
        "status",
        "valid",
        "metric_value",
        "baseline_metric",
        "metric_direction",
        "success_threshold",
    }
    if set(row) != required:
        raise ValueError("invalid open-prior experiment row fields")
    if not isinstance(row["task_id"], str) or not row["task_id"].strip():
        raise ValueError("task_id must be non-empty")
    if isinstance(row["seed"], bool) or not isinstance(row["seed"], int):
        raise ValueError("seed must be an integer")
    if row["arm"] not in ARMS:
        raise ValueError("unsupported open-prior arm")
    if row["status"] not in {"complete", "failed"}:
        raise ValueError("status must be complete or failed")
    if not isinstance(row["valid"], bool):
        raise ValueError("valid must be boolean")
    if row["metric_direction"] not in {"increase", "decrease"}:
        raise ValueError("metric_direction must be increase or decrease")
    baseline = _finite(row["baseline_metric"], "baseline_metric")
    threshold = _finite(row["success_threshold"], "success_threshold")
    if threshold < 0.0:
        raise ValueError("success_threshold must be non-negative")
    metric = row["metric_value"]
    complete_valid = row["status"] == "complete" and row["valid"] is True
    if complete_valid:
        metric = _finite(metric, "metric_value")
        improvement = (
            baseline - metric
            if row["metric_direction"] == "decrease"
            else metric - baseline
        )
        success = improvement >= threshold
    else:
        if metric is not None:
            _finite(metric, "metric_value")
        improvement = None
        success = None
    return {
        **row,
        "metric_value": metric,
        "baseline_metric": baseline,
        "success_threshold": threshold,
        "complete_valid": complete_valid,
        "improvement": improvement,
        "success": success,
    }


def _mean(values: list[float]) -> float | None:
    return None if not values else round(sum(values) / len(values), 12)


def _arm_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    complete = [row for row in rows if row["complete_valid"]]
    successes = sum(row["success"] is True for row in complete)
    attempted = len(rows)
    failures = attempted - len(complete)
    return {
        "attempted": attempted,
        "complete_valid": len(complete),
        "failures": failures,
        "failure_rate": failures / attempted if attempted else None,
        "successes": successes,
        "success_rate": round(successes / len(complete), 12) if complete else None,
        "mean_improvement": _mean([row["improvement"] for row in complete]),
    }


def _paired_summary(
    rows: list[dict[str, Any]], treatment_arm: str
) -> dict[str, Any]:
    by_key = {
        (row["task_id"], row["seed"], row["arm"]): row
        for row in rows
        if row["complete_valid"]
    }
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    keys = {(row["task_id"], row["seed"]) for row in rows}
    for task_id, seed in sorted(keys):
        native = by_key.get((task_id, seed, "NATIVE"))
        treatment = by_key.get((task_id, seed, treatment_arm))
        if native is not None and treatment is not None:
            pairs.append((native, treatment))
    differences = [
        treatment["improvement"] - native["improvement"]
        for native, treatment in pairs
    ]
    success_differences = [
        int(treatment["success"]) - int(native["success"])
        for native, treatment in pairs
    ]
    return {
        "complete_pairs": len(pairs),
        "success_rate_difference": _mean(success_differences),
        "continuous_wins": sum(value > 0 for value in differences),
        "continuous_losses": sum(value < 0 for value in differences),
        "continuous_ties": sum(value == 0 for value in differences),
        "mean_paired_improvement_difference": _mean(differences),
    }


def analyze_open_prior_rows(rows: list[object]) -> dict[str, Any]:
    normalized = [_normalized_row(row) for row in rows]
    return {
        "contract_version": "egab.open_prior_analysis.v2",
        "estimand": "startup_prior_effect_on_open_proposal_policy",
        "arms": {
            arm: _arm_summary([row for row in normalized if row["arm"] == arm])
            for arm in ARMS
        },
        "paired": {
            "egab_vs_native": _paired_summary(normalized, "STATIC_EGAB"),
            "dynamic_egab_vs_native": _paired_summary(
                normalized, "DYNAMIC_EGAB"
            ),
            "shuffled_vs_native": _paired_summary(normalized, "SHUFFLED_DYNAMIC"),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="JSONL endpoint rows")
    parser.add_argument("output", type=Path, help="Output JSON report")
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for line in args.input.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    args.output.write_text(
        json.dumps(analyze_open_prior_rows(rows), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
