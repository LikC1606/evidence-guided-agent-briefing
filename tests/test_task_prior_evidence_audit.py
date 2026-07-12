import hashlib
import json
from pathlib import Path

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


def test_audit_rejects_fabricated_quote_and_metadata_high_confidence(tmp_path: Path) -> None:
    write_source(tmp_path, "S001", text="Only real text.\n")
    write_source(tmp_path, "S002", text=None, status="metadata_only")
    fabricated = evidence_candidate("E-001", "S001", "Text that is not present")
    metadata = evidence_candidate(
        "E-002", "S002", "", confidence="high", kind="inference"
    )
    metadata["locator"] = {"artifact": "source.json"}
    metadata["limitations"] = ["Full text unavailable"]

    report, snapshot = audit_evidence_candidates(tmp_path, [fabricated, metadata])

    assert report["status"] == "failed"
    assert set(report["violation_codes"]) == {
        "fabricated_quote",
        "metadata_only_high_confidence",
    }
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
