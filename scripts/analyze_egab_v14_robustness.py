#!/usr/bin/env python3
"""Recompute robustness diagnostics for the frozen EGAB V14 core blocks."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.fixed_prior_v9_statistics import exact_paired_sign_test
from scripts.task_prior_contracts import atomic_write_json


DISCORDANT_STRATUM = "literature_only_true"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        raise ValueError("cannot compute a quantile of an empty sequence")
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def describe(values: Sequence[float]) -> dict[str, Any]:
    finite = [float(value) for value in values if math.isfinite(float(value))]
    if not finite:
        raise ValueError("descriptive statistics require finite values")
    q1 = _quantile(finite, 0.25)
    q3 = _quantile(finite, 0.75)
    return {
        "count": len(finite),
        "mean": statistics.mean(finite),
        "median": statistics.median(finite),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "minimum": min(finite),
        "maximum": max(finite),
        **exact_paired_sign_test(finite),
    }


def _metric_fields(pairs: Sequence[dict[str, Any]]) -> tuple[str, str]:
    if not pairs:
        raise ValueError("analysis contains no pairs")
    names = set(pairs[0])
    candidate = sorted(
        name for name in names if name.startswith("candidate_") and name.endswith("_delta")
    )
    final = sorted(
        name for name in names if name.startswith("final_") and name.endswith("_delta")
    )
    if len(candidate) != 1 or len(final) != 1:
        raise ValueError(f"could not identify candidate/final delta fields: {sorted(names)}")
    return candidate[0], final[0]


def _find_contract(analysis_path: Path, task_ids: Sequence[str]) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []
    for path in sorted(analysis_path.parent.glob("*CONTRACT.json")):
        payload = _load(path)
        if payload.get("task_ids") == list(task_ids) and isinstance(
            payload.get("estimator"), dict
        ):
            matches.append(payload)
    if len(matches) != 1:
        raise ValueError(
            f"expected one matching estimator contract beside {analysis_path}, found {len(matches)}"
        )
    return matches[0]


def weighted_estimate(
    pairs: Sequence[dict[str, Any]],
    *,
    metric: str,
    task_ids: Sequence[str],
    probabilities: dict[str, float],
) -> float:
    task_estimates: list[float] = []
    for task_id in task_ids:
        task_pairs = [pair for pair in pairs if pair["task_id"] == task_id]
        estimate = 0.0
        for stratum, probability in probabilities.items():
            values = [
                float(pair[metric])
                for pair in task_pairs
                if pair["stratum"] == stratum
            ]
            if not values:
                raise ValueError(f"missing {task_id}/{stratum} for {metric}")
            estimate += float(probability) * statistics.mean(values)
        task_estimates.append(estimate)
    return statistics.mean(task_estimates)


def weighted_contributions(
    pairs: Sequence[dict[str, Any]],
    *,
    metric: str,
    task_ids: Sequence[str],
    probabilities: dict[str, float],
) -> list[dict[str, Any]]:
    counts = Counter((str(pair["task_id"]), str(pair["stratum"])) for pair in pairs)
    rows: list[dict[str, Any]] = []
    for pair in pairs:
        task_id = str(pair["task_id"])
        stratum = str(pair["stratum"])
        weight = float(probabilities[stratum]) / (
            len(task_ids) * counts[(task_id, stratum)]
        )
        rows.append(
            {
                "pair_id": pair["pair_id"],
                "task_id": task_id,
                "stratum": stratum,
                "delta": float(pair[metric]),
                "estimator_weight": weight,
                "weighted_contribution": weight * float(pair[metric]),
            }
        )
    return rows


def _stratified_bootstrap(
    pairs: Sequence[dict[str, Any]],
    *,
    metric: str,
    task_ids: Sequence[str],
    probabilities: dict[str, float],
    samples: int,
    seed: int,
) -> dict[str, Any]:
    generator = random.Random(seed)
    cells = {
        (task_id, stratum): [
            pair
            for pair in pairs
            if pair["task_id"] == task_id and pair["stratum"] == stratum
        ]
        for task_id in task_ids
        for stratum in probabilities
    }
    draws: list[float] = []
    for _ in range(samples):
        resampled: list[dict[str, Any]] = []
        for rows in cells.values():
            resampled.extend(generator.choice(rows) for _ in rows)
        draws.append(
            weighted_estimate(
                resampled,
                metric=metric,
                task_ids=task_ids,
                probabilities=probabilities,
            )
        )
    singleton_cells = [
        f"{task_id}/{stratum}"
        for (task_id, stratum), rows in cells.items()
        if len(rows) == 1
    ]
    return {
        "method": "task_by_stratum_empirical_bootstrap",
        "sample_count": samples,
        "seed": seed,
        "percentile_95_interval": [_quantile(draws, 0.025), _quantile(draws, 0.975)],
        "fraction_positive": sum(value > 0.0 for value in draws) / len(draws),
        "singleton_cells": singleton_cells,
        "inference_warning": (
            "Descriptive only: singleton task-stratum cells are fixed under resampling, "
            "the two tasks are not resampled as a benchmark population, and model calls "
            "were not generated from controlled decoding seeds."
        ),
    }


def _endpoint_robustness(
    pairs: Sequence[dict[str, Any]],
    *,
    metric: str,
    task_ids: Sequence[str],
    probabilities: dict[str, float],
    bootstrap_samples: int,
    seed: int,
) -> dict[str, Any]:
    estimate = weighted_estimate(
        pairs, metric=metric, task_ids=task_ids, probabilities=probabilities
    )
    contributions = weighted_contributions(
        pairs, metric=metric, task_ids=task_ids, probabilities=probabilities
    )
    largest_positive = max(contributions, key=lambda row: row["weighted_contribution"])
    positive_total = sum(
        max(0.0, float(row["weighted_contribution"])) for row in contributions
    )
    leave_one_pair: list[dict[str, Any]] = []
    unavailable: list[str] = []
    counts = Counter((str(row["task_id"]), str(row["stratum"])) for row in pairs)
    for index, pair in enumerate(pairs):
        key = (str(pair["task_id"]), str(pair["stratum"]))
        if counts[key] == 1:
            unavailable.append(str(pair["pair_id"]))
            continue
        retained = [row for row_index, row in enumerate(pairs) if row_index != index]
        leave_one_pair.append(
            {
                "omitted_pair_id": pair["pair_id"],
                "estimate": weighted_estimate(
                    retained,
                    metric=metric,
                    task_ids=task_ids,
                    probabilities=probabilities,
                ),
            }
        )
    task_only = [
        {
            "task_id": task_id,
            "estimate": weighted_estimate(
                [pair for pair in pairs if pair["task_id"] == task_id],
                metric=metric,
                task_ids=[task_id],
                probabilities=probabilities,
            ),
        }
        for task_id in task_ids
    ]
    strata = {
        stratum: describe(
            [float(pair[metric]) for pair in pairs if pair["stratum"] == stratum]
        )
        for stratum in probabilities
    }
    return {
        "weighted_estimate": estimate,
        "raw_pair_distribution": describe([float(pair[metric]) for pair in pairs]),
        "stratum_distributions": strata,
        "task_only_estimates": task_only,
        "all_task_only_estimates_positive": all(row["estimate"] > 0 for row in task_only),
        "leave_one_pair_estimate_range": (
            [
                min(row["estimate"] for row in leave_one_pair),
                max(row["estimate"] for row in leave_one_pair),
            ]
            if leave_one_pair
            else None
        ),
        "leave_one_pair_unavailable_singleton_strata": unavailable,
        "largest_positive_weighted_pair": largest_positive,
        "largest_positive_share_of_positive_contributions": (
            float(largest_positive["weighted_contribution"]) / positive_total
            if positive_total > 0
            else None
        ),
        "estimate_after_zeroing_largest_positive_pair": estimate
        - float(largest_positive["weighted_contribution"]),
        "stratified_bootstrap": _stratified_bootstrap(
            pairs,
            metric=metric,
            task_ids=task_ids,
            probabilities=probabilities,
            samples=bootstrap_samples,
            seed=seed,
        ),
    }


def analyze_block(
    block: dict[str, Any], *, artifact_root: Path, bootstrap_samples: int, seed: int
) -> dict[str, Any]:
    analysis_path = artifact_root / str(block["analysis_path"])
    analysis = _load(analysis_path)
    pairs = analysis.get("pairs")
    if not isinstance(pairs, list) or not all(isinstance(pair, dict) for pair in pairs):
        raise ValueError(f"analysis pairs are missing: {analysis_path}")
    task_ids = sorted({str(pair["task_id"]) for pair in pairs})
    contract = _find_contract(analysis_path, task_ids)
    probabilities = {
        str(key): float(value)
        for key, value in contract["estimator"]["stratum_probabilities"].items()
    }
    candidate_metric, final_metric = _metric_fields(pairs)
    candidate = _endpoint_robustness(
        pairs,
        metric=candidate_metric,
        task_ids=task_ids,
        probabilities=probabilities,
        bootstrap_samples=bootstrap_samples,
        seed=seed,
    )
    final = _endpoint_robustness(
        pairs,
        metric=final_metric,
        task_ids=task_ids,
        probabilities=probabilities,
        bootstrap_samples=bootstrap_samples,
        seed=seed + 1,
    )
    same_state = [
        float(pair[candidate_metric])
        for pair in pairs
        if pair["stratum"] != DISCORDANT_STRATUM
    ]
    discordant = [
        float(pair[candidate_metric])
        for pair in pairs
        if pair["stratum"] == DISCORDANT_STRATUM
    ]
    return {
        "domain": block["domain"],
        "framework": block["framework"],
        "metric": block["metric"],
        "analysis_path": str(analysis_path),
        "pair_count": len(pairs),
        "task_ids": task_ids,
        "stratum_probabilities": probabilities,
        "candidate_metric_field": candidate_metric,
        "final_metric_field": final_metric,
        "candidate": candidate,
        "final": final,
        "mechanism": {
            "discordant_pair_count": len(discordant),
            "same_state_pair_count": len(same_state),
            "discordant_raw_distribution": describe(discordant),
            "same_state_raw_distribution": describe(same_state),
            "discordant_minus_same_state_raw_mean": statistics.mean(discordant)
            - statistics.mean(same_state),
        },
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 Robustness Audit",
        "",
        "This audit recomputes the four frozen public-only blocks. Metrics are never pooled across domains.",
        "The bootstrap intervals are descriptive, not population-level confidence intervals.",
        "",
        "| Domain | Framework | Endpoint | Weighted | Median | W/T/L | Discordant W/T/L | Largest-hit-zeroed | Bootstrap 95% |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for block in report["blocks"]:
        for endpoint in ("candidate", "final"):
            data = block[endpoint]
            raw = data["raw_pair_distribution"]
            discordant = data["stratum_distributions"][DISCORDANT_STRATUM]
            interval = data["stratified_bootstrap"]["percentile_95_interval"]
            lines.append(
                f"| {block['domain']} | {block['framework']} | {endpoint} | "
                f"{data['weighted_estimate']:+.6f} | {raw['median']:+.6f} | "
                f"{raw['wins']}/{raw['ties']}/{raw['losses']} | "
                f"{discordant['wins']}/{discordant['ties']}/{discordant['losses']} | "
                f"{data['estimate_after_zeroing_largest_positive_pair']:+.6f} | "
                f"[{interval[0]:+.6f}, {interval[1]:+.6f}] |"
            )
    lines.extend(
        [
            "",
            "## Interpretation Boundary",
            "",
            "- The weighted mean is the preregistered task-by-stratum estimand; the raw median and win count answer different robustness questions.",
            "- Discordant strata contain only four pairs per block. Same-state pairs are implementation/placebo checks, not additional draws of the prior mechanism.",
            "- Task-only estimates expose dependence on either benchmark variant. With only two variants per domain, leave-one-task analysis is sensitivity analysis rather than generalization evidence.",
            "- Singleton task-stratum cells are fixed in the bootstrap, so its interval is optimistic and must remain descriptive.",
            "- Hidden endpoint validation is still required before any endpoint-generalization claim.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    parser.add_argument("--bootstrap-samples", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=20260725)
    args = parser.parse_args(argv)
    manifest = _load(args.manifest)
    artifact_root = Path(str(manifest["artifact_root"]))
    blocks = [
        analyze_block(
            block,
            artifact_root=artifact_root,
            bootstrap_samples=args.bootstrap_samples,
            seed=args.seed + index * 100,
        )
        for index, block in enumerate(manifest["core_blocks"])
    ]
    report = {
        "contract_version": "egab.v14.robustness_audit.v1",
        "source_manifest": str(args.manifest.resolve()),
        "cross_domain_metric_pooling_performed": False,
        "formal_population_significance_claim_made": False,
        "blocks": blocks,
    }
    atomic_write_json(args.output_json, report)
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(_markdown(report), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
