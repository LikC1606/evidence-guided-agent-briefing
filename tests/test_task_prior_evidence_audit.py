import hashlib
import json
from pathlib import Path

import pytest

from scripts.audit_task_prior_evidence import audit_evidence_candidates


def write_source(
    root: Path,
    source_id: str,
    *,
    text: str | None,
    status: str = "retained",
    declared_hash: str | None = None,
) -> Path:
    source = root / "sources" / source_id
    source.mkdir(parents=True)
    artifact = ""
    digest = ""
    if text is not None:
        artifact = "parsed.md"
        (source / artifact).write_text(text, encoding="utf-8")
        digest = hashlib.sha256((source / artifact).read_bytes()).hexdigest()
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": source_id,
                "status": status,
                "artifact": artifact,
                "sha256": declared_hash if declared_hash is not None else digest,
            }
        ),
        encoding="utf-8",
    )
    return source


def evidence_candidate(
    evidence_id: str,
    source_id: str,
    quote: str,
    *,
    page: int | None = None,
    confidence: str = "high",
    kind: str = "fact",
) -> dict[str, object]:
    locator: dict[str, object] = {"artifact": "parsed.md"}
    if page is not None:
        locator["page"] = page
    return {
        "evidence_id": evidence_id,
        "source_id": source_id,
        "evidence_kind": kind,
        "claim": "A grounded claim",
        "quote": quote,
        "locator": locator,
        "task_relation": "Direct task relation",
        "route_implication": "Test one bounded route",
        "limitations": [],
        "confidence": confidence,
        "review_status": "accepted",
    }


def test_audit_recomputes_exact_quote_offsets(tmp_path: Path) -> None:
    text = "<!-- page: 1 -->\nBackground.\n<!-- page: 2 -->\nExact source sentence.\n"
    write_source(tmp_path, "S001", text=text)
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.", page=2)
    candidate["locator"] = {
        **candidate["locator"],
        "character_start": 999,
        "character_end": 1000,
    }

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    locator = snapshot["evidence"][0]["locator"]
    artifact_text = (tmp_path / "sources" / "S001" / "parsed.md").read_bytes().decode("utf-8")
    assert artifact_text[locator["character_start"] : locator["character_end"]] == (
        "Exact source sentence."
    )
    assert locator["page"] == 2


def test_audit_canonicalizes_matching_source_prefix_and_line_hint(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["locator"] = {"artifact": "S001/parsed.md:12"}

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["locator"]["artifact"] == "parsed.md"


def test_audit_canonicalizes_numeric_confidence_to_schema_enum(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["confidence"] = 0.73

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["confidence"] == "medium"
    assert report["canonicalization_count"] == 1


@pytest.mark.parametrize(
    "alias",
    [
        "benchmark_observation",
        "counterevidence",
        "failure_signature",
        "implementation",
        "mechanism",
        "scholarly",
        "scientific_observation",
        "validation",
    ],
)
def test_audit_canonicalizes_explicit_workspace_compiler_aliases(
    tmp_path: Path, alias: str
) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["evidence_kind"] = alias
    candidate["review_status"] = "verified"
    candidate["limitations"] = "One bounded limitation."

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert report["canonicalization_count"] == 3
    assert snapshot["evidence"][0]["evidence_kind"] == "fact"
    assert snapshot["evidence"][0]["review_status"] == "accepted"
    assert snapshot["evidence"][0]["limitations"] == ["One bounded limitation."]


def test_audit_canonicalizes_sources_root_prefix(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["locator"] = {"artifact": "sources/S001/parsed.md"}

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["locator"]["artifact"] == "parsed.md"


def test_audit_rejects_mismatched_source_prefix(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["locator"] = {"artifact": "S002/parsed.md:12"}

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "failed"
    assert report["violation_codes"] == ["undeclared_evidence_artifact"]
    assert snapshot["evidence"] == []


def test_page_locator_disambiguates_repeated_quote(tmp_path: Path) -> None:
    text = "<!-- page: 1 -->\nRepeated sentence.\n<!-- page: 2 -->\nRepeated sentence.\n"
    write_source(tmp_path, "S001", text=text)

    report, snapshot = audit_evidence_candidates(
        tmp_path,
        [evidence_candidate("E-001", "S001", "Repeated sentence.", page=2)],
    )

    assert report["status"] == "ok"
    locator = snapshot["evidence"][0]["locator"]
    artifact_text = (tmp_path / "sources" / "S001" / "parsed.md").read_bytes().decode("utf-8")
    assert locator["character_start"] == artifact_text.rfind("Repeated sentence.")


def test_audit_preserves_crlf_for_multiline_exact_quotes(tmp_path: Path) -> None:
    source = tmp_path / "sources" / "S001"
    source.mkdir(parents=True)
    content = b"First source line.\r\nSecond source line.\r\n"
    (source / "parsed.md").write_bytes(content)
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "artifact": "parsed.md",
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    candidate = evidence_candidate(
        "E-001", "S001", "First source line.\r\nSecond source line."
    )

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["quote"] == candidate["quote"]


def test_audit_restores_crlf_when_compiler_returns_lf(tmp_path: Path) -> None:
    source = tmp_path / "sources" / "S001"
    source.mkdir(parents=True)
    content = b"First source line.\r\nSecond source line.\r\n"
    (source / "parsed.md").write_bytes(content)
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "artifact": "parsed.md",
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    candidate = evidence_candidate(
        "E-001", "S001", "First source line.\nSecond source line."
    )

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["quote"] == (
        "First source line.\r\nSecond source line."
    )


def test_audit_restores_pdf_parser_trailing_space_at_line_breaks(
    tmp_path: Path,
) -> None:
    source = tmp_path / "sources" / "S001"
    source.mkdir(parents=True)
    content = b"First source line. \r\nSecond source line.\r\n"
    (source / "parsed.md").write_bytes(content)
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "artifact": "parsed.md",
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    candidate = evidence_candidate(
        "E-001", "S001", "First source line.\nSecond source line."
    )

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "ok"
    assert snapshot["evidence"][0]["quote"] == (
        "First source line. \r\nSecond source line."
    )


def test_audit_rejects_fabricated_inference_and_non_retained_source(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Only real text.\n")
    write_source(tmp_path, "S002", text=None, status="metadata_only")
    fabricated = evidence_candidate(
        "E-001", "S001", "Text that is not present", kind="inference"
    )
    metadata = evidence_candidate(
        "E-002", "S002", "", confidence="high", kind="inference"
    )
    metadata["locator"] = {"artifact": "source.json"}
    metadata["limitations"] = ["Full text unavailable"]

    report, snapshot = audit_evidence_candidates(tmp_path, [fabricated, metadata])

    assert report["status"] == "failed"
    assert set(report["violation_codes"]) == {
        "fabricated_quote",
        "non_retained_source",
    }
    assert snapshot["evidence"] == []


def test_audit_rejects_source_record_as_evidence_text(tmp_path: Path) -> None:
    source = write_source(tmp_path, "S001", text="Exact source sentence.\n")
    source_record = (source / "source.json").read_text(encoding="utf-8")
    candidate = evidence_candidate(
        "E-001", "S001", source_record[:20], confidence="low", kind="inference"
    )
    candidate["locator"] = {"artifact": "source.json"}

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "failed"
    assert report["violation_codes"] == ["undeclared_evidence_artifact"]
    assert snapshot["evidence"] == []


def test_audit_rejects_metadata_snapshot_even_at_low_confidence(tmp_path: Path) -> None:
    source = write_source(tmp_path, "S001", text="Exact source sentence.\n")
    record_path = source / "source.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["acquisition_kind"] = "metadata_only"
    record_path.write_text(json.dumps(record), encoding="utf-8")
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "failed"
    assert report["violation_codes"] == ["metadata_only_evidence"]
    assert snapshot["evidence"] == []


def test_audit_rejects_source_hash_mismatch_and_current_run_leakage(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Exact source sentence.\n", declared_hash="a" * 64)
    candidate = evidence_candidate("E-001", "S001", "Exact source sentence.")
    candidate["task_relation"] = "The current-run endpoint improved in SOFT_PRIOR."

    report, snapshot = audit_evidence_candidates(tmp_path, [candidate])

    assert report["status"] == "failed"
    assert set(report["violation_codes"]) == {
        "source_hash_mismatch",
        "current_run_leakage_marker",
    }
    assert snapshot["evidence"] == []
