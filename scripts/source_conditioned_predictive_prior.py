#!/usr/bin/env python3
"""Condition a frozen reference-class prior on direct task-source evidence."""

from __future__ import annotations

import copy
import math
from typing import Any

from scripts.reference_class_predictive_prior import (
    SOURCE_CONDITIONED_PROBABILITY_MODEL,
    predictive_factor_text_sha256,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


SOURCE_CONDITIONING_CONTRACT = "egab.source_conditioning.v1"
UPDATE_RULE = "posterior_odds=base_odds*likelihood_ratio_lower_bound"
INTERVAL_METHOD = "bounded_source_lr_transformed_beta_equal_tail"
SENSITIVITY_LIKELIHOOD_RATIOS = (1.0, 3.0, 9.0, 19.0)

AUDIT_FIELDS = {
    "contract_version",
    "task_id",
    "status",
    "prior_timing",
    "proposal_space",
    "update_rule",
    "base_predictive_prior_sha256",
    "conditioned_predictive_prior_sha256",
    "evidence_snapshot_sha256",
    "factor_count",
    "source_observation_count",
    "source_observations",
    "sensitivity_likelihood_ratios",
    "treatment_outcomes_seen",
    "agent_visibility",
}
OBSERVATION_FIELDS = {
    "factor_id",
    "source_id",
    "evidence_id",
    "observation",
    "source_scope",
    "sensitivity_lower_bound",
    "false_positive_upper_bound",
    "likelihood_ratio_lower_bound",
    "base_probability_true",
    "conditioned_probability_true",
    "sensitivity_probabilities",
}


def _probability(value: object, *, strict: bool = False) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    number = float(value)
    if not math.isfinite(number):
        return False
    return 0.0 < number < 1.0 if strict else 0.0 <= number <= 1.0


def _sha256(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


def posterior_probability(base_probability: float, likelihood_ratio: float) -> float:
    """Apply Bayes' rule using a likelihood ratio on prior odds."""
    if not _probability(base_probability, strict=True):
        raise ValueError("base probability must be strictly between zero and one")
    if (
        isinstance(likelihood_ratio, bool)
        or not isinstance(likelihood_ratio, (int, float))
        or not math.isfinite(float(likelihood_ratio))
        or float(likelihood_ratio) <= 0.0
    ):
        raise ValueError("likelihood ratio must be finite and positive")
    numerator = float(base_probability) * float(likelihood_ratio)
    return numerator / (numerator + 1.0 - float(base_probability))


def validate_source_conditioning_audit(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != SOURCE_CONDITIONING_CONTRACT
    ):
        return ["invalid source-conditioning contract"]
    errors: list[str] = []
    if set(payload) != AUDIT_FIELDS:
        errors.append("source-conditioning fields do not match the contract")
    if not isinstance(payload.get("task_id"), str) or not payload.get("task_id", "").strip():
        errors.append("source-conditioning task ID must be non-empty")
    if payload.get("status") != "ready":
        errors.append("source-conditioning status must be ready")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("source-conditioning timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("source-conditioning proposal space must remain open")
    if payload.get("update_rule") != UPDATE_RULE:
        errors.append("source-conditioning update rule mismatch")
    for field in (
        "base_predictive_prior_sha256",
        "conditioned_predictive_prior_sha256",
        "evidence_snapshot_sha256",
    ):
        if not _sha256(payload.get(field)):
            errors.append(f"source-conditioning {field} must be sha256")
    observations = payload.get("source_observations")
    if not isinstance(observations, list) or not observations:
        errors.append("source-conditioning observations must be non-empty")
        observations = []
    if payload.get("source_observation_count") != len(observations):
        errors.append("source-conditioning observation count mismatch")
    if payload.get("factor_count") != len(observations):
        errors.append("source-conditioning requires one observation per factor")
    factor_ids: list[str] = []
    evidence_keys: list[tuple[str, str]] = []
    for row in observations:
        if not isinstance(row, dict) or set(row) != OBSERVATION_FIELDS:
            errors.append("source-conditioning observation fields mismatch")
            continue
        for field in ("factor_id", "source_id", "evidence_id", "source_scope"):
            if not isinstance(row.get(field), str) or not row.get(field, "").strip():
                errors.append(f"source-conditioning observation {field} is invalid")
        factor_ids.append(str(row.get("factor_id") or ""))
        evidence_keys.append(
            (str(row.get("source_id") or ""), str(row.get("evidence_id") or ""))
        )
        if row.get("observation") != "supports_true":
            errors.append("source-conditioning requires supports_true evidence")
        sensitivity = row.get("sensitivity_lower_bound")
        false_positive = row.get("false_positive_upper_bound")
        if not _probability(sensitivity, strict=True) or not _probability(
            false_positive, strict=True
        ):
            errors.append("source-conditioning source-error bounds are invalid")
            continue
        expected_lr = float(sensitivity) / float(false_positive)
        if not math.isclose(
            float(row.get("likelihood_ratio_lower_bound", math.nan)),
            expected_lr,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            errors.append("source-conditioning likelihood-ratio bound mismatch")
        if not _probability(row.get("base_probability_true"), strict=True) or not _probability(
            row.get("conditioned_probability_true"), strict=True
        ):
            errors.append("source-conditioning probabilities are invalid")
        sensitivity_rows = row.get("sensitivity_probabilities")
        if not isinstance(sensitivity_rows, list) or len(sensitivity_rows) != len(
            SENSITIVITY_LIKELIHOOD_RATIOS
        ):
            errors.append("source-conditioning sensitivity table mismatch")
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("source-conditioning factor IDs must be unique")
    if len(evidence_keys) != len(set(evidence_keys)):
        errors.append("source-conditioning evidence observations must be unique")
    if payload.get("sensitivity_likelihood_ratios") != list(
        SENSITIVITY_LIKELIHOOD_RATIOS
    ):
        errors.append("source-conditioning sensitivity grid mismatch")
    if payload.get("treatment_outcomes_seen") is not False:
        errors.append("source-conditioning must precede treatment outcomes")
    if payload.get("agent_visibility") != "controller_only_probability_and_source_observation":
        errors.append("source-conditioning agent visibility mismatch")
    return errors


def condition_predictive_prior(
    base_prior: dict[str, Any], *, observations: list[dict[str, Any]]
) -> tuple[dict[str, object], dict[str, object]]:
    """Apply one conservative direct-source likelihood bound to each factor."""
    base_errors = validate_reference_class_predictive_prior(base_prior)
    if base_errors:
        raise ValueError("; ".join(base_errors))
    if base_prior.get("probability_model") == SOURCE_CONDITIONED_PROBABILITY_MODEL:
        raise ValueError("source-conditioned prior cannot be conditioned twice")
    factors = base_prior.get("factors")
    if not isinstance(factors, list) or len(observations) != len(factors):
        raise ValueError("exactly one direct source observation is required per factor")
    by_factor = {str(row.get("factor_id") or ""): row for row in observations}
    if len(by_factor) != len(observations):
        raise ValueError("source observations require unique factor IDs")

    conditioned = copy.deepcopy(base_prior)
    conditioned["probability_model"] = SOURCE_CONDITIONED_PROBABILITY_MODEL
    audit_rows: list[dict[str, object]] = []
    for factor in conditioned["factors"]:
        factor_id = str(factor["factor_id"])
        if factor_id not in by_factor:
            raise ValueError(f"missing source observation for factor: {factor_id}")
        source = by_factor[factor_id]
        if source.get("observation") != "supports_true":
            raise ValueError("only supports_true source observations are supported")
        sensitivity = float(source["sensitivity_lower_bound"])
        false_positive = float(source["false_positive_upper_bound"])
        if not _probability(sensitivity, strict=True) or not _probability(
            false_positive, strict=True
        ):
            raise ValueError("source-error bounds must be strict probabilities")
        likelihood_ratio = sensitivity / false_positive
        base_probability = float(factor["probability_true"])
        conditioned_probability = posterior_probability(base_probability, likelihood_ratio)
        interval = factor["credible_interval"]
        factor["credible_interval"] = {
            "level": interval["level"],
            "lower": round(
                posterior_probability(float(interval["lower"]), likelihood_ratio), 12
            ),
            "upper": round(
                posterior_probability(float(interval["upper"]), likelihood_ratio), 12
            ),
            "method": INTERVAL_METHOD,
        }
        loo = factor["leave_one_source_out"]
        loo_min = posterior_probability(float(loo["probability_min"]), likelihood_ratio)
        loo_max = posterior_probability(float(loo["probability_max"]), likelihood_ratio)
        factor["leave_one_source_out"] = {
            "probability_min": round(loo_min, 12),
            "probability_max": round(loo_max, 12),
            "direction_stable": loo_min > 0.5,
        }
        factor["probability_true"] = round(conditioned_probability, 12)
        factor["probability_false"] = round(1.0 - conditioned_probability, 12)
        sensitivity_rows = [
            {
                "likelihood_ratio": value,
                "probability_true": round(
                    posterior_probability(base_probability, value), 12
                ),
            }
            for value in SENSITIVITY_LIKELIHOOD_RATIOS
        ]
        audit_rows.append(
            {
                "factor_id": factor_id,
                "source_id": str(source["source_id"]),
                "evidence_id": str(source["evidence_id"]),
                "observation": "supports_true",
                "source_scope": str(source["source_scope"]),
                "sensitivity_lower_bound": sensitivity,
                "false_positive_upper_bound": false_positive,
                "likelihood_ratio_lower_bound": likelihood_ratio,
                "base_probability_true": base_probability,
                "conditioned_probability_true": round(conditioned_probability, 12),
                "sensitivity_probabilities": sensitivity_rows,
            }
        )
    conditioned["factor_text_sha256"] = predictive_factor_text_sha256(
        conditioned["factors"]
    )
    conditioned_errors = validate_reference_class_predictive_prior(conditioned)
    if conditioned_errors:
        raise ValueError("; ".join(conditioned_errors))
    audit: dict[str, object] = {
        "contract_version": SOURCE_CONDITIONING_CONTRACT,
        "task_id": conditioned["task_id"],
        "status": "ready",
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "update_rule": UPDATE_RULE,
        "base_predictive_prior_sha256": canonical_sha256(base_prior),
        "conditioned_predictive_prior_sha256": canonical_sha256(conditioned),
        "evidence_snapshot_sha256": conditioned["evidence_snapshot_sha256"],
        "factor_count": len(conditioned["factors"]),
        "source_observation_count": len(audit_rows),
        "source_observations": audit_rows,
        "sensitivity_likelihood_ratios": list(SENSITIVITY_LIKELIHOOD_RATIOS),
        "treatment_outcomes_seen": False,
        "agent_visibility": "controller_only_probability_and_source_observation",
    }
    audit_errors = validate_source_conditioning_audit(audit)
    if audit_errors:
        raise ValueError("; ".join(audit_errors))
    return conditioned, audit
