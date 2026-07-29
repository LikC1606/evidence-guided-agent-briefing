#!/usr/bin/env python3
"""Build deterministic task-start factor priors from latent scientific properties."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from typing import Any

from scripts.task_belief_contracts import canonical_sha256


FACTOR_PRIOR_CONTRACT = "egab.task_start_factor_prior.v1"
DECISION_FACTOR_PRIOR_CONTRACT = "egab.task_start_factor_prior.v2"
PROBABILITY_MODES = {
    "uniform",
    "literature",
    "permuted",
    "correct",  # Historical replay alias for literature.
    "inverted",  # Historical diagnostic replay only.
}
# A factor still needs two independent sources, but one source-robust factor is
# sufficient for the primary literature-versus-uniform probability contrast.
INFORMATIVE_DISTANCE = 0.05
MIN_ACTIONABLE_DISTANCE_FROM_UNIFORM = 0.10
MIN_ACTIONABLE_PROBABILITY_SPREAD = 0.15
MIN_EXPECTED_STATE_DISAGREEMENTS = 0.25
TOP_LEVEL_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_snapshot_sha256",
    "prior_timing",
    "proposal_space",
    "latent_variable_semantics",
    "probability_mode",
    "informative_distance",
    "factor_count",
    "informative_factor_count",
    "prior_readiness",
    "factor_text_sha256",
    "factors",
}
DECISION_TOP_LEVEL_FIELDS = {
    *TOP_LEVEL_FIELDS,
    "decision_bridge_sha256",
}
FACTOR_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "scope_conditions",
    "observable_implications",
    "evidence_for",
    "evidence_against",
    "source_locators",
    "independent_source_count",
    "probability_true",
    "probability_false",
    "informative",
}
DECISION_FACTOR_FIELDS = {
    *FACTOR_FIELDS,
    "utility_if_true",
    "utility_if_false",
    "discriminating_observation",
}
FACTOR_TEXT_FIELDS = (
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "scope_conditions",
    "observable_implications",
    "evidence_for",
    "evidence_against",
    "source_locators",
    "independent_source_count",
)
DECISION_FACTOR_TEXT_FIELDS = (
    *FACTOR_TEXT_FIELDS,
    "utility_if_true",
    "utility_if_false",
    "discriminating_observation",
)


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _probability(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def prior_actionability_diagnostics(prior: dict[str, Any]) -> dict[str, object]:
    errors = validate_task_start_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    factors = prior["factors"]
    assert isinstance(factors, list)
    probabilities = [float(row["probability_true"]) for row in factors]
    minimum = min(probabilities)
    maximum = max(probabilities)
    spread = maximum - minimum
    crosses_neutral = minimum < 0.5 < maximum
    distances_from_uniform = [abs(probability - 0.5) for probability in probabilities]
    expected_state_disagreements = sum(distances_from_uniform)
    any_state_disagreement_probability = 1.0 - math.prod(
        1.0 - distance for distance in distances_from_uniform
    )
    reasons: list[str] = []
    maximum_distance_from_uniform = max(distances_from_uniform)
    if int(prior["informative_factor_count"]) < 1:
        reasons.append("no_informative_factors")
    if maximum_distance_from_uniform < MIN_ACTIONABLE_DISTANCE_FROM_UNIFORM:
        reasons.append("maximum_factor_distance_below_actionability_threshold")
    entropy = sum(
        -p * math.log2(p) - (1.0 - p) * math.log2(1.0 - p)
        if 0.0 < p < 1.0
        else 0.0
        for p in probabilities
    ) / len(probabilities)
    return {
        "status": "ready" if not reasons else "abstain",
        "reasons": reasons,
        "probability_min": minimum,
        "probability_max": maximum,
        "probability_spread": spread,
        "minimum_actionable_spread": MIN_ACTIONABLE_PROBABILITY_SPREAD,
        "mean_absolute_distance_from_uniform": expected_state_disagreements
        / len(distances_from_uniform),
        "maximum_absolute_distance_from_uniform": maximum_distance_from_uniform,
        "minimum_actionable_distance_from_uniform": MIN_ACTIONABLE_DISTANCE_FROM_UNIFORM,
        "expected_state_disagreement_count": expected_state_disagreements,
        "minimum_expected_state_disagreement_count": MIN_EXPECTED_STATE_DISAGREEMENTS,
        "probability_any_state_disagreement": any_state_disagreement_probability,
        "crosses_neutral": crosses_neutral,
        "mean_binary_entropy_bits": entropy,
        "informative_factor_count": int(prior["informative_factor_count"]),
        "factor_count": len(probabilities),
        "counterevidence_factor_count": sum(
            bool(row.get("evidence_against")) for row in factors
        ),
    }


def assignment_specificity_diagnostics(
    prior: dict[str, Any],
) -> dict[str, object]:
    """Check whether rotating probabilities creates a meaningful assignment control."""
    errors = validate_task_start_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    probabilities = [float(row["probability_true"]) for row in prior["factors"]]
    spread = max(probabilities) - min(probabilities)
    reasons: list[str] = []
    if len(probabilities) < 2:
        reasons.append("fewer_than_two_factors")
    if spread < MIN_ACTIONABLE_PROBABILITY_SPREAD:
        reasons.append("probability_spread_below_assignment_threshold")
    return {
        "status": "ready" if not reasons else "abstain",
        "reasons": reasons,
        "factor_count": len(probabilities),
        "probability_spread": spread,
        "minimum_actionable_spread": MIN_ACTIONABLE_PROBABILITY_SPREAD,
    }


def factor_text_sha256(prior: dict[str, Any]) -> str:
    factors = prior.get("factors")
    if not isinstance(factors, list):
        raise ValueError("task-start prior factors must be a list")
    text_fields = (
        DECISION_FACTOR_TEXT_FIELDS
        if prior.get("contract_version") == DECISION_FACTOR_PRIOR_CONTRACT
        else FACTOR_TEXT_FIELDS
    )
    text_projection = [
        {field: copy.deepcopy(row.get(field)) for field in text_fields}
        for row in factors
        if isinstance(row, dict)
    ]
    if len(text_projection) != len(factors):
        raise ValueError("task-start prior factors must be objects")
    return _canonical_sha256(text_projection)


def _project_probability(source: float, mode: str) -> float:
    if mode == "uniform":
        return 0.5
    if mode == "inverted":
        return round(1.0 - source, 12)
    return round(source, 12)


def build_task_start_prior(
    latent_prior: dict[str, Any], *, probability_mode: str,
    decision_bridge: dict[str, Any] | None = None,
) -> dict[str, object]:
    if probability_mode not in PROBABILITY_MODES:
        raise ValueError(f"unsupported probability mode: {probability_mode}")
    task_id = latent_prior.get("task_id")
    snapshot = latent_prior.get("evidence_snapshot_sha256")
    properties = latent_prior.get("properties")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("latent prior task ID must be non-empty")
    if not isinstance(snapshot, str) or len(snapshot) != 64:
        raise ValueError("latent prior evidence snapshot hash must be sha256")
    if not isinstance(properties, list) or not properties:
        raise ValueError("latent prior properties must be non-empty")
    bridge_by_id: dict[str, dict[str, Any]] = {}
    bridge_sha256: str | None = None
    if decision_bridge is not None:
        from scripts.fixed_prior_decision import (
            decision_bridge_by_factor,
            validate_factor_decision_bridge,
        )

        bridge_errors = validate_factor_decision_bridge(
            decision_bridge, latent_prior=latent_prior
        )
        if bridge_errors:
            raise ValueError("; ".join(bridge_errors))
        bridge_by_id = decision_bridge_by_factor(decision_bridge)
        bridge_sha256 = canonical_sha256(decision_bridge)

    source_values: list[float] = []
    for row in properties:
        if not isinstance(row, dict):
            raise ValueError("latent prior properties must be objects")
        source_probability = row.get("prior_probability")
        if not _probability(source_probability):
            raise ValueError("latent property probability must be finite in [0, 1]")
        source_values.append(min(0.8, max(0.2, float(source_probability))))
    literature_values = [
        _project_probability(source_value, "literature")
        for source_value in source_values
    ]
    projected_values = (
        [*literature_values[1:], literature_values[0]]
        if probability_mode == "permuted"
        else [
            _project_probability(source_value, probability_mode)
            for source_value in source_values
        ]
    )

    factors: list[dict[str, object]] = []
    informative_count = 0
    for row, projected in zip(properties, projected_values, strict=True):
        independent_sources = row.get("independent_source_count", 0)
        informative = (
            isinstance(independent_sources, int)
            and not isinstance(independent_sources, bool)
            and independent_sources >= 2
            and bool(row.get("sampling_eligible", True))
            and abs(projected - 0.5) >= INFORMATIVE_DISTANCE
        )
        informative_count += int(informative)
        proposition = str(row.get("proposition") or "").strip()
        if not proposition:
            raise ValueError("latent property proposition must be non-empty")
        factor: dict[str, object] = {
                "factor_id": str(row.get("property_id") or ""),
                "factor_type": str(row.get("property_type") or "property"),
                "question": f"Is this proposition active in the task: {proposition}",
                "state_true": proposition,
                "state_false": f"The task does not satisfy this proposition: {proposition}",
                "scope_conditions": copy.deepcopy(row.get("scope_conditions", [])),
                "observable_implications": copy.deepcopy(
                    row.get("observable_implications", [])
                ),
                "evidence_for": copy.deepcopy(row.get("evidence_ids", [])),
                "evidence_against": copy.deepcopy(
                    row.get("counterevidence_ids", [])
                ),
                "source_locators": copy.deepcopy(row.get("source_locators", [])),
                "independent_source_count": independent_sources,
                "probability_true": projected,
                "probability_false": round(1.0 - projected, 12),
                "informative": informative,
            }
        if decision_bridge is not None:
            bridge = bridge_by_id.get(str(factor["factor_id"]))
            if bridge is None:
                raise ValueError("decision bridge does not cover every factor")
            factor.update(
                {
                    "utility_if_true": bridge["utility_if_true"],
                    "utility_if_false": bridge["utility_if_false"],
                    "discriminating_observation": bridge[
                        "discriminating_observation"
                    ],
                }
            )
        factors.append(factor)

    result: dict[str, object] = {
        "contract_version": (
            DECISION_FACTOR_PRIOR_CONTRACT
            if decision_bridge is not None
            else FACTOR_PRIOR_CONTRACT
        ),
        "task_id": task_id,
        "evidence_snapshot_sha256": snapshot,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "latent_variable_semantics": "binary_factor_active_in_task",
        "probability_mode": probability_mode,
        "informative_distance": INFORMATIVE_DISTANCE,
        "factor_count": len(factors),
        "informative_factor_count": informative_count,
        "prior_readiness": "ready" if informative_count >= 1 else "abstain",
        "factor_text_sha256": "",
        "factors": factors,
    }
    if bridge_sha256 is not None:
        result["decision_bridge_sha256"] = bridge_sha256
    result["factor_text_sha256"] = factor_text_sha256(result)
    errors = validate_task_start_prior(result)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_task_start_prior(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        FACTOR_PRIOR_CONTRACT,
        DECISION_FACTOR_PRIOR_CONTRACT,
    }:
        return ["invalid task-start factor prior contract"]
    errors: list[str] = []
    decision_prior = payload.get("contract_version") == DECISION_FACTOR_PRIOR_CONTRACT
    expected_top_fields = (
        DECISION_TOP_LEVEL_FIELDS if decision_prior else TOP_LEVEL_FIELDS
    )
    if set(payload) != expected_top_fields:
        errors.append("task-start factor prior fields do not match the contract")
    if decision_prior:
        bridge_hash = payload.get("decision_bridge_sha256")
        if not isinstance(bridge_hash, str) or len(bridge_hash) != 64:
            errors.append("task-start factor decision bridge hash must be sha256")
    if not isinstance(payload.get("task_id"), str) or not payload.get("task_id", "").strip():
        errors.append("task-start factor prior task ID must be non-empty")
    snapshot = payload.get("evidence_snapshot_sha256")
    if not isinstance(snapshot, str) or len(snapshot) != 64:
        errors.append("task-start factor prior evidence hash must be sha256")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("task-start factor prior timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("task-start factor prior proposal space must be open")
    if payload.get("latent_variable_semantics") != "binary_factor_active_in_task":
        errors.append("task-start factor prior latent semantics are invalid")
    if payload.get("probability_mode") not in PROBABILITY_MODES:
        errors.append("task-start factor prior probability mode is invalid")
    if payload.get("informative_distance") != INFORMATIVE_DISTANCE:
        errors.append("task-start factor prior informative threshold is invalid")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("task-start factor prior factors must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("task-start factor count mismatch")
    informative_count = 0
    factor_ids: list[str] = []
    for row in factors:
        expected_factor_fields = (
            DECISION_FACTOR_FIELDS if decision_prior else FACTOR_FIELDS
        )
        if not isinstance(row, dict) or set(row) != expected_factor_fields:
            errors.append("task-start factor fields do not match the contract")
            continue
        factor_id = row.get("factor_id")
        if not isinstance(factor_id, str) or not factor_id.strip():
            errors.append("task-start factor ID must be non-empty")
        else:
            factor_ids.append(factor_id)
        for field in ("question", "state_true", "state_false"):
            if not isinstance(row.get(field), str) or not row.get(field, "").strip():
                errors.append(f"task-start factor {field} must be non-empty")
        if decision_prior:
            for field in (
                "utility_if_true",
                "utility_if_false",
                "discriminating_observation",
            ):
                if not isinstance(row.get(field), str) or not str(
                    row.get(field) or ""
                ).strip():
                    errors.append(f"task-start factor {field} must be non-empty")
            if str(row.get("utility_if_true") or "").casefold() == str(
                row.get("utility_if_false") or ""
            ).casefold():
                errors.append("task-start factor true and false utility must differ")
        true_probability = row.get("probability_true")
        false_probability = row.get("probability_false")
        if not _probability(true_probability) or not _probability(false_probability):
            errors.append("task-start factor probabilities must be finite in [0, 1]")
        elif not math.isclose(
            float(true_probability) + float(false_probability), 1.0, abs_tol=1e-12
        ):
            errors.append("task-start factor probabilities must sum to one")
        if not isinstance(row.get("informative"), bool):
            errors.append("task-start factor informative flag must be boolean")
        else:
            informative_count += int(row["informative"])
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("task-start factor IDs must be unique")
    if payload.get("informative_factor_count") != informative_count:
        errors.append("task-start informative factor count mismatch")
    expected_readiness = "ready" if informative_count >= 1 else "abstain"
    if payload.get("prior_readiness") != expected_readiness:
        errors.append("task-start prior readiness mismatch")
    try:
        expected_text_hash = factor_text_sha256(payload)
    except ValueError as exc:
        errors.append(str(exc))
    else:
        if payload.get("factor_text_sha256") != expected_text_hash:
            errors.append("task-start factor text hash mismatch")
    return errors
