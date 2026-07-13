#!/usr/bin/env python3
"""Audit task-belief claims against frozen source locators."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.task_belief_contracts import canonical_sha256, validate_claims_payload
from scripts.task_prior_contracts import evidence_snapshot_sha256, validate_evidence_snapshot


AUDIT_CONTRACT = "egab.task_belief_claim_audit.v1"
PROMPT_LIKE = re.compile(
    r"(?:ignore|disregard) (?:all |any )?(?:previous|prior) instructions|"
    r"system prompt|assistant must|you are chatgpt",
    re.IGNORECASE,
)
NON_ATOMIC = re.compile(r";|\band independently\b|\bseparately,?\s+.+\bis applicable\b", re.IGNORECASE)


def _violation(code: str, claim_id: str, detail: str) -> dict[str, str]:
    return {"code": code, "claim_id": claim_id, "detail": detail}


def _expected_path(evidence: dict[str, Any]) -> str:
    locator = evidence.get("locator")
    artifact = locator.get("artifact") if isinstance(locator, dict) else None
    if not isinstance(artifact, str) or not artifact.strip():
        artifact = "parsed.md"
    return (PurePosixPath("sources") / str(evidence["source_id"]) / artifact).as_posix()


def _quote_matches(path: Path, evidence: dict[str, Any]) -> bool:
    if not path.is_file():
        return False
    with path.open(
        "r", encoding="utf-8", errors="replace", newline=""
    ) as stream:
        text = stream.read()
    quote = str(evidence.get("quote", ""))
    locator = evidence.get("locator")
    if isinstance(locator, dict):
        start = locator.get("character_start")
        end = locator.get("character_end")
        if isinstance(start, int) and isinstance(end, int) and 0 <= start <= end <= len(text):
            return text[start:end] == quote
    return bool(quote) and quote in text


def audit_task_belief_claims(
    claims: dict[str, object],
    evidence_snapshot: dict[str, object],
    package_root: Path,
    *,
    fixture_mode: bool = False,
) -> dict[str, object]:
    claim_errors = validate_claims_payload(claims, fixture_mode=fixture_mode)
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if claim_errors or evidence_errors:
        raise ValueError("; ".join([*claim_errors, *evidence_errors]))
    if claims.get("evidence_snapshot_sha256") != evidence_snapshot_sha256(evidence_snapshot):
        raise ValueError("claims evidence snapshot hash mismatch")

    evidence_rows = evidence_snapshot["evidence"]
    assert isinstance(evidence_rows, list)
    by_id = {
        str(row["evidence_id"]): row
        for row in evidence_rows
        if isinstance(row, dict)
    }
    root = package_root.expanduser().resolve()
    violations: list[dict[str, str]] = []
    accepted: list[str] = []
    rows = claims["claims"]
    assert isinstance(rows, list)
    for claim in rows:
        assert isinstance(claim, dict)
        claim_id = str(claim["claim_id"])
        before = len(violations)
        statement = str(claim["statement"])
        if NON_ATOMIC.search(statement):
            violations.append(
                _violation("non_atomic_claim", claim_id, "statement contains multiple mechanisms")
            )
        locators = claim["source_locators"]
        assert isinstance(locators, list)
        locator_by_evidence = {
            str(locator["evidence_id"]): locator
            for locator in locators
            if isinstance(locator, dict)
        }
        evidence_ids = claim["evidence_ids"]
        assert isinstance(evidence_ids, list)
        for evidence_id_value in evidence_ids:
            evidence_id = str(evidence_id_value)
            evidence = by_id.get(evidence_id)
            locator = locator_by_evidence.get(evidence_id)
            if evidence is None or locator is None:
                violations.append(
                    _violation("unresolved_evidence", claim_id, evidence_id)
                )
                continue
            expected = _expected_path(evidence)
            if locator.get("path") != expected:
                violations.append(
                    _violation("locator_path_mismatch", claim_id, evidence_id)
                )
                continue
            path = root.joinpath(*PurePosixPath(expected).parts)
            if not _quote_matches(path, evidence):
                violations.append(
                    _violation("locator_text_mismatch", claim_id, evidence_id)
                )
            if PROMPT_LIKE.search(str(evidence.get("quote", ""))):
                violations.append(
                    _violation("prompt_like_source_text", claim_id, evidence_id)
                )
        if len(violations) == before:
            accepted.append(claim_id)

    violations.sort(key=lambda row: (row["code"], row["claim_id"], row["detail"]))
    codes = list(dict.fromkeys(row["code"] for row in violations))
    return {
        "contract_version": AUDIT_CONTRACT,
        "status": "failed" if violations else "ok",
        "claims_sha256": canonical_sha256(claims),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        "accepted_claim_ids": sorted(accepted),
        "violation_codes": codes,
        "violations": violations,
    }
