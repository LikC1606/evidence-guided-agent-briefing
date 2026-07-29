#!/usr/bin/env python3
"""Shared-likelihood Bayesian controls for the PriorBench-v5 pilot."""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

from scipy.stats import beta as beta_distribution

from scripts.egab_v15 import (
    V15_VISIBLE_DATA_CONTRACT,
    condition_visible_task_posterior,
    validate_likelihood_calibration,
    validate_v15_posterior_audit,
    validate_visible_task_observations,
)
from scripts.reference_class_predictive_prior import (
    CREDIBLE_LEVEL,
    UNIFORM_REFERENCE_CONTROL_PROBABILITY_MODEL,
    predictive_factor_text_sha256,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


BAYESIAN_UPDATE_AUDIT_CONTRACT = "egab.priorbench_v5_bayesian_update.v1"
BAYESIAN_UPDATE_METHOD = (
    "same_visible_signal_likelihood_applied_once_to_beta_11_4_and_beta_1_1"
)
STRUCTURE_PROPERTY_TEXT = {
    "factor_type": "property",
    "question": (
        "At the available label budget, does the target contain stable conditional "
        "dependence beyond marginal feature effects?"
    ),
    "state_true": (
        "Stable conditional dependence beyond marginal effects is recoverable from "
        "the available data."
    ),
    "state_false": (
        "Marginal effects are sufficient, or additional conditional dependence is "
        "not recoverable at the available label budget."
    ),
    "observable_if_true": (
        "The target's held-out ranking contains reproducible conditional signal "
        "after accounting for marginal feature effects."
    ),
    "observable_if_false": (
        "Held-out ranking is explained by marginal effects, or estimated conditional "
        "signal does not reproduce."
    ),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_structure_property_prior(
    compiled_prior: dict[str, Any],
) -> dict[str, Any]:
    """Remove algorithm names while preserving probabilities and provenance."""
    errors = validate_reference_class_predictive_prior(compiled_prior)
    if errors:
        raise ValueError("; ".join(errors))
    result = copy.deepcopy(compiled_prior)
    if [str(row["factor_id"]) for row in result["factors"]] != ["P001"]:
        raise ValueError("structure-property projection requires exactly factor P001")
    result["factors"][0].update(STRUCTURE_PROPERTY_TEXT)
    result["factor_text_sha256"] = predictive_factor_text_sha256(result["factors"])
    projected_errors = validate_reference_class_predictive_prior(result)
    if projected_errors:
        raise ValueError("; ".join(projected_errors))
    return result


def make_uniform_reference_control(
    literature_base_prior: dict[str, Any],
) -> dict[str, Any]:
    """Keep factor semantics and sources while replacing prevalence by Beta(1,1)."""
    errors = validate_reference_class_predictive_prior(literature_base_prior)
    if errors:
        raise ValueError("; ".join(errors))
    control = copy.deepcopy(literature_base_prior)
    control["probability_model"] = UNIFORM_REFERENCE_CONTROL_PROBABILITY_MODEL
    lower = round(float(beta_distribution.ppf(0.05, 1.0, 1.0)), 12)
    upper = round(float(beta_distribution.ppf(0.95, 1.0, 1.0)), 12)
    for factor in control["factors"]:
        if not factor["informative"]:
            continue
        factor["posterior_alpha"] = 1.0
        factor["posterior_beta"] = 1.0
        factor["probability_true"] = 0.5
        factor["probability_false"] = 0.5
        factor["credible_interval"] = {
            "level": CREDIBLE_LEVEL,
            "lower": lower,
            "upper": upper,
            "method": "beta_equal_tail",
        }
        factor["leave_one_source_out"] = {
            "probability_min": 0.5,
            "probability_max": 0.5,
            "direction_stable": False,
        }
    errors = validate_reference_class_predictive_prior(control)
    if errors:
        raise ValueError("; ".join(errors))
    return control


def build_visible_observations(
    *, task_id: str, profile_path: Path, calibration_path: Path
) -> dict[str, Any]:
    profile = __import__("json").loads(profile_path.read_text(encoding="utf-8"))
    calibration = __import__("json").loads(
        calibration_path.read_text(encoding="utf-8")
    )
    calibration_errors = validate_likelihood_calibration(calibration)
    if calibration_errors:
        raise ValueError("; ".join(calibration_errors))
    factor_ids = [str(row["factor_id"]) for row in calibration["entries"]]
    observations = {
        "contract_version": V15_VISIBLE_DATA_CONTRACT,
        "task_id": task_id,
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "calibration_artifact_path": calibration_path.name,
        "calibration_artifact_sha256": _sha256(calibration_path),
        "observations": [
            {
                "factor_id": factor_id,
                "observation_id": f"OBS-{factor_id}",
                "value": "Fixed out-of-fold signal computed from visible training rows.",
                "profile_field": f"factor_signals.{factor_id}.signal_present",
                "observed_value": bool(
                    profile["factor_signals"][factor_id]["signal_present"]
                ),
                "calibration_entry_id": f"CAL-{factor_id}",
                "evidence_path": profile_path.name,
                "evidence_sha256": _sha256(profile_path),
                "rationale": (
                    "Computed before the first attempt from the agent-visible training "
                    "rows, without public or owner-only endpoint labels."
                ),
            }
            for factor_id in factor_ids
        ],
    }
    errors = validate_visible_task_observations(
        observations, task_root=profile_path.parent
    )
    if errors:
        raise ValueError("; ".join(errors))
    return observations


def condition_shared_likelihood(
    *,
    literature_base_prior: dict[str, Any],
    observations: dict[str, Any],
    task_root: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    uniform_base_prior = make_uniform_reference_control(literature_base_prior)
    literature, literature_audit = condition_visible_task_posterior(
        literature_base_prior, observations, task_root=task_root
    )
    uniform, uniform_audit = condition_visible_task_posterior(
        uniform_base_prior, observations, task_root=task_root
    )
    literature_rows = {
        str(row["factor_id"]): row for row in literature_audit["factors"]
    }
    uniform_rows = {str(row["factor_id"]): row for row in uniform_audit["factors"]}
    factors: list[dict[str, object]] = []
    for factor_id in sorted(literature_rows):
        left = literature_rows[factor_id]
        right = uniform_rows[factor_id]
        shared_fields = (
            "signal_present",
            "calibration_entry_id",
            "likelihood_if_true",
            "likelihood_if_false",
            "likelihood_ratio",
            "evidence_path",
            "evidence_sha256",
        )
        if any(left[field] != right[field] for field in shared_fields):
            raise ValueError(f"Bayesian controls do not share a likelihood: {factor_id}")
        factors.append(
            {
                "factor_id": factor_id,
                "signal_present": left["signal_present"],
                "likelihood_if_true": left["likelihood_if_true"],
                "likelihood_if_false": left["likelihood_if_false"],
                "likelihood_ratio": left["likelihood_ratio"],
                "literature_base_probability_true": left["base_probability_true"],
                "uniform_base_probability_true": right["base_probability_true"],
                "literature_posterior_probability_true": left[
                    "posterior_probability_true"
                ],
                "uniform_posterior_probability_true": right[
                    "posterior_probability_true"
                ],
            }
        )
    audit = {
        "contract_version": BAYESIAN_UPDATE_AUDIT_CONTRACT,
        "task_id": literature["task_id"],
        "method": BAYESIAN_UPDATE_METHOD,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "online_update": False,
        "same_likelihood_across_probability_arms": True,
        "candidate_set_supplied": False,
        "utility_bridge_supplied": False,
        "literature_base_prior_sha256": canonical_sha256(literature_base_prior),
        "uniform_base_prior_sha256": canonical_sha256(uniform_base_prior),
        "visible_observations_sha256": canonical_sha256(observations),
        "literature_posterior_sha256": canonical_sha256(literature),
        "uniform_posterior_sha256": canonical_sha256(uniform),
        "factor_count": len(factors),
        "factors": factors,
    }
    errors = validate_bayesian_update_audit(
        audit,
        literature_posterior=literature,
        uniform_posterior=uniform,
    )
    if errors:
        raise ValueError("; ".join(errors))
    return literature, uniform, audit


def validate_bayesian_update_audit(
    payload: object,
    *,
    literature_posterior: dict[str, Any] | None = None,
    uniform_posterior: dict[str, Any] | None = None,
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != (
        BAYESIAN_UPDATE_AUDIT_CONTRACT
    ):
        return ["invalid PriorBench-v5 Bayesian update audit"]
    required = {
        "contract_version",
        "task_id",
        "method",
        "prior_timing",
        "proposal_space",
        "online_update",
        "same_likelihood_across_probability_arms",
        "candidate_set_supplied",
        "utility_bridge_supplied",
        "literature_base_prior_sha256",
        "uniform_base_prior_sha256",
        "visible_observations_sha256",
        "literature_posterior_sha256",
        "uniform_posterior_sha256",
        "factor_count",
        "factors",
    }
    errors: list[str] = []
    if set(payload) != required:
        errors.append("PriorBench-v5 Bayesian update fields do not match")
    if (
        payload.get("method") != BAYESIAN_UPDATE_METHOD
        or payload.get("prior_timing") != "task_start_frozen"
        or payload.get("proposal_space") != "open"
        or payload.get("online_update") is not False
        or payload.get("same_likelihood_across_probability_arms") is not True
        or payload.get("candidate_set_supplied") is not False
        or payload.get("utility_bridge_supplied") is not False
    ):
        errors.append("PriorBench-v5 Bayesian update invariants failed")
    factors = payload.get("factors")
    if not isinstance(factors, list) or payload.get("factor_count") != len(factors):
        errors.append("PriorBench-v5 Bayesian update factor count is invalid")
        factors = []
    for row in factors:
        if not isinstance(row, dict) or set(row) != {
            "factor_id",
            "signal_present",
            "likelihood_if_true",
            "likelihood_if_false",
            "likelihood_ratio",
            "literature_base_probability_true",
            "uniform_base_probability_true",
            "literature_posterior_probability_true",
            "uniform_posterior_probability_true",
        }:
            errors.append("PriorBench-v5 Bayesian update factor is invalid")
            continue
        if row.get("uniform_base_probability_true") != 0.5:
            errors.append("PriorBench-v5 uniform base prior is not Beta(1,1)")
    for posterior, field in (
        (literature_posterior, "literature_posterior_sha256"),
        (uniform_posterior, "uniform_posterior_sha256"),
    ):
        if posterior is not None:
            posterior_errors = validate_reference_class_predictive_prior(posterior)
            if posterior_errors:
                errors.extend(posterior_errors)
            if payload.get(field) != canonical_sha256(posterior):
                errors.append(f"PriorBench-v5 {field} mismatch")
    return errors
