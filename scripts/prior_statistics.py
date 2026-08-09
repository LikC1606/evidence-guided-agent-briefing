#!/usr/bin/env python3
"""Shared paired-delta parsing and descriptive statistics for prior experiments."""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _json_rows(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        raise ValueError("paired-delta input must be a list or object")
    if isinstance(payload.get("pairs"), list):
        return payload["pairs"]
    comparison = payload.get("primary_comparison")
    if isinstance(comparison, dict) and isinstance(comparison.get("pairs"), list):
        return comparison["pairs"]
    raise ValueError("paired-delta JSON must contain pairs or primary_comparison.pairs")


def load_paired_rows(path: Path) -> list[dict[str, Any]]:
    resolved = path.expanduser().resolve()
    if resolved.suffix.lower() == ".csv":
        with resolved.open("r", encoding="utf-8", newline="") as handle:
            raw_rows: list[Any] = list(csv.DictReader(handle))
    elif resolved.suffix.lower() in {".jsonl", ".ndjson"}:
        raw_rows = [json.loads(line) for line in resolved.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        raw_rows = _json_rows(json.loads(resolved.read_text(encoding="utf-8")))
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for index, raw in enumerate(raw_rows):
        if not isinstance(raw, dict):
            raise ValueError(f"paired row {index} must be an object")
        if not is_number(raw.get("delta")):
            raise ValueError(f"paired row {index}.delta must be a finite number")
        task_id = str(raw.get("task_id") or "").strip()
        seed = str(raw.get("seed") or "").strip()
        if not task_id or not seed:
            raise ValueError(f"paired row {index} requires non-empty task_id and seed")
        identity = (task_id, seed)
        if identity in seen:
            raise ValueError(f"duplicate paired identity: {identity}")
        seen.add(identity)
        primary = raw.get("primary")
        comparison = raw.get("comparison")
        if (primary is None) != (comparison is None):
            raise ValueError(f"paired row {index} must supply primary and comparison together")
        if primary is not None:
            if not is_number(primary) or not is_number(comparison):
                raise ValueError(f"paired row {index} primary/comparison values must be finite numbers")
            derived = float(primary) - float(comparison)
            if abs(derived - float(raw["delta"])) > 1e-6:
                raise ValueError(f"paired row {index}.delta does not equal primary - comparison")
        task_family = str(raw.get("task_family") or task_id).strip()
        if not task_family:
            raise ValueError(f"paired row {index}.task_family must be non-empty when supplied")
        row: dict[str, Any] = {
            "task_id": task_id,
            "task_family": task_family,
            "seed": seed,
            "delta": float(raw["delta"]),
        }
        if primary is not None:
            row["primary"] = float(primary)
            row["comparison"] = float(comparison)
        for field in ["model", "split", "replication_scope"]:
            if raw.get(field) is not None:
                row[field] = str(raw[field])
        rows.append(row)
    if not rows:
        raise ValueError("paired-delta input contains no rows")
    return rows


def pearson(values_x: list[float], values_y: list[float]) -> float | None:
    if len(values_x) != len(values_y) or len(values_x) < 2:
        return None
    mean_x = statistics.mean(values_x)
    mean_y = statistics.mean(values_y)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(values_x, values_y))
    denominator = math.sqrt(
        sum((x - mean_x) ** 2 for x in values_x) * sum((y - mean_y) ** 2 for y in values_y)
    )
    return numerator / denominator if denominator > 0 else None


def exact_sign_test_p(deltas: list[float]) -> float | None:
    wins = sum(delta > 1e-12 for delta in deltas)
    losses = sum(delta < -1e-12 for delta in deltas)
    non_ties = wins + losses
    if not non_ties:
        return None
    tail = sum(math.comb(non_ties, k) for k in range(min(wins, losses) + 1)) / (2**non_ties)
    return min(1.0, 2 * tail)


def probability_mean_above(summary: dict[str, Any], threshold: float) -> float | None:
    count = int(summary["pair_count"])
    mean_delta = summary.get("mean_delta")
    sd = summary.get("paired_sd")
    if mean_delta is None or count < 2 or sd is None:
        return None
    if float(sd) == 0:
        if float(mean_delta) > threshold:
            return 1.0
        if float(mean_delta) < threshold:
            return 0.0
        return 0.5
    se = float(sd) / math.sqrt(count)
    z = (float(mean_delta) - threshold) / se
    return statistics.NormalDist().cdf(z)


def summarize_paired_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    deltas = [float(row["delta"]) for row in rows]
    count = len(deltas)
    mean_delta = statistics.mean(deltas)
    paired_sd = statistics.stdev(deltas) if count >= 2 else None
    standard_error = paired_sd / math.sqrt(count) if paired_sd is not None else None
    ci95 = (
        [mean_delta - 1.96 * standard_error, mean_delta + 1.96 * standard_error]
        if standard_error is not None
        else None
    )
    task_groups: dict[str, list[float]] = defaultdict(list)
    family_groups: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        task_groups[row["task_id"]].append(float(row["delta"]))
        family_groups[row["task_family"]].append(float(row["delta"]))
    task_means = {task_id: statistics.mean(values) for task_id, values in sorted(task_groups.items())}
    family_means = {family: statistics.mean(values) for family, values in sorted(family_groups.items())}
    task_heterogeneity_sd = statistics.stdev(task_means.values()) if len(task_means) >= 2 else None
    within_task_correlations: list[dict[str, Any]] = []
    for task_id in sorted(task_groups):
        task_rows = [row for row in rows if row["task_id"] == task_id and "primary" in row]
        if len(task_rows) < 3:
            continue
        correlation = pearson(
            [float(row["primary"]) for row in task_rows],
            [float(row["comparison"]) for row in task_rows],
        )
        if correlation is not None:
            within_task_correlations.append(
                {"task_id": task_id, "seed_count": len(task_rows), "correlation": round(correlation, 6)}
            )
    all_with_values = [row for row in rows if "primary" in row]
    overall_correlation = pearson(
        [float(row["primary"]) for row in all_with_values],
        [float(row["comparison"]) for row in all_with_values],
    )
    wins = sum(delta > 1e-12 for delta in deltas)
    losses = sum(delta < -1e-12 for delta in deltas)
    ties = count - wins - losses
    return {
        "pair_count": count,
        "task_count": len(task_groups),
        "task_family_count": len(family_groups),
        "mean_delta": round(mean_delta, 6),
        "median_delta": round(statistics.median(deltas), 6),
        "paired_sd": round(paired_sd, 6) if paired_sd is not None else None,
        "standard_error": round(standard_error, 6) if standard_error is not None else None,
        "normal_ci95": [round(value, 6) for value in ci95] if ci95 else None,
        "standardized_mean_delta": round(mean_delta / paired_sd, 6) if paired_sd and paired_sd > 0 else None,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "exact_sign_test_p": round(exact_sign_test_p(deltas), 6) if exact_sign_test_p(deltas) is not None else None,
        "task_means": {key: round(value, 6) for key, value in task_means.items()},
        "task_family_means": {key: round(value, 6) for key, value in family_means.items()},
        "task_heterogeneity_sd": round(task_heterogeneity_sd, 6) if task_heterogeneity_sd is not None else None,
        "overall_arm_correlation": round(overall_correlation, 6) if overall_correlation is not None else None,
        "within_task_seed_correlations": within_task_correlations,
        "within_task_seed_correlation_mean": (
            round(statistics.mean(row["correlation"] for row in within_task_correlations), 6)
            if within_task_correlations
            else None
        ),
    }
