#!/usr/bin/env python3
"""Sample a frozen startup belief without defining a hypothesis candidate set."""

from __future__ import annotations

import copy
import math
import hashlib
import json
import random
import re
from typing import Any

from scripts.egab_lite import (
    LITE_PRIOR_CARD_CONTRACT,
    validate_lite_predictive_prior_card,
)
from scripts.latent_scientific_prior import (
    contains_realized_intervention_convention,
    contains_route_directive,
    latent_prior_fixture_mode,
    latent_prior_sha256,
    validate_latent_scientific_prior,
)
from scripts.reference_class_predictive_prior import (
    OPERATIONAL_BOUNDARY_FIELDS,
    PREDICTIVE_PRIOR_CARD_CONTRACT,
    validate_predictive_prior_card,
)


STARTUP_BELIEF_CONTRACT = "egab.startup_belief.v1"
EGAB_LITE_STARTUP_BELIEF_CONTRACT = "egab.startup_belief.lite.v1"
PREDICTIVE_STATE_CARD_CONTRACT = "egab.predictive_state_card.v1"
PREDICTIVE_STATE_AUDIT_CONTRACT = "egab.predictive_state_audit.v1"
PROBABILITY_MODES = {"none", "unweighted", "correct", "permuted"}
STARTUP_ARMS = {"NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED"}
PROPERTY_FIELDS = {
    "property_id",
    "proposition",
    "prior_probability",
    "draw",
    "sampling_eligible",
    "active",
    "evidence_ids",
    "source_locators",
}
PREDICTIVE_STATE_CARD_FIELDS = {
    "contract_version",
    "task_id",
    "prior_timing",
    "proposal_space",
    "conditioning_mode",
    "advisory_status",
    "factor_count",
    "factors",
}
PREDICTIVE_STATE_FACTOR_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "sampled_state",
    "state_description",
    "observable_prediction",
    "scope_conditions",
}
PREDICTIVE_STATE_AUDIT_FIELDS = {
    "contract_version",
    "task_id",
    "seed",
    "proposal_space",
    "prior_timing",
    "online_prior_update",
    "common_random_numbers",
    "source_prior_contract",
    "source_prior_sha256",
    "probability_mode",
    "factor_text_sha256",
    "state_card_sha256",
    "factor_count",
    "factors",
    "sampled_true_ids",
    "sampled_false_ids",
}
PREDICTIVE_STATE_AUDIT_FACTOR_FIELDS = {
    "factor_id",
    "probability_true",
    "probability_false",
    "common_random_number",
    "draw_sha256",
    "sampled_state",
}
EGAB_LITE_ARMS = {"EVIDENCE_ONLY", "EGAB_LITE"}
EGAB_LITE_MIN_PROBABILITY_DISTANCE = 0.1
EGAB_LITE_PROBABILITY_TOLERANCE = 1e-12
EGAB_LITE_PROPERTY_FIELDS = {
    "property_id",
    "property_type",
    "proposition",
    "prior_probability",
    "scope_conditions",
    "observable_implications",
    "supporting_evidence",
    "counterevidence",
}
EGAB_LITE_ALGORITHM_ROUTE = re.compile(
    r"\b(?:logistic\s+regression|linear\s+regression|ridge|lasso|elastic\s*net|"
    r"random\s+forest|decision\s+tree|gradient\s+boost(?:ing)?|xgboost|lightgbm|"
    r"catboost|support\s+vector|svm|k[- ]?nearest|knn|gaussian\s+process|"
    r"neural\s+network|transformer|resnet|cnn|rnn|lstm|optimizer|architecture)\b",
    re.IGNORECASE,
)


def _probability(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _egab_lite_probability_is_informative(value: object) -> bool:
    return _probability(value) and (
        abs(float(value) - 0.5) + EGAB_LITE_PROBABILITY_TOLERANCE
        >= EGAB_LITE_MIN_PROBABILITY_DISTANCE
    )


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_egab_lite_startup_belief(
    *,
    task_id: str,
    arm: str,
    latent_prior: dict[str, Any] | None,
) -> dict[str, object]:
    """Build the admitted frozen probability card used by EGAB-Lite."""
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if arm not in EGAB_LITE_ARMS:
        raise ValueError(f"unsupported EGAB-Lite arm: {arm}")
    if arm == "EVIDENCE_ONLY" and latent_prior is not None:
        raise ValueError("evidence-only startup belief must not receive a prior")
    if arm == "EGAB_LITE" and latent_prior is None:
        raise ValueError("EGAB-Lite startup belief requires a prior")

    prior_hash: str | None = None
    properties: list[dict[str, object]] = []
    if latent_prior is not None:
        prior_errors = validate_latent_scientific_prior(
            latent_prior, fixture_mode=latent_prior_fixture_mode(latent_prior)
        )
        if prior_errors:
            raise ValueError("; ".join(prior_errors))
        if latent_prior.get("task_id") != task_id:
            raise ValueError("EGAB-Lite prior task mismatch")
        prior_rows = latent_prior.get("properties")
        if not isinstance(prior_rows, list) or not 0 <= len(prior_rows) <= 5:
            raise ValueError("EGAB-Lite requires zero to five compiled prior properties")
        for row in prior_rows:
            property_id = str(row.get("property_id") or "")
            semantic_text = [
                str(row.get("proposition") or ""),
                *[str(value) for value in row.get("scope_conditions", [])],
                *[str(value) for value in row.get("observable_implications", [])],
            ]
            if any(contains_route_directive(value) for value in semantic_text):
                raise ValueError(
                    f"EGAB-Lite property {property_id} contains route-directive language"
                )
            if any(EGAB_LITE_ALGORITHM_ROUTE.search(value) for value in semantic_text):
                raise ValueError(
                    f"EGAB-Lite property {property_id} is algorithm-specific"
                )
            if any(
                contains_realized_intervention_convention(value)
                for value in semantic_text
            ):
                raise ValueError(
                    f"EGAB-Lite property {property_id} encodes a realized intervention"
                )
        if latent_prior.get("prior_readiness") == "abstain":
            raise ValueError(
                "EGAB-Lite prior readiness is abstain; no sampling-eligible properties; "
                "treatment generation is refused"
            )
        prior_hash = latent_prior_sha256(latent_prior)
        eligible_rows = [
            row
            for row in prior_rows
            if row.get("sampling_eligible") is True
            and _egab_lite_probability_is_informative(row.get("prior_probability"))
        ]
        if not eligible_rows:
            raise ValueError("EGAB-Lite has no sampling-eligible properties; abstain")
        if len(eligible_rows) > 3:
            raise ValueError("EGAB-Lite startup card exceeds three eligible properties")
        for row in sorted(eligible_rows, key=lambda value: str(value["property_id"])):
            counter_ids = {str(value) for value in row["counterevidence_ids"]}
            supporting = [
                dict(locator)
                for locator in row["source_locators"]
                if str(locator["evidence_id"]) not in counter_ids
            ]
            counter = [
                dict(locator)
                for locator in row["source_locators"]
                if str(locator["evidence_id"]) in counter_ids
            ]
            if not supporting:
                raise ValueError("each EGAB-Lite property requires supporting evidence")
            properties.append(
                {
                    "property_id": row["property_id"],
                    "property_type": row["property_type"],
                    "proposition": row["proposition"],
                    "prior_probability": row["prior_probability"],
                    "scope_conditions": list(row["scope_conditions"]),
                    "observable_implications": list(row["observable_implications"]),
                    "supporting_evidence": supporting,
                    "counterevidence": counter,
                }
            )

    result: dict[str, object] = {
        "contract_version": EGAB_LITE_STARTUP_BELIEF_CONTRACT,
        "task_id": task_id,
        "arm": arm,
        "proposal_space": "open",
        "prior_timing": "startup_frozen" if latent_prior is not None else "none",
        "conditioning_mode": (
            "full_frozen_probability_card"
            if latent_prior is not None
            else "evidence_only"
        ),
        "advisory_status": "use_modify_or_reject",
        "prior_sha256": prior_hash,
        "property_count": len(properties),
        "properties": properties,
    }
    errors = validate_egab_lite_startup_belief(result)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_egab_lite_startup_belief(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != EGAB_LITE_STARTUP_BELIEF_CONTRACT
    ):
        return ["invalid EGAB-Lite startup belief contract"]
    errors: list[str] = []
    expected = {
        "contract_version",
        "task_id",
        "arm",
        "proposal_space",
        "prior_timing",
        "conditioning_mode",
        "advisory_status",
        "prior_sha256",
        "property_count",
        "properties",
    }
    if set(payload) != expected:
        errors.append("EGAB-Lite startup belief fields do not match the contract")
    arm = payload.get("arm")
    if arm not in EGAB_LITE_ARMS:
        errors.append("EGAB-Lite startup arm is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("EGAB-Lite proposal space must remain open")
    if payload.get("advisory_status") != "use_modify_or_reject":
        errors.append("EGAB-Lite prior must remain advisory")
    rows = payload.get("properties")
    if not isinstance(rows, list):
        return [*errors, "EGAB-Lite properties must be a list"]
    valid_count = (1 <= len(rows) <= 3) if arm == "EGAB_LITE" else len(rows) == 0
    if not valid_count or payload.get("property_count") != len(rows):
        errors.append("EGAB-Lite property count is invalid")
    expected_timing = "startup_frozen" if arm == "EGAB_LITE" else "none"
    expected_mode = (
        "full_frozen_probability_card" if arm == "EGAB_LITE" else "evidence_only"
    )
    if payload.get("prior_timing") != expected_timing:
        errors.append("EGAB-Lite prior timing is invalid")
    if payload.get("conditioning_mode") != expected_mode:
        errors.append("EGAB-Lite conditioning mode is invalid")
    prior_hash = payload.get("prior_sha256")
    if arm == "EGAB_LITE":
        if not isinstance(prior_hash, str) or re.fullmatch(r"[0-9a-f]{64}", prior_hash) is None:
            errors.append("EGAB-Lite prior hash is invalid")
    elif prior_hash is not None:
        errors.append("evidence-only startup belief must not contain a prior hash")
    property_ids: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != EGAB_LITE_PROPERTY_FIELDS:
            errors.append("EGAB-Lite property fields do not match the contract")
            continue
        property_id = row.get("property_id")
        if not isinstance(property_id, str) or not property_id.strip():
            errors.append("EGAB-Lite property ID must be non-empty")
        else:
            property_ids.append(property_id)
        if not _probability(row.get("prior_probability")):
            errors.append(f"EGAB-Lite property {property_id} probability is invalid")
        supporting = row.get("supporting_evidence")
        if not isinstance(supporting, list) or not supporting:
            errors.append(f"EGAB-Lite property {property_id} requires supporting_evidence")
        if not isinstance(row.get("counterevidence"), list):
            errors.append(f"EGAB-Lite property {property_id} counterevidence must be a list")
    if property_ids != sorted(property_ids) or len(property_ids) != len(set(property_ids)):
        errors.append("EGAB-Lite property IDs must be unique and sorted")
    return errors


def _predictive_draw(*, task_id: str, seed: int, factor_id: str) -> tuple[float, str]:
    digest = hashlib.sha256(
        f"egab.predictive_state.v1\0{task_id}\0{seed}\0{factor_id}".encode("utf-8")
    ).digest()
    draw_uint64 = int.from_bytes(digest[:8], byteorder="big", signed=False)
    return draw_uint64 / float(1 << 64), digest.hex()


def sample_predictive_state(
    *,
    task_id: str,
    seed: int,
    predictive_prior: dict[str, Any],
) -> tuple[dict[str, object], dict[str, object]]:
    """Draw a frozen advisory state while keeping probabilities controller-private."""
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if type(seed) is not int or seed < 0:
        raise ValueError("predictive state seed must be a non-negative integer")
    source_contract = predictive_prior.get("contract_version")
    prior_errors = (
        validate_predictive_prior_card(predictive_prior)
        if source_contract == PREDICTIVE_PRIOR_CARD_CONTRACT
        else validate_lite_predictive_prior_card(predictive_prior)
        if source_contract == LITE_PRIOR_CARD_CONTRACT
        else ["predictive state requires a supported predictive prior card"]
    )
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    if predictive_prior.get("task_id") != task_id:
        raise ValueError("predictive state prior task mismatch")

    state_factors: list[dict[str, object]] = []
    audit_factors: list[dict[str, object]] = []
    sampled_true_ids: list[str] = []
    sampled_false_ids: list[str] = []
    if source_contract == LITE_PRIOR_CARD_CONTRACT:
        factors = [
            {
                "factor_id": row["property_id"],
                "factor_type": "property",
                "question": row["property"],
                "state_true": row["state_true"],
                "state_false": row["state_false"],
                "observable_if_true": row["observable_if_true"],
                "observable_if_false": row["observable_if_false"],
                "scope_conditions": row["scope_conditions"],
                "probability_true": row["probability_true"],
                "probability_false": row["probability_false"],
            }
            for row in predictive_prior["properties"]
        ]
        factor_text_sha256 = str(predictive_prior["property_text_sha256"])
    else:
        factors = [dict(row) for row in predictive_prior["factors"]]
        factor_text_sha256 = str(predictive_prior["factor_text_sha256"])
    factors.sort(key=lambda row: str(row["factor_id"]))
    for factor in factors:
        factor_id = str(factor["factor_id"])
        probability_true = float(factor["probability_true"])
        probability_false = float(factor["probability_false"])
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=seed, factor_id=factor_id
        )
        sampled_true = draw < probability_true
        sampled_state = "true" if sampled_true else "false"
        state_factor: dict[str, object] = {
                "factor_id": factor_id,
                "factor_type": factor["factor_type"],
                "question": factor["question"],
                "sampled_state": sampled_state,
                "state_description": factor[
                    "state_true" if sampled_true else "state_false"
                ],
                "observable_prediction": factor[
                    "observable_if_true" if sampled_true else "observable_if_false"
                ],
                "scope_conditions": list(factor["scope_conditions"]),
            }
        if "operational_boundary" in factor:
            state_factor["operational_boundary"] = copy.deepcopy(
                factor["operational_boundary"]
            )
        state_factors.append(state_factor)
        audit_factors.append(
            {
                "factor_id": factor_id,
                "probability_true": probability_true,
                "probability_false": probability_false,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "sampled_state": sampled_state,
            }
        )
        (sampled_true_ids if sampled_true else sampled_false_ids).append(factor_id)

    state_card: dict[str, object] = {
        "contract_version": PREDICTIVE_STATE_CARD_CONTRACT,
        "task_id": task_id,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "conditioning_mode": "prior_predictive_state_sample",
        "advisory_status": "uncertain_prior_predictive_draw",
        "factor_count": len(state_factors),
        "factors": state_factors,
    }
    probability_mode = predictive_prior.get("probability_mode")
    if probability_mode is None and source_contract == LITE_PRIOR_CARD_CONTRACT:
        probability_mode = (
            "uniform"
            if all(
                factor.get("probability_true") == 0.5
                for factor in predictive_prior.get("properties", [])
                if isinstance(factor, dict)
            )
            else "literature"
        )
    audit: dict[str, object] = {
        "contract_version": PREDICTIVE_STATE_AUDIT_CONTRACT,
        "task_id": task_id,
        "seed": seed,
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "common_random_numbers": True,
        "source_prior_contract": source_contract,
        "source_prior_sha256": _canonical_sha256(predictive_prior),
        "probability_mode": probability_mode,
        "factor_text_sha256": factor_text_sha256,
        "state_card_sha256": _canonical_sha256(state_card),
        "factor_count": len(audit_factors),
        "factors": audit_factors,
        "sampled_true_ids": sampled_true_ids,
        "sampled_false_ids": sampled_false_ids,
    }
    errors = [
        *validate_predictive_state_card(state_card),
        *validate_predictive_state_audit(audit, state_card=state_card),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    return state_card, audit


def validate_predictive_state_card(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_STATE_CARD_CONTRACT
    ):
        return ["invalid predictive state card contract"]
    errors: list[str] = []
    if set(payload) != PREDICTIVE_STATE_CARD_FIELDS:
        errors.append("predictive state card fields do not match the contract")
    if not isinstance(payload.get("task_id"), str) or not payload.get("task_id", "").strip():
        errors.append("predictive state card task ID must be non-empty")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("predictive state card timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("predictive state card proposal space must remain open")
    if payload.get("conditioning_mode") != "prior_predictive_state_sample":
        errors.append("predictive state card conditioning mode is invalid")
    if payload.get("advisory_status") != "uncertain_prior_predictive_draw":
        errors.append("predictive state card advisory status is invalid")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("predictive state card factors must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("predictive state card factor count mismatch")
    factor_ids: list[str] = []
    for factor in factors:
        if not isinstance(factor, dict) or set(factor) not in {
            frozenset(PREDICTIVE_STATE_FACTOR_FIELDS),
            frozenset({*PREDICTIVE_STATE_FACTOR_FIELDS, "operational_boundary"}),
        }:
            errors.append("predictive state factor fields do not match the contract")
            continue
        factor_id = factor.get("factor_id")
        if not isinstance(factor_id, str) or not factor_id.strip():
            errors.append("predictive state factor ID must be non-empty")
        else:
            factor_ids.append(factor_id)
        if factor.get("sampled_state") not in {"true", "false"}:
            errors.append("predictive state factor sampled state is invalid")
        for field in ("factor_type", "question", "state_description", "observable_prediction"):
            if not isinstance(factor.get(field), str) or not factor.get(field, "").strip():
                errors.append(f"predictive state factor {field} must be non-empty")
        scopes = factor.get("scope_conditions")
        if not isinstance(scopes, list) or not scopes or not all(
            isinstance(value, str) and value.strip() for value in scopes
        ):
            errors.append("predictive state factor scope conditions are invalid")
        if "operational_boundary" in factor:
            boundary = factor["operational_boundary"]
            if not isinstance(boundary, dict) or set(boundary) != OPERATIONAL_BOUNDARY_FIELDS:
                errors.append("predictive state operational boundary fields do not match")
            else:
                for field in sorted(OPERATIONAL_BOUNDARY_FIELDS):
                    values = boundary.get(field)
                    if (
                        not isinstance(values, list)
                        or not values
                        or not all(
                            isinstance(value, str) and value.strip()
                            for value in values
                        )
                        or len(values) != len(set(values))
                    ):
                        errors.append(
                            "predictive state operational boundary "
                            f"{field} must be non-empty unique strings"
                        )
    if factor_ids != sorted(factor_ids) or len(factor_ids) != len(set(factor_ids)):
        errors.append("predictive state factor IDs must be unique and sorted")
    forbidden = {"probability_true", "probability_false", "seed", "draw", "arm"}
    if forbidden & set(payload):
        errors.append("predictive state card exposes controller-private fields")
    if any(forbidden & set(row) for row in factors if isinstance(row, dict)):
        errors.append("predictive state factor exposes controller-private fields")
    return errors


def validate_predictive_state_audit(
    payload: object,
    *,
    state_card: dict[str, Any] | None = None,
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_STATE_AUDIT_CONTRACT
    ):
        return ["invalid predictive state audit contract"]
    errors: list[str] = []
    if set(payload) != PREDICTIVE_STATE_AUDIT_FIELDS:
        errors.append("predictive state audit fields do not match the contract")
    task_id = payload.get("task_id")
    seed = payload.get("seed")
    if not isinstance(task_id, str) or not task_id.strip():
        errors.append("predictive state audit task ID must be non-empty")
    if type(seed) is not int or seed < 0:
        errors.append("predictive state audit seed is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("predictive state audit proposal space must remain open")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("predictive state audit timing is invalid")
    if payload.get("online_prior_update") is not False:
        errors.append("predictive state audit cannot update online")
    if payload.get("common_random_numbers") is not True:
        errors.append("predictive state audit must use common random numbers")
    if payload.get("source_prior_contract") not in {
        PREDICTIVE_PRIOR_CARD_CONTRACT,
        LITE_PRIOR_CARD_CONTRACT,
    }:
        errors.append("predictive state audit source contract is invalid")
    for field in ("source_prior_sha256", "factor_text_sha256", "state_card_sha256"):
        value = payload.get(field)
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            errors.append(f"predictive state audit {field} must be sha256")
    if payload.get("probability_mode") not in {"uniform", "literature", "permuted"}:
        errors.append("predictive state audit probability mode is invalid")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("predictive state audit factors must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("predictive state audit factor count mismatch")
    true_ids: list[str] = []
    false_ids: list[str] = []
    for factor in factors:
        if not isinstance(factor, dict) or set(factor) != PREDICTIVE_STATE_AUDIT_FACTOR_FIELDS:
            errors.append("predictive state audit factor fields do not match")
            continue
        factor_id = str(factor.get("factor_id") or "")
        if not factor_id:
            errors.append("predictive state audit factor ID must be non-empty")
            continue
        q_true = factor.get("probability_true")
        q_false = factor.get("probability_false")
        draw = factor.get("common_random_number")
        if not _probability(q_true) or not _probability(q_false) or not math.isclose(
            float(q_true) + float(q_false), 1.0, abs_tol=1e-12
        ):
            errors.append(f"predictive state audit probabilities are invalid for {factor_id}")
        if not _probability(draw) or float(draw) >= 1.0:
            errors.append(f"predictive state audit draw is invalid for {factor_id}")
        draw_hash = factor.get("draw_sha256")
        if not isinstance(draw_hash, str) or re.fullmatch(r"[0-9a-f]{64}", draw_hash) is None:
            errors.append(f"predictive state audit draw hash is invalid for {factor_id}")
        elif isinstance(task_id, str) and type(seed) is int:
            expected_draw, expected_hash = _predictive_draw(
                task_id=task_id, seed=seed, factor_id=factor_id
            )
            if draw != expected_draw or draw_hash != expected_hash:
                errors.append(f"predictive state audit common draw mismatch for {factor_id}")
        sampled_state = factor.get("sampled_state")
        if sampled_state not in {"true", "false"}:
            errors.append(f"predictive state audit sampled state is invalid for {factor_id}")
        elif _probability(q_true) and _probability(draw):
            expected_state = "true" if float(draw) < float(q_true) else "false"
            if sampled_state != expected_state:
                errors.append(f"predictive state audit threshold mismatch for {factor_id}")
            (true_ids if sampled_state == "true" else false_ids).append(factor_id)
    if payload.get("sampled_true_ids") != true_ids:
        errors.append("predictive state audit true IDs mismatch")
    if payload.get("sampled_false_ids") != false_ids:
        errors.append("predictive state audit false IDs mismatch")
    if state_card is not None:
        card_errors = validate_predictive_state_card(state_card)
        errors.extend(card_errors)
        if not card_errors and payload.get("state_card_sha256") != _canonical_sha256(state_card):
            errors.append("predictive state audit card hash mismatch")
        card_states = {
            str(row["factor_id"]): str(row["sampled_state"])
            for row in state_card.get("factors", [])
            if isinstance(row, dict)
        }
        audit_states = {
            str(row["factor_id"]): str(row["sampled_state"])
            for row in factors
            if isinstance(row, dict)
        }
        if card_states != audit_states:
            errors.append("predictive state audit and card states mismatch")
    return errors


def sample_startup_belief(
    *,
    task_id: str,
    arm: str,
    seed: int,
    latent_prior: dict[str, Any] | None,
    exploration_probability: float = 0.2,
) -> dict[str, object]:
    """Use common random numbers to sample direct prior-predictive context."""
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if arm not in STARTUP_ARMS:
        raise ValueError(f"unsupported startup arm: {arm}")
    if type(seed) is not int:
        raise ValueError("startup seed must be an integer")
    if not _probability(exploration_probability) or float(exploration_probability) >= 1.0:
        raise ValueError("exploration_probability must be in [0, 1)")
    if arm == "NATIVE" and latent_prior is not None:
        raise ValueError("native startup belief must not receive a prior")
    if arm != "NATIVE" and latent_prior is None:
        raise ValueError("treatment startup belief requires a prior")

    prior_hash: str | None = None
    prior_rows: list[dict[str, Any]] = []
    if latent_prior is not None:
        errors = validate_latent_scientific_prior(
            latent_prior, fixture_mode=latent_prior_fixture_mode(latent_prior)
        )
        if errors:
            raise ValueError("; ".join(errors))
        if latent_prior.get("task_id") != task_id:
            raise ValueError("startup prior task mismatch")
        prior_hash = latent_prior_sha256(latent_prior)
        prior_rows = sorted(
            (dict(row) for row in latent_prior["properties"]),
            key=lambda value: str(value["property_id"]),
        )

    probability_mode = {
        "NATIVE": "none",
        "UNWEIGHTED": "unweighted",
        "CORRECT": "correct",
        "PERMUTED": "permuted",
    }[arm]
    generator = random.Random(seed)
    exploration_draw = generator.random()
    open_exploration = arm != "NATIVE" and exploration_draw < float(
        exploration_probability
    )
    property_rows: list[dict[str, object]] = []
    active_ids: list[str] = []
    for row in prior_rows:
        probability = 0.5 if arm == "UNWEIGHTED" else float(row["prior_probability"])
        draw = generator.random()
        eligible = bool(row.get("sampling_eligible", True))
        active = eligible and not open_exploration and draw < probability
        property_id = str(row["property_id"])
        if active:
            active_ids.append(property_id)
        property_rows.append(
            {
                "property_id": property_id,
                "proposition": str(row["proposition"]),
                "prior_probability": probability,
                "draw": draw,
                "sampling_eligible": eligible,
                "active": active,
                "evidence_ids": list(row["evidence_ids"]),
                "source_locators": list(row["source_locators"]),
            }
        )

    result: dict[str, object] = {
        "contract_version": STARTUP_BELIEF_CONTRACT,
        "task_id": task_id,
        "arm": arm,
        "seed": seed,
        "proposal_space": "open",
        "prior_timing": "startup_frozen" if latent_prior is not None else "none",
        "probability_mode": probability_mode,
        "exploration_probability": float(exploration_probability),
        "exploration_draw": exploration_draw,
        "open_exploration": open_exploration,
        "prior_sha256": prior_hash,
        "properties": property_rows,
        "active_property_ids": active_ids,
    }
    errors = validate_startup_belief(result)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_startup_belief(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != STARTUP_BELIEF_CONTRACT:
        return ["invalid startup belief contract"]
    errors: list[str] = []
    expected = {
        "contract_version",
        "task_id",
        "arm",
        "seed",
        "proposal_space",
        "prior_timing",
        "probability_mode",
        "exploration_probability",
        "exploration_draw",
        "open_exploration",
        "prior_sha256",
        "properties",
        "active_property_ids",
    }
    if set(payload) != expected:
        errors.append("startup belief root fields do not match the contract")
    if payload.get("arm") not in STARTUP_ARMS:
        errors.append("startup belief arm is invalid")
    if payload.get("probability_mode") not in PROBABILITY_MODES:
        errors.append("startup belief probability mode is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("startup belief proposal space must remain open")
    if type(payload.get("seed")) is not int:
        errors.append("startup belief seed must be an integer")
    for field in ("exploration_probability", "exploration_draw"):
        if not _probability(payload.get(field)):
            errors.append(f"startup belief {field} is invalid")
    if not isinstance(payload.get("open_exploration"), bool):
        errors.append("startup belief exploration flag is invalid")
    prior_hash = payload.get("prior_sha256")
    if prior_hash is not None and (
        not isinstance(prior_hash, str) or re.fullmatch(r"[0-9a-f]{64}", prior_hash) is None
    ):
        errors.append("startup belief prior hash is invalid")
    rows = payload.get("properties")
    if not isinstance(rows, list):
        return [*errors, "startup belief properties must be a list"]
    active_ids: list[str] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != PROPERTY_FIELDS:
            errors.append("startup belief property fields do not match the contract")
            continue
        property_id = str(row.get("property_id") or "")
        if not property_id or property_id in seen:
            errors.append(f"duplicate or missing startup property ID {property_id}")
        seen.add(property_id)
        if not _probability(row.get("prior_probability")) or not _probability(row.get("draw")):
            errors.append(f"startup property {property_id} probability or draw is invalid")
        if not isinstance(row.get("sampling_eligible"), bool) or not isinstance(
            row.get("active"), bool
        ):
            errors.append(f"startup property {property_id} flags are invalid")
        if row.get("active"):
            active_ids.append(property_id)
    if payload.get("active_property_ids") != active_ids:
        errors.append("startup belief active property IDs are invalid")
    if payload.get("open_exploration") and active_ids:
        errors.append("open exploration must not activate prior properties")
    if payload.get("arm") == "NATIVE" and (rows or prior_hash is not None):
        errors.append("native startup belief must not contain prior properties")
    return errors
