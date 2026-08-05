#!/usr/bin/env python3
"""Validate and normalize Prior Compiler source selections."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import urlsplit


ACQUISITION_KINDS = {"paper", "repository", "page", "metadata_only"}
ALLOWED_URL_SCHEMES = {"http", "https", "file"}
SELECTION_AUDIT_CONTRACT = "egab.task_prior_source_selection_audit.v1"


def _safe_relative_path(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        return False
    path = PurePosixPath(normalized)
    return all(part not in {"", ".", ".."} for part in path.parts)


def _is_raw_content_url(value: object) -> bool:
    parsed = urlsplit(str(value))
    return parsed.netloc.casefold() in {
        "raw.githubusercontent.com",
        "raw.github.com",
    }


def normalize_selection(
    candidates: list[dict[str, object]],
    proposal: object,
    *,
    max_sources: int,
) -> list[dict[str, object]] | list[str]:
    errors: list[str] = []
    if max_sources < 1:
        return ["max_sources must be positive"]
    candidate_ids = [str(row.get("candidate_id", "")) for row in candidates]
    if any(not value for value in candidate_ids):
        errors.append("every candidate requires candidate_id")
    if len(candidate_ids) != len(set(candidate_ids)):
        errors.append("duplicate candidate_id")
    candidate_by_id = {
        str(row["candidate_id"]): row
        for row in candidates
        if isinstance(row.get("candidate_id"), str) and str(row["candidate_id"])
    }
    if not isinstance(proposal, dict) or not isinstance(proposal.get("selected"), list):
        return sorted({*errors, "proposal requires selected list"})
    selected = proposal["selected"]
    if len(selected) > max_sources:
        errors.append(f"selected source count exceeds max_sources: {len(selected)} > {max_sources}")
    rows = [row for row in selected if isinstance(row, dict)]
    if len(rows) != len(selected):
        errors.append("every selected source must be an object")

    source_ids = [str(row.get("source_id", "")) for row in rows]
    selected_candidate_ids = [str(row.get("candidate_id", "")) for row in rows]
    for source_id in sorted({value for value in source_ids if source_ids.count(value) > 1 and value}):
        errors.append(f"duplicate source_id: {source_id}")
    for candidate_id in sorted(
        {value for value in selected_candidate_ids if selected_candidate_ids.count(value) > 1 and value}
    ):
        errors.append(f"duplicate selected candidate_id: {candidate_id}")

    normalized: list[dict[str, object]] = []
    for row in rows:
        candidate_id = str(row.get("candidate_id", ""))
        source_id = str(row.get("source_id", ""))
        candidate = candidate_by_id.get(candidate_id)
        if candidate is None:
            errors.append(f"unknown candidate_id: {candidate_id}")
            continue
        if not source_id:
            errors.append(f"missing source_id for {candidate_id}")
        elif re.fullmatch(r"S[0-9]+", source_id) is None:
            errors.append(f"invalid source_id: {source_id}")
        acquisition_kind = row.get("acquisition_kind")
        if acquisition_kind not in ACQUISITION_KINDS:
            errors.append(f"invalid acquisition_kind for {source_id}: {acquisition_kind}")
        elif acquisition_kind == "repository" and _is_raw_content_url(candidate.get("url")):
            errors.append(
                f"repository acquisition cannot use raw content URL for {candidate_id}"
            )
        retain_reason = row.get("retain_reason")
        if not isinstance(retain_reason, str) or not retain_reason.strip():
            errors.append(f"missing retain_reason for {source_id}")
        include_paths = row.get("include_paths")
        if not isinstance(include_paths, list):
            errors.append(f"include_paths must be a list for {source_id}")
            include_paths = []
        elif acquisition_kind != "repository":
            include_paths = []
        else:
            for include_path in include_paths:
                if not _safe_relative_path(include_path):
                    errors.append(f"invalid include_path for {source_id}: {include_path}")
        scheme = urlsplit(str(candidate.get("url", ""))).scheme.lower()
        if scheme not in ALLOWED_URL_SCHEMES:
            errors.append(f"unsupported URL scheme for {candidate_id}: {scheme}")
        pdf_url = str(candidate.get("pdf_url", ""))
        if pdf_url:
            pdf_scheme = urlsplit(pdf_url).scheme.lower()
            if pdf_scheme not in ALLOWED_URL_SCHEMES:
                errors.append(f"unsupported PDF URL scheme for {candidate_id}: {pdf_scheme}")
        normalized.append(
            {
                **candidate,
                "candidate_id": candidate_id,
                "source_id": source_id,
                "acquisition_kind": acquisition_kind,
                "retain_reason": str(retain_reason or "").strip(),
                "include_paths": list(include_paths),
            }
        )
    if errors:
        return sorted(set(errors))
    return normalized


def audit_selection_decisions(
    candidates: list[dict[str, object]],
    proposal: object,
    normalized_selected: list[dict[str, object]],
) -> dict[str, object]:
    """Require an attributable retain/reject decision for every screened candidate."""
    candidate_ids = [str(row.get("candidate_id") or "") for row in candidates]
    if any(not value for value in candidate_ids) or len(candidate_ids) != len(
        set(candidate_ids)
    ):
        raise ValueError("selection audit requires unique candidate IDs")
    proposal_rows = (
        proposal.get("selected", []) if isinstance(proposal, dict) else []
    )
    proposal_selected_ids = {
        str(row.get("candidate_id") or "")
        for row in proposal_rows
        if isinstance(row, dict)
    }
    raw_decisions = proposal.get("decisions") if isinstance(proposal, dict) else None
    decisions = raw_decisions if isinstance(raw_decisions, list) else []
    by_candidate: dict[str, dict[str, object]] = {}
    findings: list[str] = []
    if not isinstance(raw_decisions, list):
        findings.append("candidate_decisions_missing")
    for row in decisions:
        if not isinstance(row, dict):
            findings.append("candidate_decision_is_not_an_object")
            continue
        candidate_id = str(row.get("candidate_id") or "")
        decision = row.get("decision")
        reason = row.get("reason")
        if candidate_id not in candidate_ids:
            findings.append(f"unknown_candidate_decision:{candidate_id or '<missing>'}")
            continue
        if candidate_id in by_candidate:
            findings.append(f"duplicate_candidate_decision:{candidate_id}")
            continue
        if decision not in {"retain", "reject"}:
            findings.append(f"invalid_candidate_decision:{candidate_id}")
            continue
        if not isinstance(reason, str) or not reason.strip():
            findings.append(f"missing_candidate_decision_reason:{candidate_id}")
            continue
        by_candidate[candidate_id] = {
            "candidate_id": candidate_id,
            "decision": decision,
            "reason": reason.strip(),
        }
    missing = sorted(set(candidate_ids) - set(by_candidate))
    if missing:
        findings.append("candidate_decision_coverage_incomplete")
    retained_decision_ids = {
        candidate_id
        for candidate_id, row in by_candidate.items()
        if row["decision"] == "retain"
    }
    if by_candidate and retained_decision_ids != proposal_selected_ids:
        findings.append("candidate_decisions_do_not_match_selected_list")
    return {
        "contract_version": SELECTION_AUDIT_CONTRACT,
        "status": "complete" if not findings else "incomplete",
        "candidate_count": len(candidate_ids),
        "decision_count": len(by_candidate),
        "selected_candidate_ids": sorted(
            str(row.get("candidate_id")) for row in normalized_selected
        ),
        "proposal_selected_candidate_ids": sorted(proposal_selected_ids),
        "missing_candidate_ids": missing,
        "findings": list(dict.fromkeys(findings)),
        "decisions": [by_candidate[value] for value in candidate_ids if value in by_candidate],
    }
