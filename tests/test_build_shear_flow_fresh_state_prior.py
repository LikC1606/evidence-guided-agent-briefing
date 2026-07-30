from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts.build_shear_flow_fresh_state_prior import _reference_package
from scripts.reference_class_predictive_prior import validate_reference_evidence_bindings


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reference_package_collapses_overlapping_provenance(tmp_path: Path) -> None:
    audit = tmp_path / "audit"
    source_root = audit / "sources"
    source_root.mkdir(parents=True)
    snapshot = source_root / "search_snapshot.xml"
    snapshot.write_text("<feed />\n", encoding="utf-8")
    specs = []
    states = ("true", "true", "true", "false", "true", "true")
    groups = ("shared", "shared", "g2", "g3", "g4", "g5")
    for index, (state, group) in enumerate(zip(states, groups, strict=True), start=1):
        stem = f"{index:02d}_source"
        pdf = source_root / f"{stem}.pdf"
        text = source_root / f"{stem}.txt"
        pdf.write_bytes(f"pdf-{index}".encode())
        text.write_text("line one\nline two\n", encoding="utf-8")
        specs.append(
            {
                "rank": index,
                "arxiv_id": f"test.{index}v1",
                "title": f"Source {index}",
                "authors": f"Author {index}",
                "file_stem": stem,
                "pdf_sha256": _sha256(pdf),
                "text_sha256": _sha256(text),
                "line_ranges": ((1, 2),),
                "state": state,
                "source_group": group,
            }
        )

    reference, compiled, protocol = _reference_package(
        audit_root=audit,
        output_root=tmp_path / "output",
        source_specs=tuple(specs),
        expected_search_sha256=_sha256(snapshot),
    )

    evidence_path = tmp_path / "output" / "prior_package" / "evidence.json"
    import json

    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    assert validate_reference_evidence_bindings(reference, evidence) == []
    factor = compiled["factors"][0]
    assert factor["matched_true_count"] == 4
    assert factor["matched_false_count"] == 1
    assert factor["matched_source_count"] == 5
    assert factor["probability_true"] == pytest.approx(5 / 7)
    assert factor["leave_one_source_out"]["direction_stable"] is True
    assert protocol["eligible_document_count"] == 6
