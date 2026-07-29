#!/usr/bin/env python3
"""Contracts for task priors that condition an open hypothesis policy."""

from __future__ import annotations

from typing import Any


OPEN_PRIOR_POLICY_TRACE_CONTRACT = "egab.open_prior_policy_trace.v1"
OPEN_PRIOR_POLICY_TRACE_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "arm",
    "proposal_space",
    "prior_available",
    "prior_read",
    "decision",
    "claim_ids_used",
    "evidence_ids_used",
    "deviation_reason",
}
ALLOWED_ARMS = {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}
ALLOWED_DECISIONS = {
    "adopted",
    "modified",
    "merged",
    "deviated",
    "independent_route",
}
PRIOR_USING_DECISIONS = {"adopted", "modified", "merged"}


def _string_list(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == len(set(value))
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _packet_ids(packet: dict[str, Any]) -> tuple[set[str], set[str]]:
    claim_ids: set[str] = set()
    evidence_ids: set[str] = set()
    for claim in packet.get("claims", []):
        if not isinstance(claim, dict):
            continue
        claim_id = claim.get("claim_id")
        if isinstance(claim_id, str) and claim_id.strip():
            claim_ids.add(claim_id)
        for locator in claim.get("source_locators", []):
            if not isinstance(locator, dict):
                continue
            evidence_id = locator.get("evidence_id")
            if isinstance(evidence_id, str) and evidence_id.strip():
                evidence_ids.add(evidence_id)
    return claim_ids, evidence_ids


def validate_open_policy_trace(
    payload: object,
    *,
    packet: dict[str, Any],
    task_id: str,
    round_index: int,
    arm: str,
) -> list[str]:
    """Validate how an agent used startup beliefs without defining routes."""
    if not isinstance(payload, dict):
        return ["open prior policy trace must be an object"]
    errors: list[str] = []
    if set(payload) != OPEN_PRIOR_POLICY_TRACE_FIELDS:
        errors.append("invalid open prior policy trace fields")
    if payload.get("contract_version") != OPEN_PRIOR_POLICY_TRACE_CONTRACT:
        errors.append("invalid open prior policy trace contract")
    if payload.get("task_id") != task_id:
        errors.append("open prior policy trace task mismatch")
    if payload.get("round") != round_index:
        errors.append("open prior policy trace round mismatch")
    if arm not in ALLOWED_ARMS or payload.get("arm") != arm:
        errors.append("open prior policy trace arm mismatch")
    if payload.get("proposal_space") != "open":
        errors.append("proposal space must remain open")
    if not isinstance(payload.get("prior_available"), bool) or not isinstance(
        payload.get("prior_read"), bool
    ):
        errors.append("prior availability and read flags must be boolean")
    if payload.get("decision") not in ALLOWED_DECISIONS:
        errors.append("invalid open prior policy decision")
    if not _string_list(payload.get("claim_ids_used")) or not _string_list(
        payload.get("evidence_ids_used")
    ):
        errors.append("trace claim and evidence IDs must be unique string lists")
    reason = payload.get("deviation_reason")
    if reason is not None and (not isinstance(reason, str) or not reason.strip()):
        errors.append("deviation reason must be null or non-empty")

    control = packet.get("control") is True
    expected_available = not control
    if payload.get("prior_available") is not expected_available:
        errors.append("prior availability does not match the mounted packet")
    claim_ids, evidence_ids = _packet_ids(packet)
    used_claims = payload.get("claim_ids_used")
    used_evidence = payload.get("evidence_ids_used")
    if isinstance(used_claims, list) and not set(used_claims) <= claim_ids:
        errors.append("trace claim IDs must come from the mounted packet")
    if isinstance(used_evidence, list) and not set(used_evidence) <= evidence_ids:
        errors.append("trace evidence IDs must come from the mounted packet")

    if control:
        if (
            payload.get("prior_read") is not False
            or payload.get("decision") != "independent_route"
            or used_claims != []
            or used_evidence != []
        ):
            errors.append("control arm cannot read or use a prior")
    else:
        if payload.get("prior_read") is not True:
            errors.append("treatment arm must read the mounted prior")
        if payload.get("decision") in PRIOR_USING_DECISIONS and (
            not used_claims or not used_evidence
        ):
            errors.append("prior-using decisions require mounted claim and evidence IDs")
    return errors
