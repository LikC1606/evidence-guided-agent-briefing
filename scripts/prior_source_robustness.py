#!/usr/bin/env python3
"""Audit source sensitivity of a compiled latent scientific prior."""

from __future__ import annotations

import copy
import json
import math
from typing import Any

from scripts.fixed_task_prior import validate_task_start_prior
from scripts.latent_scientific_prior import validate_latent_scientific_prior


CONTRACT = "egab.prior_source_robustness.v1"
MAX_ABSOLUTE_SHIFT = 0.15


def _probability(log_evidence: float, kappa: float) -> float:
    value = 1.0 / (1.0 + math.exp(-kappa * log_evidence))
    return min(0.9, max(0.1, value))


def compile_prior_source_robustness(
    latent_prior: dict[str, Any],
) -> dict[str, object]:
    errors = validate_latent_scientific_prior(latent_prior)
    if errors:
        raise ValueError("; ".join(errors))
    compiler = latent_prior.get("compiler")
    if not isinstance(compiler, dict):
        raise ValueError("latent prior compiler metadata is missing")
    kappa = float(compiler["kappa"])
    factor_rows: list[dict[str, object]] = []
    for factor in latent_prior["properties"]:
        contributions = factor.get("source_contributions")
        if not isinstance(contributions, list) or not contributions:
            raise ValueError("latent factor source contributions are missing")
        original = float(factor["prior_probability"])
        leave_one_out: list[dict[str, object]] = []
        for contribution in contributions:
            source_id = str(contribution["source_id"])
            reduced_log_evidence = float(factor["log_evidence"]) - float(
                contribution["log_evidence_contribution"]
            )
            leave_one_out.append(
                {
                    "source_id": source_id,
                    "probability_true": _probability(reduced_log_evidence, kappa),
                }
            )
        probabilities = [
            original,
            *(float(row["probability_true"]) for row in leave_one_out),
        ]
        crosses_neutral = min(probabilities) < 0.5 < max(probabilities)
        maximum_shift = max(abs(value - original) for value in probabilities)
        source_diverse = int(factor["independent_source_count"]) >= 2
        robust = (
            source_diverse
            and not crosses_neutral
            and maximum_shift <= MAX_ABSOLUTE_SHIFT
        )
        factor_rows.append(
            {
                "factor_id": factor["property_id"],
                "original_probability_true": original,
                "minimum_leave_one_out_probability_true": min(probabilities),
                "maximum_leave_one_out_probability_true": max(probabilities),
                "maximum_absolute_shift": maximum_shift,
                "crosses_neutral": crosses_neutral,
                "source_diverse": source_diverse,
                "robust": robust,
                "leave_one_source_out": leave_one_out,
            }
        )
    robust_ids = [str(row["factor_id"]) for row in factor_rows if row["robust"]]
    fragile_ids = [str(row["factor_id"]) for row in factor_rows if not row["robust"]]
    return {
        "contract_version": CONTRACT,
        "task_id": latent_prior["task_id"],
        "decision_policy": "soft_full_vector_no_global_map",
        "maximum_absolute_shift": MAX_ABSOLUTE_SHIFT,
        "status": "ready" if robust_ids else "abstain",
        "robust_factor_ids": robust_ids,
        "fragile_factor_ids": fragile_ids,
        "factor_count": len(factor_rows),
        "factors": factor_rows,
    }


def neutralize_fragile_factors(
    task_start_prior: dict[str, Any], robustness_report: dict[str, Any]
) -> dict[str, Any]:
    if robustness_report.get("contract_version") != CONTRACT:
        raise ValueError("invalid prior robustness report")
    if robustness_report.get("task_id") != task_start_prior.get("task_id"):
        raise ValueError("prior robustness task mismatch")
    fragile = set(robustness_report.get("fragile_factor_ids", []))
    projected = copy.deepcopy(task_start_prior)
    for factor in projected["factors"]:
        if factor["factor_id"] in fragile:
            factor["probability_true"] = 0.5
            factor["probability_false"] = 0.5
            factor["informative"] = False
    informative_count = sum(bool(row["informative"]) for row in projected["factors"])
    projected["informative_factor_count"] = informative_count
    projected["prior_readiness"] = "ready" if informative_count >= 1 else "abstain"
    errors = validate_task_start_prior(projected)
    if errors:
        raise ValueError("; ".join(errors))
    return projected


def main() -> int:
    raise SystemExit("Use compile_prior_source_robustness from the pipeline.")


if __name__ == "__main__":
    main()
