#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path

from scripts.check_release_cleanliness import scan_release_cleanliness


def test_release_cleanliness_reports_risky_paths(tmp_path: Path) -> None:
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp" / "scratch.txt").write_text("scratch", encoding="utf-8")
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "run.json").write_text("{}", encoding="utf-8")
    (tmp_path / "auth.json").write_text("{}", encoding="utf-8")
    (tmp_path / "bundle.tar.gz").write_bytes(b"x")
    large_file = tmp_path / "large.bin"
    large_file.write_bytes(b"x" * 1025)

    payload = scan_release_cleanliness(tmp_path, max_file_bytes=1024)

    assert payload["status"] == "needs_review"
    assert payload["grouped_findings"] == [
        {
            "group": "artifacts",
            "reason": "ignored_release_path",
            "count": 1,
            "recommended_action": "remove from release or keep untracked",
        },
        {
            "group": "auth.json",
            "reason": "sensitive_filename",
            "count": 1,
            "recommended_action": "delete or move outside the repository before publishing",
        },
        {
            "group": "bundle.tar.gz",
            "reason": "archive_file",
            "count": 1,
            "recommended_action": "delete generated archive or document why it must be released",
        },
        {
            "group": "large.bin",
            "reason": "large_file",
            "count": 1,
            "recommended_action": "move to external storage or justify in release notes",
        },
        {
            "group": "tmp",
            "reason": "ignored_release_path",
            "count": 1,
            "recommended_action": "remove from release or keep untracked",
        },
    ]
    findings = payload["findings"]
    assert {
        "path": "tmp/scratch.txt",
        "reason": "ignored_release_path",
        "recommended_action": "remove from release or keep untracked",
    } in findings
    assert {
        "path": "artifacts/run.json",
        "reason": "ignored_release_path",
        "recommended_action": "remove from release or keep untracked",
    } in findings
    assert {
        "path": "auth.json",
        "reason": "sensitive_filename",
        "recommended_action": "delete or move outside the repository before publishing",
    } in findings
    assert {
        "path": "bundle.tar.gz",
        "reason": "archive_file",
        "recommended_action": "delete generated archive or document why it must be released",
    } in findings
    assert {
        "path": "large.bin",
        "reason": "large_file",
        "recommended_action": "move to external storage or justify in release notes",
    } in findings


def test_release_cleanliness_accepts_small_source_tree(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "tool.py").write_text("print('ok')\n", encoding="utf-8")

    payload = scan_release_cleanliness(tmp_path, max_file_bytes=1024)

    assert payload == {"status": "ok", "finding_count": 0, "grouped_findings": [], "findings": []}
