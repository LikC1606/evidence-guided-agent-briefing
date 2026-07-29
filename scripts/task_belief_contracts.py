#!/usr/bin/env python3
"""Contracts and canonical validation for dynamic task beliefs."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import PurePosixPath
from typing import Any


CLAIMS_CONTRACT = "egab.task_belief_claims.v1"
STATE_CONTRACT = "egab.task_belief_state.v1"
PACKET_CONTRACT = "egab.task_belief_packet.v1"
HYPOTHESIS_CONTRACT = "egab.hypothesis_registration.v1"
OBSERVATION_CONTRACT = "egab.belief_observation.v1"
UPDATE_CONTRACT = "egab.belief_update.v1"
CLAIM_ROLES = {"mechanism_prior", "procedure_guardrail"}

SHA256_FIELDS = {
    "claims_sha256",
    "state_sha256",
    "previous_state_sha256",
    "hypothesis_sha256",
    "attribution_audit_sha256",
    "evaluator_sha256",
    "observation_sha256",
    "next_state_sha256",
    "evidence_snapshot_sha256",
}

CLAIMS_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_snapshot_sha256",
    "claim_count",
    "compiler",
    "available_capabilities",
    "claims",
}

CLAIM_FIELDS = {
    "claim_id",
    "claim_role",
    "statement",
    "scope_conditions",
    "predicted_observation",
    "metric_direction",
    "source_ids",
    "evidence_ids",
    "source_locators",
    "source_reliability",
    "evidence_weight_sum",
    "claim_score",
    "initial_task_applicability",
    "required_capabilities",
    "intervention_dimension",
    "forbidden_edit_markers",
}
LOCATOR_FIELDS = {"source_id", "evidence_id", "path", "locator"}
STATE_CLAIM_FIELDS = {
    "claim_id",
    "source_reliability",
    "task_applicability",
    "update_count",
}
PACKET_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "state_sha256",
    "claims_sha256",
    "maximum_claims",
    "claims",
    "control",
}
PACKET_CLAIM_FIELDS = {
    "claim_id",
    "category",
    "statement",
    "scope_conditions",
    "task_applicability",
    "predicted_observation",
    "metric_direction",
    "source_locators",
    "required_capabilities",
    "intervention_dimension",
    "forbidden_edit_markers",
}
HYPOTHESIS_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "hypothesis_id",
    "origin",
    "statement",
    "family",
    "primary_claim_id",
    "predicted_direction",
    "metric_key",
    "falsification_threshold",
    "normalization_scale",
    "reference_kind",
    "allowed_edit_surface",
    "isolation_reason",
    "intervention_dimension",
    "forbidden_edit_markers",
}

QUALITY_GATE_FIELDS = {
    "required_capabilities",
    "intervention_dimension",
    "forbidden_edit_markers",
}
OBSERVATION_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "hypothesis_id",
    "primary_claim_id",
    "metric_key",
    "metric_before",
    "metric_after",
    "metric_direction",
    "noise_threshold",
    "normalization_scale",
    "outcome_score",
    "execution_status",
    "attributable",
    "metric_revealed_during_audit",
    "hypothesis_sha256",
    "attribution_audit_sha256",
    "evaluator_sha256",
}
UPDATE_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "primary_claim_id",
    "status",
    "previous_probability",
    "outcome_score",
    "next_probability",
    "previous_state_sha256",
    "hypothesis_sha256",
    "observation_sha256",
    "next_state_sha256",
}


def canonical_sha256(payload: object) -> str:
    try:
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as error:
        raise ValueError(f"payload is not canonical JSON: {error}") from error
    return hashlib.sha256((serialized + "\n").encode("utf-8")).hexdigest()


def _is_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _probability(value: object) -> bool:
    return _is_number(value) and 0.0 <= float(value) <= 1.0


def _is_sha256(value: object, *, nullable: bool = False) -> bool:
    if nullable and value is None:
        return True
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_list(value: object, *, allow_empty: bool = False) -> bool:
    return (
        isinstance(value, list)
        and (allow_empty or bool(value))
        and all(_nonempty(item) for item in value)
    )


def _safe_relative(value: object) -> bool:
    if not isinstance(value, str):
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and str(path) not in {"", "."} and ".." not in path.parts


def _unexpected(row: dict[str, Any], expected: set[str]) -> str:
    return ", ".join(sorted(set(row) - expected))


def validate_claims_payload(payload: object, *, fixture_mode: bool = False) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != CLAIMS_CONTRACT:
        return ["invalid task-belief claims contract"]
    errors: list[str] = []
    extra = _unexpected(payload, CLAIMS_FIELDS)
    if extra:
        errors.append(f"claims payload has unexpected fields: {extra}")
    if not _nonempty(payload.get("task_id")):
        errors.append("claims task_id must be non-empty")
    if not _is_sha256(payload.get("evidence_snapshot_sha256")):
        errors.append("claims evidence_snapshot_sha256 must be a lowercase sha256")
    capabilities = payload.get("available_capabilities")
    if capabilities is not None and not _string_list(capabilities):
        errors.append("claims available_capabilities must be a non-empty string list")
    rows = payload.get("claims")
    if not isinstance(rows, list):
        return [*errors, "claims must be a list"]
    minimum = 1 if fixture_mode else 5
    if not minimum <= len(rows) <= 10:
        errors.append("claims must contain 5 to 10 records")
    if payload.get("claim_count") != len(rows):
        errors.append("claim_count must equal claims length")
    compiler = payload.get("compiler")
    if not isinstance(compiler, dict) or set(compiler) != {
        "transform",
        "kappa",
        "lower_prior",
        "upper_prior",
    }:
        errors.append("claims compiler must contain exact transform parameters")
    ids: set[str] = set()
    for index, value in enumerate(rows):
        if not isinstance(value, dict):
            errors.append(f"claim at index {index} must be an object")
            continue
        claim_id = str(value.get("claim_id", ""))
        if not claim_id:
            errors.append(f"claim at index {index} requires claim_id")
            continue
        if claim_id in ids:
            errors.append(f"duplicate claim_id {claim_id}")
        ids.add(claim_id)
        extra = _unexpected(value, CLAIM_FIELDS)
        if extra:
            errors.append(f"claim {claim_id} has unexpected fields: {extra}")
        claim_role = value.get("claim_role")
        if claim_role is not None and claim_role not in CLAIM_ROLES:
            errors.append(
                f"claim {claim_id} claim_role must be mechanism_prior or procedure_guardrail"
            )
        for field in ("statement", "predicted_observation"):
            if not _nonempty(value.get(field)):
                errors.append(f"claim {claim_id} {field} must be non-empty")
        if not _string_list(value.get("scope_conditions")):
            errors.append(f"claim {claim_id} scope_conditions must be a non-empty string list")
        if value.get("metric_direction") not in {"increase", "decrease"}:
            errors.append(f"claim {claim_id} metric_direction must be increase or decrease")
        for field in ("source_ids", "evidence_ids"):
            if not _string_list(value.get(field)):
                errors.append(f"claim {claim_id} {field} must be non-empty")
        locators = value.get("source_locators")
        if not isinstance(locators, list) or not locators:
            errors.append(f"claim {claim_id} source_locators must be non-empty")
        else:
            for locator in locators:
                if not isinstance(locator, dict) or set(locator) != LOCATOR_FIELDS:
                    errors.append(f"claim {claim_id} source locator has invalid fields")
                    continue
                if not _safe_relative(locator.get("path")):
                    errors.append(f"claim {claim_id} locator path must be safe and relative")
                if not all(_nonempty(locator.get(field)) for field in LOCATOR_FIELDS - {"path"}):
                    errors.append(f"claim {claim_id} source locator fields must be non-empty")
        for field in ("source_reliability", "initial_task_applicability"):
            if not _probability(value.get(field)):
                errors.append(f"claim {claim_id} {field} must be finite and in [0, 1]")
        if not _is_number(value.get("evidence_weight_sum")) or float(value.get("evidence_weight_sum", -1)) < 0:
            errors.append(f"claim {claim_id} evidence_weight_sum must be finite and non-negative")
        if not _is_number(value.get("claim_score")):
            errors.append(f"claim {claim_id} claim_score must be finite")
        quality_fields = QUALITY_GATE_FIELDS & set(value)
        if quality_fields and quality_fields != QUALITY_GATE_FIELDS:
            errors.append(f"claim {claim_id} quality gate fields must be complete")
        elif quality_fields:
            if not _string_list(value.get("required_capabilities")):
                errors.append(
                    f"claim {claim_id} required_capabilities must be a non-empty string list"
                )
            if not _nonempty(value.get("intervention_dimension")):
                errors.append(
                    f"claim {claim_id} intervention_dimension must be non-empty"
                )
            if not _string_list(value.get("forbidden_edit_markers")):
                errors.append(
                    f"claim {claim_id} forbidden_edit_markers must be non-empty"
                )
    return errors


def validate_belief_state(
    payload: object,
    claims_payload: object | None = None,
    *,
    fixture_mode: bool = False,
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != STATE_CONTRACT:
        return ["invalid task-belief state contract"]
    errors: list[str] = []
    expected = {
        "contract_version",
        "task_id",
        "round",
        "claims_sha256",
        "previous_state_sha256",
        "claims",
    }
    extra = _unexpected(payload, expected)
    if extra:
        errors.append(f"belief state has unexpected fields: {extra}")
    if not _nonempty(payload.get("task_id")):
        errors.append("belief state task_id must be non-empty")
    if not isinstance(payload.get("round"), int) or isinstance(payload.get("round"), bool) or int(payload["round"]) < 0:
        errors.append("belief state round must be a non-negative integer")
    if not _is_sha256(payload.get("claims_sha256")):
        errors.append("belief state claims_sha256 must be a lowercase sha256")
    if not _is_sha256(payload.get("previous_state_sha256"), nullable=True):
        errors.append("belief state previous_state_sha256 must be null or a lowercase sha256")
    rows = payload.get("claims")
    if not isinstance(rows, list):
        return [*errors, "belief state claims must be a list"]
    minimum = 1 if fixture_mode else 5
    if not minimum <= len(rows) <= 10:
        errors.append("belief state claims must contain 5 to 10 records")
    by_id: dict[str, dict[str, Any]] = {}
    if isinstance(claims_payload, dict):
        if payload.get("claims_sha256") != canonical_sha256(claims_payload):
            errors.append("belief state claims_sha256 mismatch")
        source_rows = claims_payload.get("claims", [])
        if isinstance(source_rows, list):
            by_id = {
                str(row.get("claim_id")): row
                for row in source_rows
                if isinstance(row, dict)
            }
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            errors.append("belief state claim must be an object")
            continue
        claim_id = str(row.get("claim_id", ""))
        extra = _unexpected(row, STATE_CLAIM_FIELDS)
        if extra:
            errors.append(f"belief state claim {claim_id} has unexpected fields: {extra}")
        if not claim_id or claim_id in seen:
            errors.append(f"belief state duplicate or missing claim_id {claim_id}")
        seen.add(claim_id)
        for field in ("source_reliability", "task_applicability"):
            if not _probability(row.get(field)):
                errors.append(f"belief state {field} for {claim_id} must be finite and in [0, 1]")
        if not isinstance(row.get("update_count"), int) or isinstance(row.get("update_count"), bool) or int(row["update_count"]) < 0:
            errors.append(f"belief state update_count for {claim_id} must be non-negative")
        source = by_id.get(claim_id)
        if source is not None and row.get("source_reliability") != source.get("source_reliability"):
            errors.append(f"belief state rewrites source_reliability for {claim_id}")
    if by_id and seen != set(by_id):
        errors.append("belief state claim IDs do not match claims contract")
    return errors


def validate_belief_packet(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != PACKET_CONTRACT:
        return ["invalid task-belief packet contract"]
    errors: list[str] = []
    extra = _unexpected(payload, PACKET_FIELDS)
    if extra:
        errors.append(f"belief packet has unexpected fields: {extra}")
    if not _nonempty(payload.get("task_id")):
        errors.append("belief packet task_id must be non-empty")
    if not isinstance(payload.get("round"), int) or isinstance(payload.get("round"), bool) or int(payload["round"]) < 0:
        errors.append("belief packet round must be non-negative")
    if not _is_sha256(payload.get("state_sha256")):
        errors.append("belief packet state_sha256 must be a lowercase sha256")
    if not _is_sha256(payload.get("claims_sha256")):
        errors.append("belief packet claims_sha256 must be a lowercase sha256")
    if not isinstance(payload.get("control"), bool):
        errors.append("belief packet control must be boolean")
    maximum = payload.get("maximum_claims")
    rows = payload.get("claims")
    if not isinstance(maximum, int) or isinstance(maximum, bool) or not 0 <= maximum <= 5:
        errors.append("belief packet maximum_claims must be in [0, 5]")
    if not isinstance(rows, list):
        errors.append("belief packet claims must be a list")
    elif isinstance(maximum, int) and len(rows) > maximum:
        errors.append("belief packet exceeds maximum_claims")
    elif isinstance(rows, list):
        seen: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                errors.append("belief packet claim must be an object")
                continue
            claim_id = str(row.get("claim_id", ""))
            extra = _unexpected(row, PACKET_CLAIM_FIELDS)
            if extra:
                errors.append(f"belief packet claim {claim_id} has unexpected fields: {extra}")
            if not claim_id or claim_id in seen:
                errors.append(f"belief packet duplicate or missing claim_id {claim_id}")
            seen.add(claim_id)
            if row.get("category") not in {"supported", "uncertain", "contradicted"}:
                errors.append(f"belief packet claim {claim_id} has invalid category")
            if not _probability(row.get("task_applicability")):
                errors.append(f"belief packet claim {claim_id} applicability is invalid")
            for field in ("statement", "predicted_observation"):
                if not _nonempty(row.get(field)):
                    errors.append(f"belief packet claim {claim_id} {field} must be non-empty")
            if not _string_list(row.get("scope_conditions")):
                errors.append(
                    f"belief packet claim {claim_id} scope_conditions must be a non-empty string list"
                )
            if row.get("metric_direction") not in {"increase", "decrease"}:
                errors.append(
                    f"belief packet claim {claim_id} metric_direction must be increase or decrease"
                )
            locators = row.get("source_locators")
            if not isinstance(locators, list) or not locators:
                errors.append(f"belief packet claim {claim_id} source_locators must be non-empty")
            else:
                for locator in locators:
                    if not isinstance(locator, dict) or set(locator) != LOCATOR_FIELDS:
                        errors.append(
                            f"belief packet claim {claim_id} source locator has invalid fields"
                        )
                        continue
                    if not _safe_relative(locator.get("path")):
                        errors.append(
                            f"belief packet claim {claim_id} locator path must be safe and relative"
                        )
                    if not all(
                        _nonempty(locator.get(field))
                        for field in LOCATOR_FIELDS - {"path"}
                    ):
                        errors.append(
                            f"belief packet claim {claim_id} source locator fields must be non-empty"
                        )
            quality_fields = QUALITY_GATE_FIELDS & set(row)
            if quality_fields and quality_fields != QUALITY_GATE_FIELDS:
                errors.append(
                    f"belief packet claim {claim_id} quality gate fields must be complete"
                )
            elif quality_fields:
                if not _string_list(row.get("required_capabilities")):
                    errors.append(
                        f"belief packet claim {claim_id} required_capabilities must be a non-empty string list"
                    )
                if not _nonempty(row.get("intervention_dimension")):
                    errors.append(
                        f"belief packet claim {claim_id} intervention_dimension must be non-empty"
                    )
                if not _string_list(row.get("forbidden_edit_markers")):
                    errors.append(
                        f"belief packet claim {claim_id} forbidden_edit_markers must be non-empty"
                    )
        if payload.get("control") is True and rows:
            errors.append("control belief packet must not contain claims")
    return errors


def validate_hypothesis_registration(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != HYPOTHESIS_CONTRACT:
        return ["invalid hypothesis registration contract"]
    errors: list[str] = []
    extra = _unexpected(payload, HYPOTHESIS_FIELDS)
    if extra:
        errors.append(f"hypothesis registration has unexpected fields: {extra}")
    for field in ("task_id", "hypothesis_id", "statement", "family", "metric_key", "reference_kind", "isolation_reason"):
        if not _nonempty(payload.get(field)):
            errors.append(f"hypothesis {field} must be non-empty")
    if payload.get("origin") not in {"claim_linked", "native_unlinked"}:
        errors.append("hypothesis origin must be claim_linked or native_unlinked")
    if payload.get("origin") == "claim_linked" and not _nonempty(payload.get("primary_claim_id")):
        errors.append("claim_linked hypothesis requires primary_claim_id")
    if payload.get("origin") == "native_unlinked" and payload.get("primary_claim_id") is not None:
        errors.append("native_unlinked hypothesis primary_claim_id must be null")
    guard_fields = {"intervention_dimension", "forbidden_edit_markers"} & set(payload)
    if guard_fields and guard_fields != {
        "intervention_dimension",
        "forbidden_edit_markers",
    }:
        errors.append("hypothesis claim edit guard fields must be complete")
    elif guard_fields:
        if payload.get("origin") != "claim_linked":
            errors.append("native_unlinked hypothesis must not carry a claim edit guard")
        if not _nonempty(payload.get("intervention_dimension")):
            errors.append("hypothesis intervention_dimension must be non-empty")
        if not _string_list(payload.get("forbidden_edit_markers")):
            errors.append("hypothesis forbidden_edit_markers must be non-empty")
    if payload.get("predicted_direction") not in {"increase", "decrease"}:
        errors.append("hypothesis predicted_direction must be increase or decrease")
    for field in ("falsification_threshold", "normalization_scale"):
        if not _is_number(payload.get(field)) or float(payload.get(field, 0)) <= 0:
            errors.append(f"hypothesis {field} must be finite and positive")
    if not _string_list(payload.get("allowed_edit_surface")) or not all(_safe_relative(path) for path in payload.get("allowed_edit_surface", [])):
        errors.append("hypothesis allowed_edit_surface must contain safe relative paths")
    if not isinstance(payload.get("round"), int) or isinstance(payload.get("round"), bool) or int(payload["round"]) < 1:
        errors.append("hypothesis round must be a positive integer")
    return errors


def validate_belief_observation(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != OBSERVATION_CONTRACT:
        return ["invalid belief observation contract"]
    errors: list[str] = []
    extra = _unexpected(payload, OBSERVATION_FIELDS)
    if extra:
        errors.append(f"belief observation has unexpected fields: {extra}")
    for field in ("task_id", "hypothesis_id", "metric_key"):
        if not _nonempty(payload.get(field)):
            errors.append(f"observation {field} must be non-empty")
    if payload.get("metric_direction") not in {"increase", "decrease"}:
        errors.append("observation metric_direction must be increase or decrease")
    if payload.get("metric_revealed_during_audit") is not False:
        errors.append("observation attribution audit must be metric-blind")
    if not isinstance(payload.get("attributable"), bool):
        errors.append("observation attributable must be boolean")
    if payload.get("execution_status") not in {"ok", "failed"}:
        errors.append("observation execution_status must be ok or failed")
    for field in ("metric_before", "metric_after", "noise_threshold", "normalization_scale", "outcome_score"):
        if not _is_number(payload.get(field)):
            errors.append(f"observation {field} must be finite")
    if _is_number(payload.get("outcome_score")) and not -1 <= float(payload["outcome_score"]) <= 1:
        errors.append("observation outcome_score must be in [-1, 1]")
    for field in ("hypothesis_sha256", "attribution_audit_sha256", "evaluator_sha256"):
        if not _is_sha256(payload.get(field)):
            errors.append(f"observation {field} must be a lowercase sha256")
    return errors


def validate_belief_update(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != UPDATE_CONTRACT:
        return ["invalid belief update contract"]
    errors: list[str] = []
    extra = _unexpected(payload, UPDATE_FIELDS)
    if extra:
        errors.append(f"belief update has unexpected fields: {extra}")
    if not _nonempty(payload.get("task_id")):
        errors.append("belief update task_id must be non-empty")
    if payload.get("status") not in {"updated", "neutral", "not_updated"}:
        errors.append("belief update status is invalid")
    primary_claim_id = payload.get("primary_claim_id")
    if payload.get("status") in {"updated", "neutral"} and not _nonempty(primary_claim_id):
        errors.append("updated belief record requires primary_claim_id")
    if primary_claim_id is not None and not _nonempty(primary_claim_id):
        errors.append("belief update primary_claim_id must be null or non-empty")
    for field in ("previous_probability", "next_probability"):
        value = payload.get(field)
        if value is None and payload.get("status") == "not_updated" and primary_claim_id is None:
            continue
        if not _probability(value):
            errors.append(f"belief update {field} must be finite and in [0, 1]")
    if not _is_number(payload.get("outcome_score")) or not -1 <= float(payload.get("outcome_score", 2)) <= 1:
        errors.append("belief update outcome_score must be finite and in [-1, 1]")
    for field in ("previous_state_sha256", "hypothesis_sha256", "observation_sha256", "next_state_sha256"):
        if not _is_sha256(payload.get(field)):
            errors.append(f"belief update {field} must be a lowercase sha256")
    return errors
