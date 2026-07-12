#!/usr/bin/env python3
"""Analyze finite-budget effects of frozen Bayesian task priors."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
from pathlib import Path
from statistics import mean, stdev
from typing import Any

from scripts.theory_alignment import theory_alignment


BLOCK_FIELDS = ("task_id", "framework", "seed")
EXPECTED_ARMS = ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR")
MECHANISM_PRIOR_KINDS = {
    "UNIFORM_PRIOR": "uniform",
    "EGAB_PRIOR": "evidence_conditioned",
}


def _finite(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be finite") from exc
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
    return [
        row["difference"]
        for row in _paired_block_differences(
            rows, metric=metric, treatment=treatment, control=control
        )
    ]


def _paired_block_differences(
    rows: list[dict[str, object]],
    *,
    metric: str,
    treatment: str,
    control: str,
) -> list[dict[str, object]]:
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
    differences: list[dict[str, object]] = []
    for key in sorted(blocks, key=lambda value: tuple(str(item) for item in value)):
        by_arm = blocks[key]
        if set(by_arm) != {treatment, control}:
            raise ValueError(f"incomplete paired block: {key}")
        treatment_value = _finite(by_arm[treatment].get(metric), metric)
        control_value = _finite(by_arm[control].get(metric), metric)
        differences.append(
            {
                **dict(zip(BLOCK_FIELDS, key, strict=True)),
                "difference": treatment_value - control_value,
            }
        )
    return differences


def standardized_paired_effect_size(values: list[float]) -> float | None:
    checked = [_finite(value, "paired difference") for value in values]
    if len(checked) < 2:
        return None
    standard_deviation = stdev(checked)
    if math.isclose(standard_deviation, 0.0, abs_tol=1e-15):
        return None
    return mean(checked) / standard_deviation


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


def _comparison_summary(
    rows: list[dict[str, object]],
    *,
    treatment: str,
    control: str,
    metric: str,
    analysis_seed: int,
) -> dict[str, object]:
    paired_rows = _paired_block_differences(
        rows, metric=metric, treatment=treatment, control=control
    )
    differences = [float(row["difference"]) for row in paired_rows]
    per_task = []
    for task_id in sorted({str(row["task_id"]) for row in paired_rows}):
        task_differences = [
            float(row["difference"])
            for row in paired_rows
            if str(row["task_id"]) == task_id
        ]
        per_task.append(
            {
                "task_id": task_id,
                "paired_block_count": len(task_differences),
                "mean_delta": mean(task_differences),
                "standardized_paired_effect_size": standardized_paired_effect_size(
                    task_differences
                ),
                "bootstrap_ci95": list(
                    bootstrap_mean_ci(task_differences, seed=analysis_seed)
                ),
                "paired_differences": task_differences,
            }
        )
    return {
        "control_arm": control,
        "treatment_arm": treatment,
        "metric": metric,
        "paired_block_count": len(differences),
        "mean_delta": mean(differences),
        "standardized_paired_effect_size": standardized_paired_effect_size(differences),
        "standardized_paired_effect_size_method": "cohen_dz",
        "bootstrap_ci95": list(bootstrap_mean_ci(differences, seed=analysis_seed)),
        "paired_differences": differences,
        "per_task": per_task,
        "pooled_scope": "exploratory",
    }


def _average_ranks(values: list[float]) -> list[float]:
    ordered = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        average_rank = (start + 1 + end) / 2.0
        for index in ordered[start:end]:
            ranks[index] = average_rank
        start = end
    return ranks


def _rank_correlation(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_ranks = _average_ranks(left)
    right_ranks = _average_ranks(right)
    left_mean = mean(left_ranks)
    right_mean = mean(right_ranks)
    numerator = sum(
        (left_value - left_mean) * (right_value - right_mean)
        for left_value, right_value in zip(left_ranks, right_ranks, strict=True)
    )
    left_scale = sum((value - left_mean) ** 2 for value in left_ranks)
    right_scale = sum((value - right_mean) ** 2 for value in right_ranks)
    denominator = math.sqrt(left_scale * right_scale)
    if math.isclose(denominator, 0.0, abs_tol=1e-15):
        return None
    return numerator / denominator


def _route_probabilities(prior: dict[str, object]) -> dict[str, float]:
    routes = prior.get("routes")
    if not isinstance(routes, list):
        raise ValueError("mechanism prior routes must be a list")
    if len(routes) < 2:
        raise ValueError("mechanism prior must contain at least two routes")
    probabilities: dict[str, float] = {}
    for route in routes:
        if not isinstance(route, dict):
            raise ValueError("mechanism prior route must be an object")
        route_id = str(route.get("route_id") or "")
        if not route_id or route_id in probabilities:
            raise ValueError(
                "mechanism prior route_id values must be present and unique"
            )
        probability = _finite(
            route.get("prior_probability"), "prior_probability"
        )
        if not 0.0 <= probability <= 1.0:
            raise ValueError("mechanism prior probabilities must be in [0, 1]")
        probabilities[route_id] = probability
    if not math.isclose(
        sum(probabilities.values()), 1.0, rel_tol=0.0, abs_tol=1e-9
    ):
        raise ValueError("mechanism prior probabilities must sum to 1")
    return probabilities


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _prior_canonical_sha256(prior: dict[str, object]) -> str:
    encoded = json.dumps(
        prior, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _binary_outcome(value: object) -> float | None:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:
            return None
        if not math.isfinite(number):
            return None
        if number in {0.0, 1.0}:
            return number
    return None


def _route_level_prior_calibration(
    rows: list[dict[str, object]],
) -> dict[str, object]:
    outcome_errors: list[float] = []
    outcome_row_count = 0
    invalid_outcome_row_count = 0
    incomplete_outcome_row_count = 0
    rows_with_outcomes = 0
    for row in rows:
        if "route_outcomes" not in row:
            continue
        rows_with_outcomes += 1
        outcomes = row.get("route_outcomes")
        if not isinstance(outcomes, dict) or not outcomes:
            invalid_outcome_row_count += 1
            continue
        probabilities = _route_probabilities(row["prior"])
        if set(outcomes) != set(probabilities):
            invalid_outcome_row_count += 1
            incomplete_outcome_row_count += 1
            continue
        row_errors: list[float] = []
        for route_id, raw_outcome in outcomes.items():
            outcome = _binary_outcome(raw_outcome)
            if route_id not in probabilities or outcome is None:
                row_errors = []
                break
            row_errors.append((probabilities[route_id] - outcome) ** 2)
        if not row_errors:
            invalid_outcome_row_count += 1
            continue
        outcome_errors.extend(row_errors)
        outcome_row_count += 1
    if not outcome_errors:
        return {
            "status": "not_available",
            "reason": (
                "route_outcomes missing"
                if rows_with_outcomes == 0
                else (
                    "no complete route outcome rows"
                    if incomplete_outcome_row_count
                    else "no valid route outcomes"
                )
            ),
            "outcome_count": 0,
            "invalid_outcome_row_count": invalid_outcome_row_count,
        }
    return {
        "status": "available",
        "metric": "mean_route_outcome_brier_score",
        "mean_route_outcome_brier_score": mean(outcome_errors),
        "outcome_count": len(outcome_errors),
        "route_outcome_row_count": outcome_row_count,
        "invalid_outcome_row_count": invalid_outcome_row_count,
    }


def _mechanism_counts(
    *,
    input_row_count: int,
    accepted_row_count: int,
    missing_row_count: int,
    invalid_reasons: dict[str, int],
) -> dict[str, object]:
    return {
        "input_row_count": input_row_count,
        "accepted_row_count": accepted_row_count,
        "missing_row_count": missing_row_count,
        "invalid_row_count": sum(invalid_reasons.values()),
        "invalid_reasons": dict(sorted(invalid_reasons.items())),
    }


def _expected_mechanism_prior_map(
    value: object,
) -> dict[tuple[str, str], dict[str, str]]:
    if value is None:
        raise ValueError("expected_mechanism_priors missing")
    if not isinstance(value, list) or not value:
        raise ValueError("expected_mechanism_priors must be a non-empty list")
    expected: dict[tuple[str, str], dict[str, str]] = {}
    for row in value:
        if not isinstance(row, dict):
            raise ValueError("expected mechanism prior must be an object")
        task_id = str(row.get("task_id") or "")
        arm = str(row.get("arm") or "")
        prior_hash = row.get("prior_canonical_sha256")
        bundle_hash = row.get("artifact_bundle_sha256")
        if not task_id or arm not in MECHANISM_PRIOR_KINDS:
            raise ValueError("expected mechanism prior identity is invalid")
        if not _is_sha256(prior_hash) or not _is_sha256(bundle_hash):
            raise ValueError("expected mechanism hashes must be lowercase sha256")
        key = (task_id, arm)
        if key in expected:
            raise ValueError(f"duplicate expected mechanism prior: {key}")
        expected[key] = {
            "prior_canonical_sha256": str(prior_hash),
            "artifact_bundle_sha256": str(bundle_hash),
        }
    return expected


def _mechanism_analysis(
    rows: object, expected_mechanism_priors: object
) -> dict[str, object]:
    if rows is None or rows == []:
        return {
            "status": "not_available",
            "reason": "mechanism_rows missing",
            **_mechanism_counts(
                input_row_count=0,
                accepted_row_count=0,
                missing_row_count=0,
                invalid_reasons={},
            ),
        }
    if not isinstance(rows, list):
        return {
            "status": "not_available",
            "reason": "mechanism_rows must be a list",
            **_mechanism_counts(
                input_row_count=0,
                accepted_row_count=0,
                missing_row_count=0,
                invalid_reasons={"mechanism_rows_not_list": 1},
            ),
        }
    try:
        expected_priors = _expected_mechanism_prior_map(expected_mechanism_priors)
    except ValueError as exc:
        return {
            "status": "not_available",
            "reason": "mechanism trust contract unavailable",
            "trust_reason": str(exc),
            **_mechanism_counts(
                input_row_count=len(rows),
                accepted_row_count=0,
                missing_row_count=0,
                invalid_reasons={"invalid_expected_mechanism_priors": 1},
            ),
        }
    grouped: dict[str, list[dict[str, object]]] = {}
    required = {
        "arm",
        "task_id",
        "framework",
        "seed",
        "prior",
        "prior_canonical_sha256",
        "artifact_bundle_sha256",
        "trace",
    }
    missing_row_count = 0
    invalid_reasons: dict[str, int] = {}

    def reject(reason: str) -> None:
        invalid_reasons[reason] = invalid_reasons.get(reason, 0) + 1

    for row in rows:
        if row is None:
            missing_row_count += 1
            continue
        if not isinstance(row, dict) or not required.issubset(row):
            reject("incomplete_row")
            continue
        arm = str(row.get("arm") or "")
        if (
            arm not in MECHANISM_PRIOR_KINDS
            or not isinstance(row.get("prior"), dict)
            or not isinstance(row.get("trace"), dict)
        ):
            reject("invalid_prior_or_trace")
            continue
        try:
            _route_probabilities(row["prior"])
        except (TypeError, ValueError):
            reject("invalid_prior_routes")
            continue
        prior = row["prior"]
        trace = row["trace"]
        try:
            canonical_sha256 = _prior_canonical_sha256(prior)
        except (TypeError, ValueError):
            reject("invalid_mechanism_contract")
            continue
        if (
            prior.get("contract_version") != "egab.bayesian_prior.v1"
            or prior.get("prior_kind") != MECHANISM_PRIOR_KINDS[arm]
            or not _is_sha256(prior.get("evidence_snapshot_sha256"))
            or row.get("prior_canonical_sha256") != canonical_sha256
            or not _is_sha256(row.get("artifact_bundle_sha256"))
            or trace.get("artifact_bundle_sha256")
            != row.get("artifact_bundle_sha256")
        ):
            reject("invalid_mechanism_contract")
            continue
        expected = expected_priors.get((str(row.get("task_id") or ""), arm))
        if expected is None:
            reject("mechanism_hash_not_preregistered")
            continue
        if (
            row.get("prior_canonical_sha256")
            != expected["prior_canonical_sha256"]
            or row.get("artifact_bundle_sha256")
            != expected["artifact_bundle_sha256"]
        ):
            reject("mechanism_hash_mismatch")
            continue
        grouped.setdefault(arm, []).append(row)

    counts = _mechanism_counts(
        input_row_count=len(rows),
        accepted_row_count=sum(len(arm_rows) for arm_rows in grouped.values()),
        missing_row_count=missing_row_count,
        invalid_reasons=invalid_reasons,
    )
    if not grouped:
        return {
            "status": "not_available",
            "reason": "no valid mechanism rows",
            **counts,
        }

    by_arm: dict[str, dict[str, object]] = {}
    for arm, arm_rows in sorted(grouped.items()):
        valid_rows = [
            row for row in arm_rows if row["trace"].get("trace_status") == "valid"
        ]
        missing_count = sum(
            row["trace"].get("trace_status") == "missing" for row in arm_rows
        )
        invalid_count = len(arm_rows) - len(valid_rows) - missing_count
        adoption_counts: dict[str, int] = {}
        selected_masses: list[float] = []
        top_adoptions: list[float] = []
        prior_values: list[float] = []
        action_values: list[float] = []
        brier_scores: list[float] = []
        for row in valid_rows:
            trace = row["trace"]
            prior = row["prior"]
            route_id = str(trace.get("initial_route_id") or "")
            if route_id:
                adoption_counts[route_id] = adoption_counts.get(route_id, 0) + 1
            probabilities = _route_probabilities(prior)
            if not probabilities or route_id not in probabilities:
                continue
            selected_masses.append(probabilities[route_id])
            maximum = max(probabilities.values())
            top_adoptions.append(float(probabilities[route_id] == maximum))
            for candidate_id, probability in probabilities.items():
                prior_values.append(probability)
                action_values.append(float(candidate_id == route_id))
            brier_scores.append(
                sum(
                    (probability - float(candidate_id == route_id)) ** 2
                    for candidate_id, probability in probabilities.items()
                )
            )
        adoption_total = sum(adoption_counts.values())
        by_arm[arm] = {
            "row_count": len(arm_rows),
            "valid_trace_count": len(valid_rows),
            "missing_trace_count": missing_count,
            "invalid_trace_count": invalid_count,
            "initial_route_adoption": {
                route_id: {
                    "count": count,
                    "rate": count / adoption_total,
                }
                for route_id, count in sorted(adoption_counts.items())
            },
            "mean_selected_prior_mass": mean(selected_masses)
            if selected_masses
            else None,
            "top_prior_adoption_rate": mean(top_adoptions) if top_adoptions else None,
            "prior_action_rank_correlation": _rank_correlation(
                prior_values, action_values
            ),
            "route_selection_brier_score": mean(brier_scores) if brier_scores else None,
            "route_level_prior_calibration": _route_level_prior_calibration(arm_rows),
        }
    has_usable_observations = any(
        summary["route_selection_brier_score"] is not None
        or summary["route_level_prior_calibration"]["status"] == "available"
        for summary in by_arm.values()
    )
    return {
        "status": "available" if has_usable_observations else "not_available",
        **(
            {}
            if has_usable_observations
            else {"reason": "no usable mechanism observations"}
        ),
        "action_metrics_source": (
            "preregistered_frozen_prior_hashes_and_valid_trace_only"
        ),
        "route_level_prior_calibration_source": (
            "preregistered_frozen_prior_hashes_and_route_outcomes_only"
        ),
        "endpoint_conditioning": "none",
        "route_selection_brier_score_definition": (
            "mean multiclass Brier score between frozen route probabilities and "
            "the one-hot initial route action; lower is better"
        ),
        "by_arm": by_arm,
        **counts,
    }


def _validate_trajectory_coverage(
    expected_blocks: object, trajectories: list[object]
) -> None:
    if not isinstance(expected_blocks, list) or not expected_blocks:
        raise ValueError("analysis input requires non-empty expected_blocks list")
    expected: set[tuple[object, ...]] = set()
    for block in expected_blocks:
        if not isinstance(block, dict) or not all(
            field in block for field in BLOCK_FIELDS
        ):
            raise ValueError("expected block requires task_id, framework, and seed")
        key = tuple(block[field] for field in BLOCK_FIELDS)
        if not str(key[0]).strip() or not str(key[1]).strip() or key[2] in (None, ""):
            raise ValueError("expected block identity must be complete")
        try:
            duplicate = key in expected
        except TypeError as exc:
            raise ValueError("expected block identity must be scalar") from exc
        if duplicate:
            raise ValueError(f"duplicate expected block: {key}")
        expected.add(key)

    observed: dict[tuple[object, ...], set[str]] = {}
    for row in trajectories:
        if not isinstance(row, dict):
            raise ValueError("trajectory row must be an object")
        key = tuple(row.get(field) for field in BLOCK_FIELDS)
        if key not in expected:
            raise ValueError(f"trajectory block coverage differs from expected_blocks: {key}")
        arm = str(row.get("arm") or "")
        block_arms = observed.setdefault(key, set())
        if arm in block_arms:
            raise ValueError(f"duplicate trajectory arm in block: {key} {arm}")
        block_arms.add(arm)
    if set(observed) != expected:
        raise ValueError("trajectory block coverage differs from expected_blocks")
    required_arms = set(EXPECTED_ARMS)
    for key, arms in observed.items():
        if arms != required_arms:
            raise ValueError(f"trajectory arm coverage differs in block: {key}")


def _theory_alignment_analysis(
    rows: object,
    expected_rows: object,
    contracts: dict[str, object],
    uniform_comparison: dict[str, object],
) -> dict[str, object]:
    if rows is None or rows == []:
        return {
            "status": "not_available",
            "reason": "route_probe_rows missing",
            "accepted_row_count": 0,
            "invalid_reasons": {},
        }
    if not isinstance(rows, list) or not isinstance(expected_rows, list):
        return {
            "status": "not_available",
            "reason": "route probe trust contract unavailable",
            "accepted_row_count": 0,
            "invalid_reasons": {"invalid_probe_contract": 1},
        }
    expected: dict[str, tuple[str, str]] = {}
    for row in expected_rows:
        if not isinstance(row, dict):
            continue
        task_id = str(row.get("task_id") or "")
        prior_hash = row.get("prior_canonical_sha256")
        bundle_hash = row.get("artifact_bundle_sha256")
        if task_id and _is_sha256(prior_hash) and _is_sha256(bundle_hash):
            expected[task_id] = (str(prior_hash), str(bundle_hash))
    observed_by_task = {
        str(row["task_id"]): float(row["mean_delta"])
        for row in uniform_comparison.get("per_task", [])
        if isinstance(row, dict)
    }
    invalid_reasons: dict[str, int] = {}
    per_task: list[dict[str, object]] = []

    def reject(reason: str) -> None:
        invalid_reasons[reason] = invalid_reasons.get(reason, 0) + 1

    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            reject("invalid_probe_row")
            continue
        task_id = str(row.get("task_id") or "")
        prior = row.get("prior")
        outcomes = row.get("route_outcomes")
        contract = contracts.get(task_id)
        if (
            not task_id
            or task_id in seen
            or not isinstance(prior, dict)
            or prior.get("contract_version") != "egab.bayesian_prior.v2"
            or not isinstance(outcomes, dict)
            or not isinstance(contract, dict)
        ):
            reject("invalid_probe_row")
            continue
        seen.add(task_id)
        expected_hashes = expected.get(task_id)
        try:
            canonical_hash = _prior_canonical_sha256(prior)
        except (TypeError, ValueError):
            reject("invalid_probe_row")
            continue
        if (
            expected_hashes is None
            or row.get("prior_canonical_sha256") != canonical_hash
            or row.get("prior_canonical_sha256") != expected_hashes[0]
            or row.get("artifact_bundle_sha256") != expected_hashes[1]
        ):
            reject("probe_hash_mismatch")
            continue
        try:
            diagnostic = theory_alignment(
                _route_probabilities(prior),
                {str(key): _finite(value, "route outcome") for key, value in outcomes.items()},
                early_horizon=int(contract.get("early_horizon", 0)),
            )
        except (TypeError, ValueError):
            reject("invalid_probe_outcomes")
            continue
        observed = observed_by_task.get(task_id)
        if observed is None:
            reject("missing_observed_uniform_effect")
            continue
        observed_sign = 0 if math.isclose(observed, 0.0, abs_tol=1e-15) else (1 if observed > 0 else -1)
        per_task.append(
            {
                "task_id": task_id,
                **diagnostic,
                "observed_egab_minus_uniform": observed,
                "observed_lift_sign": observed_sign,
                "sign_concordant": observed_sign == diagnostic["predicted_lift_sign"],
            }
        )
    if not per_task:
        return {
            "status": "not_available",
            "reason": "no trusted complete route probes",
            "accepted_row_count": 0,
            "invalid_reasons": dict(sorted(invalid_reasons.items())),
        }
    predicted = [float(row["predicted_early_auc_lift"]) for row in per_task]
    observed = [float(row["observed_egab_minus_uniform"]) for row in per_task]
    return {
        "status": "available",
        "per_task": sorted(per_task, key=lambda row: str(row["task_id"])),
        "accepted_row_count": len(per_task),
        "invalid_reasons": dict(sorted(invalid_reasons.items())),
        "sign_concordance_rate": mean(
            float(row["sign_concordant"]) for row in per_task
        ),
        "exploratory_cross_task_rank_correlation": _rank_correlation(predicted, observed),
        "endpoint_conditioning": "none",
    }


def analyze_payload(payload: dict[str, object]) -> dict[str, object]:
    contracts = payload.get("metric_contracts")
    trajectories = payload.get("trajectories")
    if not isinstance(contracts, dict) or not isinstance(trajectories, list):
        raise ValueError("analysis input requires metric_contracts and trajectories")
    _validate_trajectory_coverage(payload.get("expected_blocks"), trajectories)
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

    analysis_seed = int(payload.get("analysis_seed", 20260712))
    primary_comparisons = [
        _comparison_summary(
            summaries,
            metric="early_best_so_far_auc",
            treatment="EGAB_PRIOR",
            control=control,
            analysis_seed=analysis_seed,
        )
        for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR")
    ]
    supporting = _comparison_summary(
        summaries,
        metric="early_best_so_far_auc",
        treatment="EGAB_PRIOR",
        control="NO_PRIOR",
        analysis_seed=analysis_seed,
    )
    supporting["evidential_role"] = "supporting_only_not_bayesian_mechanism_evidence"
    uniform_comparison = next(
        row for row in primary_comparisons if row["control_arm"] == "UNIFORM_PRIOR"
    )
    return {
        "contract_version": "egab.bayesian_prior_analysis.v1",
        "status": "ok",
        "trajectory_summaries": summaries,
        "primary_comparisons": primary_comparisons,
        "supporting_comparisons": [supporting],
        "mechanism_analysis": _mechanism_analysis(
            payload.get("mechanism_rows"),
            payload.get("expected_mechanism_priors"),
        ),
        "theory_alignment_analysis": _theory_alignment_analysis(
            payload.get("route_probe_rows"),
            payload.get("expected_route_probes"),
            contracts,
            uniform_comparison,
        ),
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
