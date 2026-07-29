#!/usr/bin/env python3
"""Validate and normalize Prior Compiler source selections."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import urlsplit


ACQUISITION_KINDS = {"paper", "repository", "page", "metadata_only"}
ALLOWED_URL_SCHEMES = {"http", "https", "file"}


def _safe_relative_path(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        return False
    path = PurePosixPath(normalized)
    return all(part not in {"", ".", ".."} for part in path.parts)


def _normalized_title(candidate: dict[str, object]) -> str:
    return re.sub(r"\W+", " ", str(candidate.get("title", "")).casefold()).strip()


def _is_arxiv_full_text(candidate: dict[str, object]) -> bool:
    parsed = urlsplit(str(candidate.get("pdf_url", "")))
    return parsed.netloc.casefold().endswith("arxiv.org") and parsed.path.startswith("/pdf/")


def _is_raw_content_url(value: object) -> bool:
    parsed = urlsplit(str(value))
    return parsed.netloc.casefold() in {
        "raw.githubusercontent.com",
        "raw.github.com",
    }


def _prefer_arxiv_duplicate(
    candidate: dict[str, object],
    candidates: list[dict[str, object]],
    selected_candidate_ids: set[str],
) -> dict[str, object]:
    if _is_arxiv_full_text(candidate):
        return candidate
    title = _normalized_title(candidate)
    if not title:
        return candidate
    alternatives = [
        row
        for row in candidates
        if _normalized_title(row) == title
        and _is_arxiv_full_text(row)
        and str(row.get("candidate_id", "")) not in selected_candidate_ids
    ]
    return min(alternatives, key=lambda row: str(row.get("candidate_id", "")), default=candidate)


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
    selected_candidate_id_set = set(selected_candidate_ids)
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
        elif acquisition_kind == "paper":
            candidate = _prefer_arxiv_duplicate(
                candidate, candidates, selected_candidate_id_set
            )
            candidate_id = str(candidate.get("candidate_id", candidate_id))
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
