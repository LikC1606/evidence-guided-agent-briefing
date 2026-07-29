#!/usr/bin/env python3
"""Paired statistics and process-validity summaries for fixed-prior V9."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any, Iterable, Sequence


def exact_paired_sign_test(differences: Sequence[float]) -> dict[str, Any]:
    finite = [float(value) for value in differences if math.isfinite(float(value))]
    wins = sum(value > 0.0 for value in finite)
    losses = sum(value < 0.0 for value in finite)
    ties = len(finite) - wins - losses
    non_ties = wins + losses
    if non_ties == 0:
        two_sided = 1.0
        greater = 1.0
    else:
        denominator = 2**non_ties
        lower_tail = sum(
            math.comb(non_ties, index)
            for index in range(0, min(wins, losses) + 1)
        ) / denominator
        two_sided = min(1.0, 2.0 * lower_tail)
        greater = sum(
            math.comb(non_ties, index) for index in range(wins, non_ties + 1)
        ) / denominator
    return {
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "non_tie_pairs": non_ties,
        "two_sided_p_value": two_sided,
        "greater_p_value": greater,
    }


def paired_arm_comparisons(
    rows: Iterable[dict[str, Any]],
    *,
    treatment: str,
    controls: Sequence[str],
    metric_field: str,
    metric_direction: str,
) -> dict[str, dict[str, Any]]:
    if metric_direction not in {"increase", "decrease"}:
        raise ValueError("metric_direction must be increase or decrease")
    by_key: dict[tuple[str, str, str], float] = {}
    for row in rows:
        key = (
            str(row.get("framework") or ""),
            str(row.get("replicate_id") or ""),
            str(row.get("arm") or ""),
        )
        value = row.get(metric_field)
        if key in by_key:
            raise ValueError(f"duplicate paired result row: {key}")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"missing numeric paired metric: {key}")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite paired metric: {key}")
        by_key[key] = number

    pair_ids = sorted(
        (framework, replicate)
        for framework, replicate, arm in by_key
        if arm == treatment
    )
    if not pair_ids:
        raise ValueError("treatment rows are missing")
    comparisons: dict[str, dict[str, Any]] = {}
    for control in controls:
        differences: list[float] = []
        paired_ids: list[str] = []
        for framework, replicate in pair_ids:
            treatment_key = (framework, replicate, treatment)
            control_key = (framework, replicate, control)
            if control_key not in by_key:
                raise ValueError(f"missing paired control row: {control_key}")
            raw = by_key[treatment_key] - by_key[control_key]
            differences.append(raw if metric_direction == "increase" else -raw)
            paired_ids.append(f"{framework}:{replicate}")
        sign_test = exact_paired_sign_test(differences)
        comparisons[control] = {
            "paired_ids": paired_ids,
            "differences_positive_favors_treatment": differences,
            "pair_count": len(differences),
            "mean_difference": statistics.mean(differences),
            "median_difference": statistics.median(differences),
            **sign_test,
        }
    return comparisons


def candidate_validity_summary(
    rows: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    totals: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    overall = [0, 0]
    for row in rows:
        valid = row.get("candidate_valid")
        if not isinstance(valid, bool):
            raise ValueError("candidate validity rows require candidate_valid boolean")
        key = (str(row.get("framework") or ""), str(row.get("arm") or ""))
        totals[key][1] += 1
        totals[key][0] += int(valid)
        overall[1] += 1
        overall[0] += int(valid)

    def summarize(counts: list[int]) -> dict[str, Any]:
        valid, total = counts
        return {
            "valid_candidates": valid,
            "candidate_count": total,
            "validity_rate": valid / total if total else None,
        }

    return {
        "overall": summarize(overall),
        "by_framework_and_arm": {
            f"{framework}:{arm}": summarize(counts)
            for (framework, arm), counts in sorted(totals.items())
        },
    }
