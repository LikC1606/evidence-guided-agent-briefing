#!/usr/bin/env python3
"""Condition a factor prior with a small Bayesian model of label-free metadata."""

from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np
from scipy.special import expit

from scripts.reference_class_predictive_prior import (
    VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL,
    predictive_factor_text_sha256,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


CONTRACT = "egab.contextual_metadata_prior.v1"
FEATURES = ("log_feature_count", "categorical_fraction")
COEFFICIENT_PRIOR_STANDARD_DEVIATION = 1.0
INTERVAL_METHOD = "visible_task_lr_transformed_beta_equal_tail"
CATEGORICAL_TYPES = frozenset({"binary", "categorical", "nominal", "ordinal"})
UNIFORM_BRIER = 0.25


def metadata_context(feature_type_counts: dict[str, Any]) -> dict[str, float]:
    if not isinstance(feature_type_counts, dict) or not feature_type_counts:
        raise ValueError("feature_type_counts must be a non-empty object")
    counts: dict[str, int] = {}
    for name, value in feature_type_counts.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("feature type names must be non-empty")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("feature type counts must be non-negative integers")
        counts[name] = value
    total = sum(counts.values())
    if total <= 0:
        raise ValueError("feature type counts must contain at least one feature")
    categorical = sum(
        count for name, count in counts.items() if name in CATEGORICAL_TYPES
    )
    return {
        "feature_count": float(total),
        "log_feature_count": math.log1p(total),
        "categorical_fraction": categorical / total,
    }


def _design(contexts: list[dict[str, float]]) -> np.ndarray:
    return np.asarray(
        [[context[name] for name in FEATURES] for context in contexts], dtype=float
    )


def _fit_laplace(contexts: list[dict[str, float]], states: list[int]) -> dict[str, Any]:
    if len(contexts) != len(states) or len(states) < 5 or len(set(states)) != 2:
        raise ValueError("contextual prior requires at least five binary-state cases")
    raw = _design(contexts)
    mean = raw.mean(axis=0)
    scale = raw.std(axis=0)
    scale[scale == 0.0] = 1.0
    design = np.column_stack([np.ones(len(raw)), (raw - mean) / scale])
    target = np.asarray(states, dtype=float)
    precision = 1.0 / (COEFFICIENT_PRIOR_STANDARD_DEVIATION**2)
    coefficients = np.zeros(design.shape[1], dtype=float)
    converged = False
    for _ in range(100):
        probabilities = expit(design @ coefficients)
        weights = probabilities * (1.0 - probabilities)
        hessian = design.T @ (weights[:, None] * design) + precision * np.eye(
            design.shape[1]
        )
        gradient = design.T @ (target - probabilities) - precision * coefficients
        step = np.linalg.solve(hessian, gradient)
        coefficients += step
        if float(np.max(np.abs(step))) < 1e-10:
            converged = True
            break
    if not converged:
        raise ValueError("contextual prior Laplace fit did not converge")
    probabilities = expit(design @ coefficients)
    weights = probabilities * (1.0 - probabilities)
    hessian = design.T @ (weights[:, None] * design) + precision * np.eye(
        design.shape[1]
    )
    covariance = np.linalg.inv(hessian)
    return {
        "mean": mean,
        "scale": scale,
        "coefficients": coefficients,
        "covariance": covariance,
    }


def _predict(model: dict[str, Any], contexts: list[dict[str, float]]) -> np.ndarray:
    raw = _design(contexts)
    design = np.column_stack(
        [np.ones(len(raw)), (raw - model["mean"]) / model["scale"]]
    )
    latent_mean = design @ model["coefficients"]
    latent_variance = np.einsum("ij,jk,ik->i", design, model["covariance"], design)
    attenuation = np.sqrt(1.0 + math.pi * latent_variance / 8.0)
    return expit(latent_mean / attenuation)


def _global_loo_predictions(cases: list[dict[str, Any]]) -> list[float]:
    predictions = [0.0] * len(cases)
    groups = sorted({str(row["source_family"]) for row in cases})
    for group in groups:
        retained = [row for row in cases if row["source_family"] != group]
        probability = (1 + sum(row["state"] == "true" for row in retained)) / (
            2 + len(retained)
        )
        for index, row in enumerate(cases):
            if row["source_family"] == group:
                predictions[index] = probability
    return predictions


def source_family_loo_report(cases: list[dict[str, Any]]) -> dict[str, Any]:
    _validate_cases(cases)
    predictions = [0.0] * len(cases)
    groups = sorted({str(row["source_family"]) for row in cases})
    for group in groups:
        retained = [row for row in cases if row["source_family"] != group]
        held_out = [
            (index, row)
            for index, row in enumerate(cases)
            if row["source_family"] == group
        ]
        model = _fit_laplace(
            [row["context"] for row in retained],
            [int(row["state"] == "true") for row in retained],
        )
        values = _predict(model, [row["context"] for _, row in held_out])
        for (index, _), value in zip(held_out, values, strict=True):
            predictions[index] = float(value)
    truths = [int(row["state"] == "true") for row in cases]
    global_predictions = _global_loo_predictions(cases)
    contextual_brier = sum(
        (prediction - truth) ** 2
        for prediction, truth in zip(predictions, truths, strict=True)
    ) / len(cases)
    global_brier = sum(
        (prediction - truth) ** 2
        for prediction, truth in zip(global_predictions, truths, strict=True)
    ) / len(cases)
    return {
        "case_count": len(cases),
        "source_family_count": len(groups),
        "contextual_brier": round(contextual_brier, 12),
        "global_beta_brier": round(global_brier, 12),
        "uniform_brier": UNIFORM_BRIER,
        "contextual_beats_global": contextual_brier < global_brier,
        "contextual_beats_uniform": contextual_brier < UNIFORM_BRIER,
        "probability_min": round(min(predictions), 12),
        "probability_max": round(max(predictions), 12),
    }


def _validate_cases(cases: list[dict[str, Any]]) -> None:
    if not isinstance(cases, list) or len(cases) < 5:
        raise ValueError("contextual prior cases are insufficient")
    source_ids: set[str] = set()
    states: set[str] = set()
    for row in cases:
        if not isinstance(row, dict):
            raise ValueError("contextual prior cases must be objects")
        source_id = row.get("source_id")
        family = row.get("source_family")
        state = row.get("state")
        if not isinstance(source_id, str) or not source_id:
            raise ValueError("contextual prior source IDs are invalid")
        if source_id in source_ids:
            raise ValueError("contextual prior source IDs must be unique")
        if not isinstance(family, str) or not family:
            raise ValueError("contextual prior source families are invalid")
        if state not in {"true", "false"}:
            raise ValueError("contextual prior states must be binary")
        context = row.get("context")
        if not isinstance(context, dict) or set(FEATURES) - set(context):
            raise ValueError("contextual prior metadata context is incomplete")
        source_ids.add(source_id)
        states.add(str(state))
    if states != {"true", "false"}:
        raise ValueError("contextual prior requires both states")


def _odds(probability: float) -> float:
    if not 0.0 < probability < 1.0:
        raise ValueError("strict probability required")
    return probability / (1.0 - probability)


def _odds_update(probability: float, likelihood_ratio: float) -> float:
    if probability <= 0.0:
        return 0.0
    if probability >= 1.0:
        return 1.0
    numerator = probability * likelihood_ratio
    return numerator / (numerator + 1.0 - probability)


def condition_predictive_prior_on_metadata(
    base_prior: dict[str, Any],
    *,
    cases: list[dict[str, Any]],
    target_context: dict[str, float],
) -> tuple[dict[str, Any], dict[str, Any]]:
    errors = validate_reference_class_predictive_prior(base_prior)
    if errors:
        raise ValueError("; ".join(errors))
    if len(base_prior["factors"]) != 1:
        raise ValueError("contextual metadata prior currently requires one factor")
    _validate_cases(cases)
    if set(FEATURES) - set(target_context):
        raise ValueError("target metadata context is incomplete")
    factor = base_prior["factors"][0]
    expected_source_ids = {str(row["source_id"]) for row in factor["source_refs"]}
    if {str(row["source_id"]) for row in cases} != expected_source_ids:
        raise ValueError("contextual cases do not match base-prior source refs")
    loo = source_family_loo_report(cases)
    if not loo["contextual_beats_global"] or not loo["contextual_beats_uniform"]:
        raise ValueError("contextual metadata prior failed its calibration gate")

    model = _fit_laplace(
        [row["context"] for row in cases],
        [int(row["state"] == "true") for row in cases],
    )
    contextual_probability = float(_predict(model, [target_context])[0])
    base_probability = float(factor["probability_true"])
    likelihood_ratio = _odds(contextual_probability) / _odds(base_probability)
    conditioned = copy.deepcopy(base_prior)
    conditioned["probability_model"] = VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL
    conditioned_factor = conditioned["factors"][0]
    interval = factor["credible_interval"]
    conditioned_factor["credible_interval"] = {
        "level": interval["level"],
        "lower": round(_odds_update(float(interval["lower"]), likelihood_ratio), 12),
        "upper": round(_odds_update(float(interval["upper"]), likelihood_ratio), 12),
        "method": INTERVAL_METHOD,
    }
    conditioned_factor["probability_true"] = round(contextual_probability, 12)
    conditioned_factor["probability_false"] = round(1.0 - contextual_probability, 12)
    conditioned_factor["leave_one_source_out"] = {
        "probability_min": loo["probability_min"],
        "probability_max": loo["probability_max"],
        "direction_stable": (
            loo["probability_min"] > 0.5 or loo["probability_max"] < 0.5
        ),
    }
    conditioned["factor_text_sha256"] = predictive_factor_text_sha256(
        conditioned["factors"]
    )
    conditioned_errors = validate_reference_class_predictive_prior(conditioned)
    if conditioned_errors:
        raise ValueError("; ".join(conditioned_errors))
    names = ("intercept", *FEATURES)
    audit = {
        "contract_version": CONTRACT,
        "status": "ready",
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "probability_update": "posterior_odds=base_odds*metadata_likelihood_ratio",
        "metadata_uses_target_labels": False,
        "treatment_outcomes_seen": False,
        "feature_names": list(FEATURES),
        "coefficient_prior": {
            "distribution": "independent_normal",
            "mean": 0.0,
            "standard_deviation": COEFFICIENT_PRIOR_STANDARD_DEVIATION,
        },
        "base_prior_sha256": canonical_sha256(base_prior),
        "conditioned_prior_sha256": canonical_sha256(conditioned),
        "target_context": copy.deepcopy(target_context),
        "case_count": len(cases),
        "source_family_count": loo["source_family_count"],
        "source_family_loo": loo,
        "base_probability_true": round(base_probability, 12),
        "metadata_probability_true": round(contextual_probability, 12),
        "metadata_likelihood_ratio": round(likelihood_ratio, 12),
        "posterior_coefficients": {
            name: round(float(value), 12)
            for name, value in zip(names, model["coefficients"], strict=True)
        },
    }
    return conditioned, audit
