#!/usr/bin/env python3
"""Compile source-grounded mechanism claims into conservative task beliefs."""

from __future__ import annotations

import copy
import math
from pathlib import PurePosixPath
from typing import Any

from scripts.task_belief_contracts import (
    CLAIM_ROLES,
    CLAIMS_CONTRACT,
    STATE_CONTRACT,
    canonical_sha256,
    validate_belief_state,
    validate_claims_payload,
)
from scripts.task_prior_contracts import (
    evidence_snapshot_sha256,
    validate_evidence_snapshot,
    validate_task_contract,
)


CANDIDATE_CONTRACT = "egab.task_belief_candidate.v1"
CONFIDENCE_RELIABILITY = {"low": 0.4, "medium": 0.6, "high": 0.8}
CLAIM_CANDIDATE_FIELDS = {
    "claim_id",
    "claim_role",
    "statement",
    "scope_conditions",
    "predicted_observation",
    "metric_direction",
    "evidence_assessments",
    "required_capabilities",
    "intervention_dimension",
    "forbidden_edit_markers",
}
ASSESSMENT_FIELDS = {
    "evidence_id",
    "relevance",
    "scope_match",
    "directional_support",
}


def _bounded_number(value: object, lower: float, upper: float, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or not lower <= float(value) <= upper
    ):
        raise ValueError(f"{field} must be finite and in [{lower}, {upper}]")
    return float(value)


def _nonempty_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value.strip()


def _nonempty_strings(value: object, field: str) -> list[str]:
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"{field} must be a non-empty string list")
    return [str(item).strip() for item in value]


def _locator_text(locator: dict[str, object]) -> str:
    start = locator.get("character_start")
    end = locator.get("character_end")
    if isinstance(start, int) and isinstance(end, int):
        return f"characters {start}:{end}"
    page = locator.get("page")
    if isinstance(page, int):
        return f"page {page}"
    section = locator.get("section")
    if isinstance(section, str) and section.strip():
        return section.strip()
    artifact = locator.get("artifact")
    if isinstance(artifact, str) and artifact.strip():
        return artifact.strip()
    return "source record"


def _source_path(evidence: dict[str, object]) -> str:
    locator = evidence.get("locator")
    artifact = locator.get("artifact") if isinstance(locator, dict) else None
    if not isinstance(artifact, str) or not artifact.strip():
        artifact = "parsed.md"
    path = PurePosixPath(artifact)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe evidence artifact path for {evidence.get('evidence_id')}")
    return (PurePosixPath("sources") / str(evidence["source_id"]) / path).as_posix()


def _compile_claim(
    row: dict[str, object],
    evidence_by_id: dict[str, dict[str, object]],
    protected_edit_markers: set[str],
) -> dict[str, object]:
    if set(row) != CLAIM_CANDIDATE_FIELDS:
        raise ValueError("claim candidate fields do not match the contract")
    claim_id = _nonempty_string(row.get("claim_id"), "claim_id")
    claim_role = row.get("claim_role")
    if claim_role not in CLAIM_ROLES:
        raise ValueError(
            f"claim {claim_id} claim_role must be mechanism_prior or procedure_guardrail"
        )
    statement = _nonempty_string(row.get("statement"), f"claim {claim_id} statement")
    scopes = _nonempty_strings(row.get("scope_conditions"), f"claim {claim_id} scope_conditions")
    predicted = _nonempty_string(
        row.get("predicted_observation"), f"claim {claim_id} predicted_observation"
    )
    direction = row.get("metric_direction")
    if direction not in {"increase", "decrease"}:
        raise ValueError(f"claim {claim_id} metric_direction must be increase or decrease")
    required_capabilities = sorted(
        set(
            _nonempty_strings(
                row.get("required_capabilities"),
                f"claim {claim_id} required_capabilities",
            )
        )
    )
    intervention_dimension = _nonempty_string(
        row.get("intervention_dimension"),
        f"claim {claim_id} intervention_dimension",
    )
    forbidden_edit_markers = sorted(
        set(
            _nonempty_strings(
                row.get("forbidden_edit_markers"),
                f"claim {claim_id} forbidden_edit_markers",
            )
        )
    )
    unknown_markers = set(forbidden_edit_markers) - protected_edit_markers
    if unknown_markers:
        raise ValueError(
            f"claim {claim_id} uses undeclared forbidden edit markers: "
            + ", ".join(sorted(unknown_markers))
        )
    assessments = row.get("evidence_assessments")
    if not isinstance(assessments, list) or not assessments:
        raise ValueError(f"claim {claim_id} requires evidence_assessments")

    weight_sum = 0.0
    directional_sum = 0.0
    reliability_numerator = 0.0
    reliability_denominator = 0.0
    evidence_ids: list[str] = []
    locators: list[dict[str, object]] = []
    source_ids: set[str] = set()
    seen_pairs: set[tuple[str, str]] = set()
    for assessment in assessments:
        if not isinstance(assessment, dict) or set(assessment) != ASSESSMENT_FIELDS:
            raise ValueError(f"claim {claim_id} assessment fields do not match the contract")
        evidence_id = _nonempty_string(
            assessment.get("evidence_id"), f"claim {claim_id} evidence_id"
        )
        pair = (claim_id, evidence_id)
        if pair in seen_pairs:
            raise ValueError(f"duplicate claim-evidence pair {claim_id}/{evidence_id}")
        seen_pairs.add(pair)
        evidence = evidence_by_id.get(evidence_id)
        if evidence is None:
            raise ValueError(f"claim {claim_id} references unknown evidence {evidence_id}")
        confidence = str(evidence.get("confidence", ""))
        if confidence not in CONFIDENCE_RELIABILITY:
            raise ValueError(f"evidence {evidence_id} has unsupported confidence")
        reliability = CONFIDENCE_RELIABILITY[confidence]
        relevance = _bounded_number(
            assessment.get("relevance"), 0.0, 1.0, f"claim {claim_id} relevance"
        )
        scope_match = _bounded_number(
            assessment.get("scope_match"), 0.0, 1.0, f"claim {claim_id} scope_match"
        )
        support = _bounded_number(
            assessment.get("directional_support"),
            -1.0,
            1.0,
            f"claim {claim_id} directional_support",
        )
        applicability_weight = relevance * scope_match
        weight = applicability_weight * reliability
        weight_sum += weight
        directional_sum += weight * support
        reliability_numerator += applicability_weight * reliability
        reliability_denominator += applicability_weight
        evidence_ids.append(evidence_id)
        source_id = str(evidence["source_id"])
        source_ids.add(source_id)
        locator = evidence.get("locator")
        locator_object = locator if isinstance(locator, dict) else {}
        locators.append(
            {
                "source_id": source_id,
                "evidence_id": evidence_id,
                "path": _source_path(evidence),
                "locator": _locator_text(locator_object),
            }
        )

    claim_score = directional_sum / (1.0 + weight_sum)
    source_reliability = (
        reliability_numerator / reliability_denominator
        if reliability_denominator > 0.0
        else sum(CONFIDENCE_RELIABILITY[str(evidence_by_id[item]["confidence"])] for item in evidence_ids)
        / len(evidence_ids)
    )
    return {
        "claim_id": claim_id,
        "claim_role": claim_role,
        "statement": statement,
        "scope_conditions": scopes,
        "predicted_observation": predicted,
        "metric_direction": direction,
        "source_ids": sorted(source_ids),
        "evidence_ids": sorted(evidence_ids),
        "source_locators": sorted(locators, key=lambda item: (str(item["evidence_id"]), str(item["path"]))),
        "source_reliability": source_reliability,
        "evidence_weight_sum": weight_sum,
        "claim_score": claim_score,
        "required_capabilities": required_capabilities,
        "intervention_dimension": intervention_dimension,
        "forbidden_edit_markers": forbidden_edit_markers,
    }


def compile_task_beliefs(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
    *,
    kappa: float = 1.0,
    lower_prior: float = 0.25,
    upper_prior: float = 0.75,
    fixture_mode: bool = False,
) -> dict[str, object]:
    task_errors = validate_task_contract(task_contract)
    if task_errors:
        raise ValueError("; ".join(task_errors))
    task_id = task_contract.get("task_id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_contract.task_id must be non-empty for dynamic-task-belief")
    available_capabilities = _nonempty_strings(
        task_contract.get("available_capabilities"),
        "task_contract.available_capabilities",
    )
    protected_edit_markers = set(
        _nonempty_strings(
            task_contract.get("protected_edit_markers"),
            "task_contract.protected_edit_markers",
        )
    )
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    if candidate.get("contract_version") != CANDIDATE_CONTRACT:
        raise ValueError("invalid task-belief candidate contract")
    candidate_rows = candidate.get("claims")
    if not isinstance(candidate_rows, list) or not candidate_rows:
        raise ValueError("candidate claims must be a non-empty list")
    if not fixture_mode and not 5 <= len(candidate_rows) <= 10:
        raise ValueError("task-belief compiler requires 5 to 10 claims")
    if isinstance(kappa, bool) or not isinstance(kappa, (int, float)) or not math.isfinite(float(kappa)) or float(kappa) <= 0:
        raise ValueError("kappa must be finite and positive")
    if not 0 <= lower_prior <= 0.5 <= upper_prior <= 1 or lower_prior >= upper_prior:
        raise ValueError("prior bounds must satisfy 0 <= lower < 0.5 < upper <= 1")

    evidence_rows = evidence_snapshot["evidence"]
    assert isinstance(evidence_rows, list)
    evidence_by_id = {
        str(row["evidence_id"]): row
        for row in evidence_rows
        if isinstance(row, dict)
    }
    compiled = [
        _compile_claim(copy.deepcopy(row), evidence_by_id, protected_edit_markers)
        for row in candidate_rows
        if isinstance(row, dict)
    ]
    if len(compiled) != len(candidate_rows):
        raise ValueError("every candidate claim must be an object")
    ids = [str(row["claim_id"]) for row in compiled]
    if len(ids) != len(set(ids)):
        raise ValueError("candidate claim_id values must be unique")
    for row in compiled:
        raw = 1.0 / (1.0 + math.exp(-float(kappa) * float(row["claim_score"])))
        row["initial_task_applicability"] = min(upper_prior, max(lower_prior, raw))
    compiled.sort(key=lambda row: str(row["claim_id"]))
    result: dict[str, object] = {
        "contract_version": CLAIMS_CONTRACT,
        "task_id": task_id.strip(),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        "claim_count": len(compiled),
        "compiler": {
            "transform": "evidence_weighted_task_applicability",
            "kappa": float(kappa),
            "lower_prior": float(lower_prior),
            "upper_prior": float(upper_prior),
        },
        "available_capabilities": sorted(set(available_capabilities)),
        "claims": compiled,
    }
    errors = validate_claims_payload(result, fixture_mode=fixture_mode)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def initial_belief_state(claims: dict[str, object]) -> dict[str, object]:
    fixture_mode = isinstance(claims.get("claims"), list) and len(claims["claims"]) < 5
    errors = validate_claims_payload(claims, fixture_mode=fixture_mode)
    if errors:
        raise ValueError("; ".join(errors))
    rows = claims["claims"]
    assert isinstance(rows, list)
    state: dict[str, object] = {
        "contract_version": STATE_CONTRACT,
        "task_id": claims["task_id"],
        "round": 0,
        "claims_sha256": canonical_sha256(claims),
        "previous_state_sha256": None,
        "claims": [
            {
                "claim_id": row["claim_id"],
                "source_reliability": row["source_reliability"],
                "task_applicability": row["initial_task_applicability"],
                "update_count": 0,
            }
            for row in rows
            if isinstance(row, dict)
        ],
    }
    state_errors = validate_belief_state(state, claims, fixture_mode=fixture_mode)
    if state_errors:
        raise ValueError("; ".join(state_errors))
    return state
