#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_release_cleanliness
from scripts.check_release_cleanliness import ReleaseIndexError, scan_release_cleanliness, tracked_release_paths


def track_files(root: Path, *paths: str) -> None:
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    subprocess.run(["git", "add", "--force", "--", *paths], cwd=root, check=True)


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


def test_release_cleanliness_accepts_only_tracked_artifact_evidence(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("artifacts/\n", encoding="utf-8")
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "selected.json").write_text("{}", encoding="utf-8")
    track_files(tmp_path, "artifacts/selected.json")
    (artifacts / "local-run.json").write_text("{}", encoding="utf-8")

    payload = scan_release_cleanliness(tmp_path)

    assert [(item["path"], item["reason"]) for item in payload["findings"]] == [
        ("artifacts/local-run.json", "ignored_release_path"),
    ]


def test_tracked_artifacts_keep_sensitive_large_and_archive_checks(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "auth.json").write_text("{}", encoding="utf-8")
    (artifacts / "large.bin").write_bytes(b"x" * 1025)
    (artifacts / "unreviewed.zip").write_bytes(b"archive")
    (tmp_path / "handoffs").mkdir()
    (tmp_path / "handoffs" / "local.md").write_text("local", encoding="utf-8")
    track_files(tmp_path, "artifacts", "handoffs")

    payload = scan_release_cleanliness(tmp_path, max_file_bytes=1024)

    assert {(item["path"], item["reason"]) for item in payload["findings"]} == {
        ("artifacts/auth.json", "sensitive_filename"),
        ("artifacts/large.bin", "large_file"),
        ("artifacts/unreviewed.zip", "archive_file"),
        ("handoffs/local.md", "ignored_release_path"),
    }


def test_reviewed_archive_requires_exact_path_bytes_and_git_tracking(tmp_path: Path) -> None:
    rel_path = "plan/egab-reflexion-20261013/data/HumanEval.jsonl.gz"
    source = Path(__file__).resolve().parents[1] / rel_path
    archive = tmp_path / rel_path
    archive.parent.mkdir(parents=True)
    archive.write_bytes(source.read_bytes())

    assert scan_release_cleanliness(tmp_path)["findings"][0]["reason"] == "archive_file"
    track_files(tmp_path, rel_path)
    assert scan_release_cleanliness(tmp_path)["status"] == "ok"

    renamed_archive = archive.with_name("other.jsonl.gz")
    renamed_archive.write_bytes(source.read_bytes())
    subprocess.run(["git", "add", "--", str(renamed_archive)], cwd=tmp_path, check=True)
    archive.write_bytes(b"changed bytes")

    payload = scan_release_cleanliness(tmp_path)

    assert {(item["path"], item["reason"]) for item in payload["findings"]} == {
        (rel_path, "archive_file"),
        (renamed_archive.relative_to(tmp_path).as_posix(), "archive_file"),
    }


@pytest.mark.parametrize("failure", ["os_error", "timeout", "nonzero"])
def test_git_index_failures_abort_scanning_tracked_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "selected.json").write_text("{}", encoding="utf-8")
    track_files(tmp_path, "artifacts/selected.json")

    def failing_git(*args, **kwargs):
        if failure == "os_error":
            raise OSError("git unavailable")
        if failure == "timeout":
            raise subprocess.TimeoutExpired("git ls-files", 10)
        return subprocess.CompletedProcess(["git"], 128, stdout="")

    monkeypatch.setattr(subprocess, "run", failing_git)

    with pytest.raises(ReleaseIndexError, match="Cannot read Git index"):
        scan_release_cleanliness(tmp_path)


@pytest.mark.parametrize("marker", ["worktree_file", "ancestor_directory"])
def test_git_index_failure_detection_covers_worktree_and_ancestor_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, marker: str
) -> None:
    root = tmp_path / "source"
    root.mkdir()
    if marker == "worktree_file":
        (root / ".git").write_text("gitdir: /missing/worktree\n", encoding="utf-8")
    else:
        (tmp_path / ".git").mkdir()
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(["git"], 128, stdout=""))

    with pytest.raises(ReleaseIndexError, match="Cannot read Git index"):
        tracked_release_paths(root)


def test_snapshot_without_git_metadata_keeps_conservative_artifact_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "selected.json").write_text("{}", encoding="utf-8")

    def unexpected_git(*args, **kwargs):
        raise AssertionError("Git must not be required for a source snapshot without metadata")

    monkeypatch.setattr(subprocess, "run", unexpected_git)

    assert scan_release_cleanliness(tmp_path)["findings"][0]["reason"] == "ignored_release_path"


def test_release_cleanliness_cli_reports_git_index_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(sys, "argv", ["check_release_cleanliness.py", str(tmp_path)])
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(["git"], 128, stdout=""))

    assert check_release_cleanliness.main() == 1

    output = capsys.readouterr().out
    assert '"status": "failed"' in output
    assert "Cannot read Git index" in output
