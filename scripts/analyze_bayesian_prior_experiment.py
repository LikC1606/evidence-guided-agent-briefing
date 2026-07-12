#!/usr/bin/env python3
"""Analyze finite-budget effects of frozen Bayesian task priors."""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from statistics import mean
from typing import Any


BLOCK_FIELDS = ("task_id", "framework", "seed")


def _finite(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def normalized_utility(
    value: float,
    *,
    baseline: float,
    target: float,
    direction: str,
) -> float:
    value_number = _finite(value, "value")
    baseline_number = _finite(baseline, "baseline")
    target_number = _finite(target, "target")
    if direction == "maximize":
        denominator = target_number - baseline_number
        numerator = value_number - baseline_number
    elif direction == "minimize":
        denominator = baseline_number - target_number
        numerator = baseline_number - value_number
    else:
        raise ValueError("direction must be maximize or minimize")
    if denominator <= 0.0:
        raise ValueError("target must improve on baseline")
    return numerator / denominator


def summarize_trajectory(
    values: list[float], *, early_horizon: int
) -> dict[str, float]:
    if not values or early_horizon < 1 or early_horizon > len(values):
        raise ValueError("invalid trajectory or early horizon")
    frontier: list[float] = []
    incumbent = float("-inf")
    for index, value in enumerate(values, start=1):
        incumbent = max(incumbent, _finite(value, f"trajectory value {index}"))
        frontier.append(incumbent)
    result = {
        "early_best_so_far_auc": sum(frontier[:early_horizon]) / early_horizon,
        "final_best": frontier[-1],
    }
    for horizon in (1, 3, 5, 10):
        if horizon <= len(frontier):
            result[f"best_at_{horizon}"] = frontier[horizon - 1]
    return result


def paired_differences(
    rows: list[dict[str, object]],
    *,
    metric: str,
    treatment: str,
    control: str,
) -> list[float]:
    blocks: dict[tuple[object, ...], dict[str, dict[str, object]]] = {}
    for row in rows:
        arm = str(row.get("arm") or "")
        if arm not in {treatment, control}:
            continue
        key = tuple(row.get(field) for field in BLOCK_FIELDS)
        by_arm = blocks.setdefault(key, {})
        if arm in by_arm:
            raise ValueError(f"duplicate arm in paired block: {key} {arm}")
        by_arm[arm] = row
    if not blocks:
        raise ValueError("no paired blocks found")
    differences: list[float] = []
    for key in sorted(blocks, key=lambda value: tuple(str(item) for item in value)):
        by_arm = blocks[key]
        if set(by_arm) != {treatment, control}:
            raise ValueError(f"incomplete paired block: {key}")
        treatment_value = _finite(by_arm[treatment].get(metric), metric)
        control_value = _finite(by_arm[control].get(metric), metric)
        differences.append(treatment_value - control_value)
    return differences


def bootstrap_mean_ci(
    values: list[float],
    *,
    seed: int,
    samples: int = 10_000,
    alpha: float = 0.05,
) -> tuple[float, float]:
    checked = [_finite(value, "paired difference") for value in values]
    if not checked or samples < 1 or not 0.0 < alpha < 1.0:
        raise ValueError("invalid bootstrap contract")
    generator = random.Random(seed)
    estimates = sorted(
        mean(generator.choice(checked) for _ in checked) for _ in range(samples)
    )
    lower_index = int((alpha / 2.0) * (samples - 1))
    upper_index = int((1.0 - alpha / 2.0) * (samples - 1))
    return estimates[lower_index], estimates[upper_index]


def selected_route_prior_mass(
    prior: dict[str, object], trace: dict[str, object]
) -> float | None:
    if trace.get("trace_status") != "valid":
        return None
    route_id = trace.get("initial_route_id")
    if not isinstance(route_id, str) or not route_id:
        return None
    routes = prior.get("routes")
    if not isinstance(routes, list):
        raise ValueError("prior routes must be a list")
    for route in routes:
        if isinstance(route, dict) and route.get("route_id") == route_id:
            return _finite(route.get("prior_probability"), "prior_probability")
    return None


def analyze_payload(payload: dict[str, object]) -> dict[str, object]:
    contracts = payload.get("metric_contracts")
    trajectories = payload.get("trajectories")
    if not isinstance(contracts, dict) or not isinstance(trajectories, list):
        raise ValueError("analysis input requires metric_contracts and trajectories")
    summaries: list[dict[str, object]] = []
    for row in trajectories:
        if not isinstance(row, dict):
            raise ValueError("trajectory row must be an object")
        task_id = str(row.get("task_id") or "")
        contract = contracts.get(task_id)
        scores = row.get("scores")
        if not isinstance(contract, dict) or not isinstance(scores, list):
            raise ValueError(f"missing metric contract or scores for {task_id}")
        utilities = [
            normalized_utility(
                score,
                baseline=contract.get("baseline"),
                target=contract.get("target"),
                direction=str(contract.get("direction") or ""),
            )
            for score in scores
        ]
        summary = summarize_trajectory(
            utilities, early_horizon=int(contract.get("early_horizon", 0))
        )
        summaries.append(
            {
                **{field: row.get(field) for field in (*BLOCK_FIELDS, "arm")},
                **summary,
            }
        )

    comparisons = []
    analysis_seed = int(payload.get("analysis_seed", 20260712))
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR"):
        differences = paired_differences(
            summaries,
            metric="early_best_so_far_auc",
            treatment="EGAB_PRIOR",
            control=control,
        )
        comparisons.append(
            {
                "control_arm": control,
                "treatment_arm": "EGAB_PRIOR",
                "metric": "early_best_so_far_auc",
                "paired_block_count": len(differences),
                "mean_delta": mean(differences),
                "bootstrap_ci95": list(
                    bootstrap_mean_ci(differences, seed=analysis_seed)
                ),
                "paired_differences": differences,
            }
        )
    return {
        "contract_version": "egab.bayesian_prior_analysis.v1",
        "status": "ok",
        "trajectory_summaries": summaries,
        "primary_comparisons": comparisons,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit("analysis input must be a JSON object")
    report = analyze_payload(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": "ok", "output": str(args.output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
