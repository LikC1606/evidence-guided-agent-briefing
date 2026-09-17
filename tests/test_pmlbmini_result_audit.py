#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.audit_pmlbmini_results import audit_run


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _make_block(tmp_path: Path, *, public: float, outer: float, endpoint_missing: bool = False) -> Path:
    # block layout = blocks/<ds>/fold0/seedN
    block = tmp_path / "blocks" / "sonar" / "fold0" / "seed230824"
    _write_json(
        block / "matched_endpoint_summary.json",
        {
            "contract_version": "egab.pmlbmini_matched_endpoint_summary.v1",
            "dataset_id": "sonar",
            "outer_fold": 0,
            "arms": [
                {"arm": "NO_BRIEF", "public_best_roc_auc": public, "outer_test_roc_auc": outer},
            ],
        },
    )
    _write_json(
        block / "runs" / "NO_BRIEF" / "normalized" / "outcome_result.json",
        {"best_score": public, "evaluation_count": 3, "valid": True, "best_candidate": {"C": 0.5}},
    )
    if not endpoint_missing:
        _write_json(
            block / "endpoint_results" / "NO_BRIEF.json",
            {"outer_test_roc_auc": outer},
        )
    return block


def test_t01_public_score_does_not_supplant_endpoint(tmp_path) -> None:
    # normalized best_score=0.91 but endpoint outer=0.73: outer must win.
    block = _make_block(tmp_path, public=0.91, outer=0.73)
    summary = json.loads((block / "matched_endpoint_summary.json").read_text())
    row = audit_run("campaign", block, summary, summary["arms"][0], "NO_BRIEF")
    assert row["outer_test_roc_auc"] == 0.73
    assert row["outer_test_roc_auc"] != 0.91
    assert row["endpoint_source_field"] == "outer_test_roc_auc"
    assert row["public_best_roc_auc"] == 0.91
    assert row["audit_status"] == "verified"


def test_t02_missing_endpoint_reports_gap_not_zero(tmp_path) -> None:
    block = _make_block(tmp_path, public=0.91, outer=0.73, endpoint_missing=True)
    summary = json.loads((block / "matched_endpoint_summary.json").read_text())
    row = audit_run("campaign", block, summary, summary["arms"][0], "NO_BRIEF")
    # endpoint missing -> public value must not fill the outer column as a number
    assert row["outer_test_roc_auc"] is None
    assert row["audit_status"] == "missing_endpoint"
    assert any("missing" in e.lower() or "endpoint" in e.lower() for e in row["errors"])


def test_t03_public_vs_endpoint_conflict_is_flagged(tmp_path) -> None:
    block = _make_block(tmp_path, public=0.82, outer=0.87)
    # flip matched summary outer to disagree with endpoint file
    summary = json.loads((block / "matched_endpoint_summary.json").read_text())
    summary["arms"][0]["outer_test_roc_auc"] = 0.50
    summary_path = block / "matched_endpoint_summary.json"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    row = audit_run("campaign", block, summary, summary["arms"][0], "NO_BRIEF")
    assert row["outer_test_roc_auc"] == 0.87  # endpoint authoritative
    assert any("matched_summary.outer_test" in e for e in row["errors"])
    assert row["audit_status"] == "conflict"
