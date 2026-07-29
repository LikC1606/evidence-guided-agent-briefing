#!/usr/bin/env python3
"""Decision-separating bridge for source-grounded latent task factors."""

from __future__ import annotations

import re
from typing import Any

from scripts.latent_scientific_prior import (
    contains_route_directive,
    latent_prior_fixture_mode,
    validate_latent_scientific_prior,
)
from scripts.task_belief_contracts import canonical_sha256


DECISION_BRIDGE_CONTRACT = "egab.factor_decision_bridge.v1"
BRIDGE_FIELDS = {
    "factor_id",
    "utility_if_true",
    "utility_if_false",
    "discriminating_observation",
}
ROOT_FIELDS = {
    "contract_version",
    "task_id",
    "latent_prior_sha256",
    "proposal_space",
    "candidate_set_defined",
    "factor_count",
    "factors",
}

# The bridge states scientific requirements. Named methods would quietly turn it
# into a route menu and recreate the candidate-control problem.
NAMED_METHOD = re.compile(
    r"\b(?:extra\s*trees?|random\s*forests?|xgboost|lightgbm|catboost|"
    r"support\s*vector|svm|ridge(?:cv)?|lasso|elastic\s*net|"
    r"histogram\s*gradient|gradient\s*boost|transformers?|"
    r"neural\s*networks?|convolutional\s*networks?|gaussian\s*process)\b",
    re.IGNORECASE,
)


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value.strip()


def _validate_bridge_text(value: object, field: str) -> str:
    text = _text(value, field)
    if contains_route_directive(text):
        raise ValueError(f"{field} contains route-directive language")
    if NAMED_METHOD.search(text):
        raise ValueError(f"{field} names a candidate method")
    return text


def build_factor_decision_bridge(
    latent_prior: dict[str, Any], property_rows: list[dict[str, Any]]
) -> dict[str, object]:
    """Freeze action-relevant semantics without defining downstream candidates."""
    errors = validate_latent_scientific_prior(
        latent_prior, fixture_mode=latent_prior_fixture_mode(latent_prior)
    )
    if errors:
        raise ValueError("; ".join(errors))
    by_id = {
        str(row.get("property_id") or ""): row
        for row in property_rows
        if isinstance(row, dict)
    }
    expected_ids = [str(row["property_id"]) for row in latent_prior["properties"]]
    if set(by_id) != set(expected_ids):
        raise ValueError("decision bridge factor IDs must match the latent prior")

    factors: list[dict[str, str]] = []
    for factor_id in sorted(expected_ids):
        row = by_id[factor_id]
        true_utility = _validate_bridge_text(
            row.get("utility_if_true"), f"factor {factor_id} utility_if_true"
        )
        false_utility = _validate_bridge_text(
            row.get("utility_if_false"), f"factor {factor_id} utility_if_false"
        )
        observation = _validate_bridge_text(
            row.get("discriminating_observation"),
            f"factor {factor_id} discriminating_observation",
        )
        if true_utility.casefold() == false_utility.casefold():
            raise ValueError(
                f"factor {factor_id} true and false states do not separate utility"
            )
        factors.append(
            {
                "factor_id": factor_id,
                "utility_if_true": true_utility,
                "utility_if_false": false_utility,
                "discriminating_observation": observation,
            }
        )

    result: dict[str, object] = {
        "contract_version": DECISION_BRIDGE_CONTRACT,
        "task_id": latent_prior["task_id"],
        "latent_prior_sha256": canonical_sha256(latent_prior),
        "proposal_space": "open",
        "candidate_set_defined": False,
        "factor_count": len(factors),
        "factors": factors,
    }
    bridge_errors = validate_factor_decision_bridge(result, latent_prior=latent_prior)
    if bridge_errors:
        raise ValueError("; ".join(bridge_errors))
    return result


def validate_factor_decision_bridge(
    payload: object, *, latent_prior: dict[str, Any] | None = None
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != DECISION_BRIDGE_CONTRACT
    ):
        return ["invalid factor decision bridge contract"]
    errors: list[str] = []
    if set(payload) != ROOT_FIELDS:
        errors.append("factor decision bridge root fields do not match the contract")
    if not isinstance(payload.get("task_id"), str) or not str(
        payload.get("task_id") or ""
    ).strip():
        errors.append("factor decision bridge task ID must be non-empty")
    if not isinstance(payload.get("latent_prior_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", str(payload.get("latent_prior_sha256") or "")
    ):
        errors.append("factor decision bridge prior hash must be sha256")
    if payload.get("proposal_space") != "open":
        errors.append("factor decision bridge proposal space must remain open")
    if payload.get("candidate_set_defined") is not False:
        errors.append("factor decision bridge must not define a candidate set")
    rows = payload.get("factors")
    if not isinstance(rows, list) or not rows:
        return [*errors, "factor decision bridge factors must be non-empty"]
    if payload.get("factor_count") != len(rows):
        errors.append("factor decision bridge count mismatch")
    ids: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != BRIDGE_FIELDS:
            errors.append("factor decision bridge fields do not match the contract")
            continue
        factor_id = row.get("factor_id")
        if not isinstance(factor_id, str) or not factor_id.strip():
            errors.append("factor decision bridge factor ID must be non-empty")
            continue
        ids.append(factor_id)
        values: dict[str, str] = {}
        for field in (
            "utility_if_true",
            "utility_if_false",
            "discriminating_observation",
        ):
            try:
                values[field] = _validate_bridge_text(
                    row.get(field), f"factor {factor_id} {field}"
                )
            except ValueError as exc:
                errors.append(str(exc))
        if (
            values.get("utility_if_true", "").casefold()
            == values.get("utility_if_false", "").casefold()
        ):
            errors.append(f"factor {factor_id} true and false utility must differ")
    if len(ids) != len(set(ids)):
        errors.append("factor decision bridge IDs must be unique")
    if latent_prior is not None:
        expected = {
            str(row.get("property_id"))
            for row in latent_prior.get("properties", [])
            if isinstance(row, dict)
        }
        if payload.get("task_id") != latent_prior.get("task_id"):
            errors.append("factor decision bridge task does not match latent prior")
        if payload.get("latent_prior_sha256") != canonical_sha256(latent_prior):
            errors.append("factor decision bridge prior hash mismatch")
        if set(ids) != expected:
            errors.append("factor decision bridge IDs do not match latent prior")
    return errors


def decision_bridge_by_factor(
    bridge: dict[str, Any],
) -> dict[str, dict[str, str]]:
    errors = validate_factor_decision_bridge(bridge)
    if errors:
        raise ValueError("; ".join(errors))
    return {str(row["factor_id"]): row for row in bridge["factors"]}
