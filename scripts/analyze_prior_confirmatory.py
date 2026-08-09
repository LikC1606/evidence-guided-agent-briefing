#!/usr/bin/env python3
"""Run the frozen task-blocked confirmatory analysis for prior experiments."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import write_json
    from scripts.prior_statistics import load_paired_rows, summarize_paired_rows
except ModuleNotFoundError:
    from prior_protocol import write_json
    from prior_statistics import load_paired_rows, summarize_paired_rows


ANALYSIS_VERSION = "egab.prior_confirmatory_analysis.v1"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze STRUCTURED_PRIOR - FREE_TEXT deltas with task-cluster randomization."
    )
    parser.add_argument("--paired-deltas", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--practical-effect", type=float, required=True)
    parser.add_argument("--harm-threshold", type=float, required=True)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--min-tasks", type=int, default=6)
    parser.add_argument("--allow-fewer-tasks", action="store_true")
    parser.add_argument("--bootstrap-reps", type=int, default=10000)
    parser.add_argument("--permutation-reps", type=int, default=100000)
    parser.add_argument("--random-seed", type=int, default=20260809)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def grouped_task_means(rows: list[dict[str, Any]]) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row["task_id"])].append(float(row["delta"]))
    return {task_id: statistics.mean(values) for task_id, values in sorted(grouped.items())}


def task_blocked_randomization(
    task_values: list[float],
    *,
    repetitions: int,
    random_seed: int,
) -> dict[str, Any]:
    observed = abs(statistics.mean(task_values))
    task_count = len(task_values)
    tolerance = 1e-12
    if task_count <= 20:
        extreme = 0
        total = 2**task_count
        for signs in itertools.product((-1, 1), repeat=task_count):
            statistic = abs(statistics.mean(sign * value for sign, value in zip(signs, task_values)))
            if statistic >= observed - tolerance:
                extreme += 1
        p_value = extreme / total
        method = "exact_task_cluster_sign_flip"
    else:
        rng = random.Random(random_seed)
        extreme = 0
        for _ in range(repetitions):
            statistic = abs(statistics.mean((1 if rng.random() < 0.5 else -1) * value for value in task_values))
            if statistic >= observed - tolerance:
                extreme += 1
        p_value = (extreme + 1) / (repetitions + 1)
        total = repetitions
        method = "monte_carlo_task_cluster_sign_flip"
    return {
        "method": method,
        "two_sided": True,
        "cluster_unit": "task_id",
        "task_weighting": "equal",
        "observed_abs_mean": round(observed, 6),
        "assignments_or_repetitions": total,
        "p_value": round(p_value, 6),
        "random_seed": random_seed if task_count > 20 else None,
    }


def percentile(sorted_values: list[float], probability: float) -> float:
    if not sorted_values:
        raise ValueError("cannot compute a percentile from no values")
    position = probability * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def task_cluster_bootstrap(
    task_values: list[float],
    *,
    repetitions: int,
    alpha: float,
    random_seed: int,
) -> dict[str, Any]:
    rng = random.Random(random_seed)
    task_count = len(task_values)
    estimates = sorted(
        statistics.mean(task_values[rng.randrange(task_count)] for _ in range(task_count))
        for _ in range(repetitions)
    )
    return {
        "method": "task_cluster_percentile_bootstrap",
        "cluster_unit": "task_id",
        "task_weighting": "equal",
        "repetitions": repetitions,
        "random_seed": random_seed,
        "confidence_level": 1 - alpha,
        "interval": [
            round(percentile(estimates, alpha / 2), 6),
            round(percentile(estimates, 1 - alpha / 2), 6),
        ],
    }


def render_markdown(payload: dict[str, Any]) -> str:
    primary = payload["primary"]
    randomization = payload["task_blocked_randomization"]
    interval = payload["task_cluster_bootstrap"]["interval"]
    lines = [
        "# Prior Confirmatory Analysis",
        "",
        f"Estimand: {payload['estimand']}",
        f"Tasks / pairs: {payload['task_count']} / {payload['pair_count']}",
        f"Equal-task mean delta: {primary['equal_task_mean_delta']}",
        f"Task-cluster bootstrap interval: {interval}",
        f"Task-blocked two-sided randomization p-value: {randomization['p_value']}",
        f"Practical threshold exceeded: {primary['exceeds_practical_effect']}",
        "",
        "The task is the independent randomization and resampling unit. Pair-weighted",
        "statistics are descriptive sensitivity results, not the primary estimand.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.practical_effect < 0 or args.harm_threshold < 0:
        return fail("practical effect and harm threshold must be non-negative")
    if not 0 < args.alpha < 1:
        return fail("--alpha must be in (0, 1)")
    if args.min_tasks < 2:
        return fail("--min-tasks must be at least 2")
    if args.bootstrap_reps < 1000:
        return fail("--bootstrap-reps must be at least 1000")
    if args.permutation_reps < 1000:
        return fail("--permutation-reps must be at least 1000")
    output = args.output.expanduser().resolve()
    if not args.overwrite:
        existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
        if existing:
            return fail("output exists; pass --overwrite to replace it: " + ", ".join(map(str, existing)))
    try:
        rows = load_paired_rows(args.paired_deltas)
        pair_summary = summarize_paired_rows(rows)
        task_means = grouped_task_means(rows)
        if len(task_means) < args.min_tasks and not args.allow_fewer_tasks:
            raise ValueError(f"confirmatory analysis requires at least {args.min_tasks} independent tasks")
        task_values = list(task_means.values())
        equal_task_mean = statistics.mean(task_values)
        task_sd = statistics.stdev(task_values) if len(task_values) >= 2 else None
        randomization = task_blocked_randomization(
            task_values,
            repetitions=args.permutation_reps,
            random_seed=args.random_seed,
        )
        bootstrap = task_cluster_bootstrap(
            task_values,
            repetitions=args.bootstrap_reps,
            alpha=args.alpha,
            random_seed=args.random_seed,
        )
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))
    prediction_interval = None
    if task_sd is not None:
        prediction_half_width = 1.96 * task_sd * math.sqrt(1 + 1 / len(task_values))
        prediction_interval = [
            round(equal_task_mean - prediction_half_width, 6),
            round(equal_task_mean + prediction_half_width, 6),
        ]
    harmful_tasks = [
        task_id for task_id, value in task_means.items() if value < -args.harm_threshold
    ]
    warnings: list[str] = []
    if len(task_means) < args.min_tasks:
        warnings.append("Task count is below the pre-registered confirmatory minimum; treat as development analysis.")
    if len(set(len([row for row in rows if row["task_id"] == task_id]) for task_id in task_means)) > 1:
        warnings.append("Seed counts differ across tasks; equal-task weighting prevents larger tasks from dominating.")
    payload = {
        "contract_version": ANALYSIS_VERSION,
        "status": "ok",
        "estimand": "equal-task mean of STRUCTURED_PRIOR - FREE_TEXT DRIY@h",
        "alpha": args.alpha,
        "task_count": len(task_means),
        "pair_count": len(rows),
        "primary": {
            "equal_task_mean_delta": round(equal_task_mean, 6),
            "practical_effect": args.practical_effect,
            "harm_threshold": args.harm_threshold,
            "exceeds_practical_effect": equal_task_mean > args.practical_effect,
            "positive_direction": equal_task_mean > 0,
            "harmful_task_count": len(harmful_tasks),
            "harmful_tasks": harmful_tasks,
        },
        "task_means": {task_id: round(value, 6) for task_id, value in task_means.items()},
        "task_heterogeneity_sd": round(task_sd, 6) if task_sd is not None else None,
        "approximate_task_prediction_interval": prediction_interval,
        "task_blocked_randomization": randomization,
        "task_cluster_bootstrap": bootstrap,
        "pair_weighted_sensitivity": pair_summary,
        "warnings": warnings,
        "guardrails": {
            "independent_unit": "task_id",
            "current_development_records_included": False,
            "post_hoc_task_selection_allowed": False,
            "post_hoc_card_rewrite_allowed": False,
        },
    }
    write_json(output, payload)
    output.with_suffix(".md").write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps({**payload, "output": str(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
