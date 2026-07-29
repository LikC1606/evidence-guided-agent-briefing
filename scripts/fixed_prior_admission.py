#!/usr/bin/env python3
"""Treatment-blind admission audit for decision-separating fixed priors."""

from __future__ import annotations

import re
from typing import Any

from scripts.fixed_prior_decision import (
    validate_factor_decision_bridge,
)
from scripts.fixed_task_prior import validate_task_start_prior
from scripts.task_belief_contracts import canonical_sha256


ADMISSION_CONTRACT = "egab.fixed_prior_admission.v1"
NON_NEUTRAL_DISTANCE = 0.10
MIN_ELIGIBLE_FACTOR_COUNT = 1
TASK_OVERLAP_VALUES = {"absent", "partial", "present"}
NATIVE_RELATION_VALUES = {"absent", "opposing", "partial", "present"}
SEPARATION_VALUES = {"separating", "weak", "same_action"}
ASSESSMENT_INPUT_FIELDS = {
    "factor_id",
    "task_contract_overlap",
    "native_hypothesis_overlap",
    "decision_separation",
    "rationale",
}
ASSESSMENT_FIELDS = {
    *ASSESSMENT_INPUT_FIELDS,
    "source_robust",
    "probability_non_neutral",
    "eligible",
}
ROOT_FIELDS = {
    "contract_version",
    "task_id",
    "status",
    "reason_codes",
    "prior_sha256",
    "decision_bridge_sha256",
    "task_contract_sha256",
    "native_hypothesis_sha256",
    "source_robustness_sha256",
    "auditor_model",
    "auditor_reasoning_effort",
    "auditor_independent",
    "native_screen_stage",
    "treatment_outcomes_seen",
    "prior_modified_after_native",
    "non_neutral_distance",
    "minimum_eligible_factor_count",
    "eligible_factor_ids",
    "factors",
}


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value.strip()


def _robust_ids(report: dict[str, Any]) -> set[str]:
    ids = report.get("robust_factor_ids")
    if not isinstance(ids, list) or not all(
        isinstance(value, str) and value.strip() for value in ids
    ):
        raise ValueError("source robustness report requires robust_factor_ids")
    return set(ids)


def build_fixed_prior_admission(
    *,
    prior: dict[str, Any],
    decision_bridge: dict[str, Any],
    task_contract: dict[str, Any],
    native_hypothesis: dict[str, Any],
    source_robustness: dict[str, Any],
    assessments: list[dict[str, Any]],
    auditor_model: str,
    auditor_reasoning_effort: str,
) -> dict[str, object]:
    prior_errors = validate_task_start_prior(prior)
    bridge_errors = validate_factor_decision_bridge(decision_bridge)
    if prior_errors or bridge_errors:
        raise ValueError("; ".join([*prior_errors, *bridge_errors]))
    if prior.get("probability_mode") != "literature":
        raise ValueError("admission requires the frozen literature prior")
    if prior.get("task_id") != decision_bridge.get("task_id"):
        raise ValueError("admission prior and decision bridge task mismatch")
    if prior.get("decision_bridge_sha256") != canonical_sha256(decision_bridge):
        raise ValueError("admission prior is not bound to the decision bridge")
    if task_contract.get("task_id") != prior.get("task_id"):
        raise ValueError("admission task contract mismatch")
    if native_hypothesis.get("task_id") != prior.get("task_id"):
        raise ValueError("admission Native hypothesis mismatch")
    if source_robustness.get("contract_version") != "egab.prior_source_robustness.v1":
        raise ValueError("invalid source robustness contract")
    if source_robustness.get("task_id") != prior.get("task_id"):
        raise ValueError("admission source robustness task mismatch")
    robust_ids = _robust_ids(source_robustness)
    probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    bridge_ids = {str(row["factor_id"]) for row in decision_bridge["factors"]}
    if set(probabilities) != bridge_ids:
        raise ValueError("admission prior and decision bridge factor IDs differ")
    assessment_by_id: dict[str, dict[str, Any]] = {}
    for row in assessments:
        if not isinstance(row, dict) or set(row) != ASSESSMENT_INPUT_FIELDS:
            raise ValueError("admission assessment fields do not match the contract")
        factor_id = _text(row.get("factor_id"), "admission factor_id")
        if factor_id in assessment_by_id:
            raise ValueError(f"duplicate admission assessment for {factor_id}")
        if row.get("task_contract_overlap") not in TASK_OVERLAP_VALUES:
            raise ValueError(f"invalid task-contract overlap for {factor_id}")
        if row.get("native_hypothesis_overlap") not in NATIVE_RELATION_VALUES:
            raise ValueError(f"invalid Native overlap for {factor_id}")
        if row.get("decision_separation") not in SEPARATION_VALUES:
            raise ValueError(f"invalid decision separation for {factor_id}")
        _text(row.get("rationale"), f"admission rationale for {factor_id}")
        assessment_by_id[factor_id] = row
    if set(assessment_by_id) != set(probabilities):
        raise ValueError("admission assessments must cover every frozen factor")

    factor_rows: list[dict[str, object]] = []
    eligible_ids: list[str] = []
    for factor_id in sorted(probabilities):
        source = assessment_by_id[factor_id]
        robust = factor_id in robust_ids
        non_neutral = abs(probabilities[factor_id] - 0.5) >= NON_NEUTRAL_DISTANCE
        eligible = (
            robust
            and non_neutral
            and source["task_contract_overlap"] == "absent"
            and source["native_hypothesis_overlap"] in {"absent", "opposing"}
            and source["decision_separation"] == "separating"
        )
        if eligible:
            eligible_ids.append(factor_id)
        factor_rows.append(
            {
                **source,
                "source_robust": robust,
                "probability_non_neutral": non_neutral,
                "eligible": eligible,
            }
        )
    reason_codes: list[str] = []
    if not eligible_ids:
        reason_codes.append("no_conditionally_novel_decision_separating_factor")
    elif len(eligible_ids) < MIN_ELIGIBLE_FACTOR_COUNT:
        reason_codes.append(
            "insufficient_conditionally_novel_decision_separating_factors"
        )
    admitted = len(eligible_ids) >= MIN_ELIGIBLE_FACTOR_COUNT
    result: dict[str, object] = {
        "contract_version": ADMISSION_CONTRACT,
        "task_id": prior["task_id"],
        "status": "admitted" if admitted else "rejected",
        "reason_codes": reason_codes,
        "prior_sha256": canonical_sha256(prior),
        "decision_bridge_sha256": canonical_sha256(decision_bridge),
        "task_contract_sha256": canonical_sha256(task_contract),
        "native_hypothesis_sha256": canonical_sha256(native_hypothesis),
        "source_robustness_sha256": canonical_sha256(source_robustness),
        "auditor_model": _text(auditor_model, "auditor_model"),
        "auditor_reasoning_effort": _text(
            auditor_reasoning_effort, "auditor_reasoning_effort"
        ),
        "auditor_independent": True,
        "native_screen_stage": "first_hypothesis_only",
        "treatment_outcomes_seen": False,
        "prior_modified_after_native": False,
        "non_neutral_distance": NON_NEUTRAL_DISTANCE,
        "minimum_eligible_factor_count": MIN_ELIGIBLE_FACTOR_COUNT,
        "eligible_factor_ids": eligible_ids,
        "factors": factor_rows,
    }
    errors = validate_fixed_prior_admission(
        result,
        prior=prior,
        decision_bridge=decision_bridge,
        task_contract=task_contract,
        native_hypothesis=native_hypothesis,
        source_robustness=source_robustness,
    )
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_fixed_prior_admission(
    payload: object,
    *,
    prior: dict[str, Any] | None = None,
    decision_bridge: dict[str, Any] | None = None,
    task_contract: dict[str, Any] | None = None,
    native_hypothesis: dict[str, Any] | None = None,
    source_robustness: dict[str, Any] | None = None,
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != ADMISSION_CONTRACT
    ):
        return ["invalid fixed-prior admission contract"]
    errors: list[str] = []
    if set(payload) != ROOT_FIELDS:
        errors.append("fixed-prior admission root fields do not match the contract")
    if payload.get("status") not in {"admitted", "rejected"}:
        errors.append("fixed-prior admission status is invalid")
    for field in (
        "prior_sha256",
        "decision_bridge_sha256",
        "task_contract_sha256",
        "native_hypothesis_sha256",
        "source_robustness_sha256",
    ):
        if not isinstance(payload.get(field), str) or not re.fullmatch(
            r"[0-9a-f]{64}", str(payload.get(field) or "")
        ):
            errors.append(f"fixed-prior admission {field} must be sha256")
    if payload.get("auditor_independent") is not True:
        errors.append("fixed-prior admission auditor must be independent")
    if payload.get("native_screen_stage") != "first_hypothesis_only":
        errors.append("fixed-prior admission must use only the Native first hypothesis")
    if payload.get("treatment_outcomes_seen") is not False:
        errors.append("fixed-prior admission must not see treatment outcomes")
    if payload.get("prior_modified_after_native") is not False:
        errors.append("fixed-prior admission must not modify the prior after Native")
    if payload.get("non_neutral_distance") != NON_NEUTRAL_DISTANCE:
        errors.append("fixed-prior admission non-neutral threshold mismatch")
    if payload.get("minimum_eligible_factor_count") != MIN_ELIGIBLE_FACTOR_COUNT:
        errors.append("fixed-prior admission minimum eligible-factor count mismatch")
    rows = payload.get("factors")
    if not isinstance(rows, list) or not rows:
        return [*errors, "fixed-prior admission factors must be non-empty"]
    eligible: list[str] = []
    ids: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != ASSESSMENT_FIELDS:
            errors.append("fixed-prior admission factor fields do not match the contract")
            continue
        factor_id = row.get("factor_id")
        if not isinstance(factor_id, str) or not factor_id.strip():
            errors.append("fixed-prior admission factor ID must be non-empty")
            continue
        ids.append(factor_id)
        if row.get("task_contract_overlap") not in TASK_OVERLAP_VALUES:
            errors.append(f"fixed-prior admission task overlap invalid for {factor_id}")
        if row.get("native_hypothesis_overlap") not in NATIVE_RELATION_VALUES:
            errors.append(f"fixed-prior admission Native overlap invalid for {factor_id}")
        if row.get("decision_separation") not in SEPARATION_VALUES:
            errors.append(f"fixed-prior admission separation invalid for {factor_id}")
        if not isinstance(row.get("source_robust"), bool) or not isinstance(
            row.get("probability_non_neutral"), bool
        ):
            errors.append(f"fixed-prior admission computed flags invalid for {factor_id}")
        expected_eligible = (
            row.get("source_robust") is True
            and row.get("probability_non_neutral") is True
            and row.get("task_contract_overlap") == "absent"
            and row.get("native_hypothesis_overlap") in {"absent", "opposing"}
            and row.get("decision_separation") == "separating"
        )
        if row.get("eligible") is not expected_eligible:
            errors.append(f"fixed-prior admission eligibility invalid for {factor_id}")
        if expected_eligible:
            eligible.append(factor_id)
    if len(ids) != len(set(ids)):
        errors.append("fixed-prior admission factor IDs must be unique")
    if payload.get("eligible_factor_ids") != eligible:
        errors.append("fixed-prior admission eligible factor IDs mismatch")
    expected_status = (
        "admitted" if len(eligible) >= MIN_ELIGIBLE_FACTOR_COUNT else "rejected"
    )
    if payload.get("status") != expected_status:
        errors.append("fixed-prior admission status does not match factors")
    if not eligible:
        expected_reasons = ["no_conditionally_novel_decision_separating_factor"]
    elif len(eligible) < MIN_ELIGIBLE_FACTOR_COUNT:
        expected_reasons = [
            "insufficient_conditionally_novel_decision_separating_factors"
        ]
    else:
        expected_reasons = []
    if payload.get("reason_codes") != expected_reasons:
        errors.append("fixed-prior admission reason codes mismatch")

    bound = {
        "prior_sha256": prior,
        "decision_bridge_sha256": decision_bridge,
        "task_contract_sha256": task_contract,
        "native_hypothesis_sha256": native_hypothesis,
        "source_robustness_sha256": source_robustness,
    }
    for field, value in bound.items():
        if value is not None and payload.get(field) != canonical_sha256(value):
            errors.append(f"fixed-prior admission {field} binding mismatch")
    if prior is not None:
        expected_ids = {
            str(row.get("factor_id"))
            for row in prior.get("factors", [])
            if isinstance(row, dict)
        }
        if set(ids) != expected_ids:
            errors.append("fixed-prior admission factors do not match prior")
        if payload.get("task_id") != prior.get("task_id"):
            errors.append("fixed-prior admission task does not match prior")
    return errors
