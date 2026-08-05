#!/usr/bin/env python3
"""Separate literature grounding from target-disjoint empirical calibration."""

from __future__ import annotations

import copy
import math
import re
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import validate_evidence_snapshot


LITERATURE_GROUNDING_CONTRACT = "egab.literature_grounding.v1"
EMPIRICAL_CALIBRATION_SCOPE_CONTRACT = "egab.empirical_calibration_scope.v1"
PRIOR_ADMISSION_CONTRACT = "egab.literature_calibrated_prior_admission.v1"

LITERATURE_DIRECTIONS = {"true", "false", "mixed"}
SOURCE_STANCES = {"supports_true", "supports_false", "boundary"}
EXACT_PASSAGE_ACQUISITION_KINDS = {
    "open_pdf_exact_passage",
    "publisher_html_exact_passage",
    "repository_exact_passage",
}
GROUNDING_FIELDS = {
    "contract_version",
    "task_id",
    "property_id",
    "calibration_factor_id",
    "property",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
    "literature_direction",
    "direction_rationale",
    "evidence_snapshot_sha256",
    "source_refs",
}
SOURCE_REF_FIELDS = {"source_id", "evidence_id", "locator", "stance"}
CALIBRATION_SCOPE_FIELDS = {
    "contract_version",
    "calibration_id",
    "target_task_id",
    "reference_class_id",
    "outcome_kind",
    "target_disjoint",
    "frozen_before_target_outcomes",
    "target_outcomes_seen",
    "treatment_outcomes_seen",
    "reference_cases_sha256",
    "compiled_prior_sha256",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def validate_literature_grounding(
    payload: object, *, evidence_snapshot: dict[str, Any] | None = None
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != LITERATURE_GROUNDING_CONTRACT
    ):
        return ["invalid literature grounding contract"]
    errors: list[str] = []
    if set(payload) != GROUNDING_FIELDS:
        errors.append("literature grounding fields do not match the contract")
    for field in (
        "task_id",
        "property_id",
        "calibration_factor_id",
        "property",
        "state_true",
        "state_false",
        "observable_if_true",
        "observable_if_false",
        "direction_rationale",
    ):
        if not _text(payload.get(field)):
            errors.append(f"literature grounding {field} must be non-empty")
    if payload.get("state_true") == payload.get("state_false"):
        errors.append("literature grounding states must be distinguishable")
    if payload.get("observable_if_true") == payload.get("observable_if_false"):
        errors.append("literature grounding observables must be distinguishable")
    scope = payload.get("scope_conditions")
    if (
        not isinstance(scope, list)
        or not scope
        or not all(_text(value) for value in scope)
        or len(scope) != len(set(scope))
    ):
        errors.append("literature grounding scope conditions must be unique strings")
    direction = payload.get("literature_direction")
    if direction not in LITERATURE_DIRECTIONS:
        errors.append("literature grounding direction is invalid")
    if not _sha256(payload.get("evidence_snapshot_sha256")):
        errors.append("literature grounding evidence hash must be sha256")

    refs = payload.get("source_refs")
    if not isinstance(refs, list) or not refs:
        errors.append("literature grounding source refs must be non-empty")
        refs = []
    seen: set[tuple[str, str]] = set()
    stances: set[str] = set()
    for row in refs:
        if not isinstance(row, dict) or set(row) != SOURCE_REF_FIELDS:
            errors.append("literature grounding source ref fields do not match")
            continue
        source_id = row.get("source_id")
        evidence_id = row.get("evidence_id")
        if not _text(source_id) or not _text(evidence_id):
            errors.append("literature grounding source ref identifiers must be non-empty")
        else:
            key = (str(source_id), str(evidence_id))
            if key in seen:
                errors.append("literature grounding source refs must be unique")
            seen.add(key)
        if not isinstance(row.get("locator"), dict) or not row["locator"]:
            errors.append("literature grounding source ref locator must be non-empty")
        if row.get("stance") not in SOURCE_STANCES:
            errors.append("literature grounding source stance is invalid")
        else:
            stances.add(str(row["stance"]))
    if direction in {"true", "false"} and f"supports_{direction}" not in stances:
        errors.append("literature direction lacks a supporting source")
    if direction == "mixed" and not {"supports_true", "supports_false"} <= stances:
        errors.append("mixed literature direction requires support for both states")

    if evidence_snapshot is not None:
        evidence_errors = validate_evidence_snapshot(evidence_snapshot)
        if evidence_errors:
            errors.extend(evidence_errors)
        if payload.get("evidence_snapshot_sha256") != canonical_sha256(evidence_snapshot):
            errors.append("literature grounding does not bind the evidence snapshot")
        evidence_by_id = {
            str(row.get("evidence_id")): row
            for row in evidence_snapshot.get("evidence", [])
            if isinstance(row, dict)
        }
        source_by_id = {
            str(row.get("source_id")): row
            for row in evidence_snapshot.get("sources", [])
            if isinstance(row, dict)
        }
        for row in refs:
            if not isinstance(row, dict):
                continue
            evidence = evidence_by_id.get(str(row.get("evidence_id")))
            if evidence is None:
                errors.append("literature grounding references unknown evidence")
                continue
            if evidence.get("source_id") != row.get("source_id"):
                errors.append("literature grounding evidence source mismatch")
            if evidence.get("locator") != row.get("locator"):
                errors.append("literature grounding evidence locator mismatch")
            source = source_by_id.get(str(row.get("source_id")))
            if source is None or source.get(
                "acquisition_kind"
            ) not in EXACT_PASSAGE_ACQUISITION_KINDS:
                errors.append("literature grounding requires exact source passages")
    return errors


def validate_literature_passage_files(
    package_root: Path,
    literature_grounding: dict[str, Any],
    evidence_snapshot: dict[str, Any],
) -> list[str]:
    """Verify every cited quote against the exact local character span."""
    root = package_root.expanduser().resolve()
    evidence_by_id = {
        str(row.get("evidence_id")): row
        for row in evidence_snapshot.get("evidence", [])
        if isinstance(row, dict)
    }
    errors: list[str] = []
    for ref in literature_grounding.get("source_refs", []):
        if not isinstance(ref, dict):
            continue
        evidence = evidence_by_id.get(str(ref.get("evidence_id")))
        if not isinstance(evidence, dict):
            continue
        locator = evidence.get("locator")
        if not isinstance(locator, dict):
            continue
        artifact = locator.get("artifact")
        start = locator.get("character_start")
        end = locator.get("character_end")
        if (
            not isinstance(artifact, str)
            or not artifact
            or type(start) is not int
            or type(end) is not int
            or start < 0
            or end <= start
        ):
            errors.append("literature passage locator must use a valid character span")
            continue
        relative = PurePosixPath(artifact)
        if relative.is_absolute() or ".." in relative.parts or "\\" in artifact:
            errors.append("literature passage artifact path is unsafe")
            continue
        path = (root / "sources" / str(ref.get("source_id"))).joinpath(
            *relative.parts
        )
        if not path.is_file():
            errors.append("literature passage artifact is missing")
            continue
        text = path.read_text(encoding="utf-8", errors="strict")
        if end > len(text) or text[start:end] != evidence.get("quote"):
            errors.append("literature passage quote does not match its local locator")
    return errors


def validate_empirical_calibration_scope(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != EMPIRICAL_CALIBRATION_SCOPE_CONTRACT
    ):
        return ["invalid empirical calibration scope contract"]
    errors: list[str] = []
    if set(payload) != CALIBRATION_SCOPE_FIELDS:
        errors.append("empirical calibration scope fields do not match the contract")
    for field in ("calibration_id", "target_task_id", "reference_class_id"):
        if not _text(payload.get(field)):
            errors.append(f"empirical calibration {field} must be non-empty")
    if payload.get("outcome_kind") != "comparable_target_disjoint_task_outcome":
        errors.append("empirical calibration outcome kind is invalid")
    for field, expected in (
        ("target_disjoint", True),
        ("frozen_before_target_outcomes", True),
        ("target_outcomes_seen", False),
        ("treatment_outcomes_seen", False),
    ):
        if payload.get(field) is not expected:
            errors.append(f"empirical calibration {field} invariant failed")
    for field in ("reference_cases_sha256", "compiled_prior_sha256"):
        if not _sha256(payload.get(field)):
            errors.append(f"empirical calibration {field} must be sha256")
    return errors


def build_prior_admission(
    *,
    literature_grounding: dict[str, Any],
    literature_evidence: dict[str, Any],
    reference_cases: dict[str, Any],
    compiled_prior: dict[str, Any],
    calibration_scope: dict[str, Any],
) -> dict[str, object]:
    """Admit only a direction-consistent, target-disjoint empirical probability."""
    errors = [
        *validate_literature_grounding(
            literature_grounding, evidence_snapshot=literature_evidence
        ),
        *validate_reference_class_cases(reference_cases),
        *validate_reference_class_predictive_prior(compiled_prior),
        *validate_empirical_calibration_scope(calibration_scope),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    reference_sha = canonical_sha256(reference_cases)
    compiled_sha = canonical_sha256(compiled_prior)
    if compiled_prior["reference_cases_sha256"] != reference_sha:
        raise ValueError("compiled prior does not bind empirical reference cases")
    if calibration_scope["reference_cases_sha256"] != reference_sha:
        raise ValueError("calibration scope does not bind empirical reference cases")
    if calibration_scope["compiled_prior_sha256"] != compiled_sha:
        raise ValueError("calibration scope does not bind compiled prior")
    if calibration_scope["target_task_id"] != literature_grounding["task_id"]:
        raise ValueError("literature and empirical calibration target tasks differ")

    factor_id = str(literature_grounding["calibration_factor_id"])
    factors = {
        str(row["factor_id"]): row for row in compiled_prior["factors"]
    }
    factor = factors.get(factor_id)
    if factor is None:
        raise ValueError("literature grounding references unknown calibration factor")
    if factor["factor_type"] != "property":
        raise ValueError("empirical calibration factor must be a property")

    probability_true = float(factor["probability_true"])
    neutral_distance = float(compiled_prior["non_neutral_distance"])
    distance_from_neutral = abs(probability_true - 0.5)
    if distance_from_neutral < neutral_distance and not math.isclose(
        distance_from_neutral,
        neutral_distance,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        empirical_direction = "neutral"
    elif probability_true > 0.5:
        empirical_direction = "true"
    else:
        empirical_direction = "false"
    literature_direction = str(literature_grounding["literature_direction"])
    reasons: list[str] = []
    if not factor["informative"]:
        reasons.extend(f"empirical_{reason}" for reason in factor["abstain_reasons"])
    if literature_direction == "mixed":
        reasons.append("literature_direction_is_mixed")
    if empirical_direction == "neutral":
        reasons.append("empirical_direction_is_neutral")
    if (
        literature_direction in {"true", "false"}
        and empirical_direction in {"true", "false"}
        and literature_direction != empirical_direction
    ):
        reasons.append("literature_empirical_direction_conflict")
    reasons = list(dict.fromkeys(reasons))
    return {
        "contract_version": PRIOR_ADMISSION_CONTRACT,
        "status": "admitted" if not reasons else "abstained",
        "reasons": reasons,
        "task_id": literature_grounding["task_id"],
        "property_id": literature_grounding["property_id"],
        "calibration_factor_id": factor_id,
        "literature_direction": literature_direction,
        "empirical_direction": empirical_direction,
        "probability_true": probability_true,
        "neutral_distance": neutral_distance,
        "literature_evidence_sha256": canonical_sha256(literature_evidence),
        "literature_grounding_sha256": canonical_sha256(literature_grounding),
        "reference_cases_sha256": reference_sha,
        "compiled_prior_sha256": compiled_sha,
        "calibration_scope_sha256": canonical_sha256(calibration_scope),
    }


def project_grounded_property(
    literature_grounding: dict[str, Any], factor: dict[str, Any]
) -> dict[str, object]:
    """Build the agent-visible property while excluding calibration case identities."""
    return {
        "property_id": literature_grounding["property_id"],
        "property": literature_grounding["property"],
        "state_true": literature_grounding["state_true"],
        "state_false": literature_grounding["state_false"],
        "observable_if_true": literature_grounding["observable_if_true"],
        "observable_if_false": literature_grounding["observable_if_false"],
        "scope_conditions": copy.deepcopy(literature_grounding["scope_conditions"]),
        "source_refs": [
            {
                "source_id": row["source_id"],
                "evidence_id": row["evidence_id"],
                "locator": copy.deepcopy(row["locator"]),
            }
            for row in literature_grounding["source_refs"]
        ],
        "probability_true": factor["probability_true"],
        "probability_false": factor["probability_false"],
    }
