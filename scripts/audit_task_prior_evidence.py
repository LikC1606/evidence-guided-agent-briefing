#!/usr/bin/env python3
"""Deterministically audit source-grounded task-prior evidence candidates."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from scripts.task_prior_contracts import EVIDENCE_CONTRACT, validate_evidence_snapshot


LEAKAGE_PATTERNS = (
    "current-run endpoint",
    "current run endpoint",
    "hidden evaluator",
    "no_prior outcome",
    "evidence_only outcome",
    "soft_prior outcome",
    "treatment result",
)


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hash_tree(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(
        (item for item in root.rglob("*") if item.is_file() and ".git" not in item.parts),
        key=lambda item: item.relative_to(root).as_posix(),
    ):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _artifact_hash(source_root: Path, record: dict[str, object]) -> str | None:
    artifact = str(record.get("artifact", ""))
    if not artifact:
        return None
    path = (source_root / artifact).resolve()
    try:
        path.relative_to(source_root.resolve())
    except ValueError:
        return None
    if path.is_file():
        return _hash_file(path)
    if path.is_dir():
        return _hash_tree(path)
    return None


def _stable_source_identity(record: dict[str, object]) -> dict[str, object]:
    fields = (
        "source_id",
        "status",
        "sha256",
        "artifact",
        "acquisition_kind",
        "commit_sha",
        "clone_mode",
        "excluded_paths",
    )
    return {key: record[key] for key in fields if key in record}


def _all_occurrences(text: str, quote: str) -> list[int]:
    offsets: list[int] = []
    start = 0
    while True:
        found = text.find(quote, start)
        if found < 0:
            return offsets
        offsets.append(found)
        start = found + max(1, len(quote))


def _page_ranges(text: str) -> dict[int, tuple[int, int]]:
    markers = list(re.finditer(r"<!--\s*page:\s*(\d+)\s*-->", text, flags=re.I))
    ranges: dict[int, tuple[int, int]] = {}
    for index, marker in enumerate(markers):
        page = int(marker.group(1))
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        ranges[page] = (marker.end(), end)
    return ranges


def _safe_artifact(source_root: Path, value: object) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = (source_root / value).resolve()
    try:
        path.relative_to(source_root.resolve())
    except ValueError:
        return None
    return path if path.is_file() else None


def _read_text_preserving_newlines(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def _violation(
    violations: list[dict[str, object]],
    code: str,
    *,
    evidence_id: str | None = None,
    source_id: str | None = None,
    detail: str = "",
) -> None:
    row: dict[str, object] = {"code": code}
    if evidence_id is not None:
        row["evidence_id"] = evidence_id
    if source_id is not None:
        row["source_id"] = source_id
    if detail:
        row["detail"] = detail
    violations.append(row)


def audit_evidence_candidates(
    task_prior_root: Path,
    candidates: list[dict[str, object]],
) -> tuple[dict[str, object], dict[str, object]]:
    violations: list[dict[str, object]] = []
    source_records: dict[str, dict[str, object]] = {}
    source_roots: dict[str, Path] = {}
    sources_root = task_prior_root / "sources"
    if sources_root.is_dir():
        for source_root in sorted(path for path in sources_root.iterdir() if path.is_dir()):
            source_path = source_root / "source.json"
            if not source_path.is_file():
                _violation(violations, "missing_source", source_id=source_root.name)
                continue
            try:
                record = json.loads(source_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                _violation(
                    violations,
                    "missing_source",
                    source_id=source_root.name,
                    detail=type(exc).__name__,
                )
                continue
            if not isinstance(record, dict):
                _violation(violations, "missing_source", source_id=source_root.name)
                continue
            source_id = str(record.get("source_id") or source_root.name)
            source_records[source_id] = record
            source_roots[source_id] = source_root
            if record.get("status") == "retained":
                actual_hash = _artifact_hash(source_root, record)
                if actual_hash is None:
                    _violation(violations, "missing_source", source_id=source_id)
                elif actual_hash != record.get("sha256"):
                    _violation(violations, "source_hash_mismatch", source_id=source_id)

    evidence_ids = [str(row.get("evidence_id", "")) for row in candidates]
    for duplicate in sorted({value for value in evidence_ids if value and evidence_ids.count(value) > 1}):
        _violation(violations, "duplicate_evidence_id", evidence_id=duplicate)

    normalized: list[dict[str, object]] = []
    for candidate in candidates:
        row = dict(candidate)
        evidence_id = str(row.get("evidence_id", ""))
        source_id = str(row.get("source_id", ""))
        source_record = source_records.get(source_id)
        if source_record is None:
            _violation(
                violations,
                "unresolved_source_id",
                evidence_id=evidence_id,
                source_id=source_id,
            )
            continue
        serialized = json.dumps(row, ensure_ascii=False, sort_keys=True).casefold()
        if any(marker in serialized for marker in LEAKAGE_PATTERNS):
            _violation(
                violations,
                "current_run_leakage_marker",
                evidence_id=evidence_id,
                source_id=source_id,
            )
        if not str(row.get("task_relation", "")).strip():
            _violation(violations, "missing_task_relation", evidence_id=evidence_id, source_id=source_id)
        if not str(row.get("route_implication", "")).strip():
            _violation(
                violations,
                "missing_route_implication",
                evidence_id=evidence_id,
                source_id=source_id,
            )
        if source_record.get("status") == "metadata_only" and row.get("confidence") == "high":
            _violation(
                violations,
                "metadata_only_high_confidence",
                evidence_id=evidence_id,
                source_id=source_id,
            )

        if row.get("evidence_kind") == "fact":
            quote = str(row.get("quote", ""))
            if not quote.strip():
                _violation(violations, "missing_quote", evidence_id=evidence_id, source_id=source_id)
                continue
            locator = row.get("locator")
            artifact_name = locator.get("artifact") if isinstance(locator, dict) else None
            source_root = source_roots[source_id]
            artifact_path = _safe_artifact(source_root, artifact_name)
            if artifact_path is None:
                _violation(violations, "missing_source", evidence_id=evidence_id, source_id=source_id)
                continue
            text = _read_text_preserving_newlines(artifact_path)
            occurrences = _all_occurrences(text, quote)
            if not occurrences:
                _violation(violations, "fabricated_quote", evidence_id=evidence_id, source_id=source_id)
                continue
            page = locator.get("page") if isinstance(locator, dict) else None
            if page is not None:
                page_range = _page_ranges(text).get(int(page)) if isinstance(page, int) else None
                if page_range is None:
                    _violation(
                        violations,
                        "locator_page_mismatch",
                        evidence_id=evidence_id,
                        source_id=source_id,
                    )
                    continue
                occurrences = [offset for offset in occurrences if page_range[0] <= offset < page_range[1]]
            if len(occurrences) != 1:
                _violation(
                    violations,
                    "locator_page_mismatch",
                    evidence_id=evidence_id,
                    source_id=source_id,
                    detail="quote occurrence is not unique for the declared locator",
                )
                continue
            start = occurrences[0]
            normalized_locator: dict[str, object] = {
                "artifact": str(artifact_name),
                "character_start": start,
                "character_end": start + len(quote),
            }
            if page is not None:
                normalized_locator["page"] = page
            row["locator"] = normalized_locator
        normalized.append(row)

    source_snapshot = [
        _stable_source_identity(source_records[source_id]) for source_id in sorted(source_records)
    ]
    snapshot = {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": source_snapshot,
        "evidence": normalized,
    }
    if not violations:
        contract_errors = validate_evidence_snapshot(snapshot)
        for error in contract_errors:
            _violation(violations, "invalid_evidence_contract", detail=error)
    if violations:
        snapshot["evidence"] = []
    violation_codes = list(dict.fromkeys(str(row["code"]) for row in violations))
    report: dict[str, Any] = {
        "contract_version": "egab.task_prior_evidence_audit.v1",
        "status": "failed" if violations else "ok",
        "violation_codes": violation_codes,
        "violations": violations,
        "source_count": len(source_snapshot),
        "candidate_count": len(candidates),
        "accepted_evidence_count": len(snapshot["evidence"]),
    }
    return report, snapshot
