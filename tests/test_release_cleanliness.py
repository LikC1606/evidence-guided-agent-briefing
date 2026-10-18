#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_release_cleanliness
from scripts.check_release_cleanliness import (
    ReleaseHistoryError, ReleaseIndexError, scan_release_cleanliness, tracked_release_paths,
)
from scripts.history_archive import MANIFEST_PATH, SCHEMA


REVIEWED_PATH = "plan/egab-reflexion-20261013/data/HumanEval.jsonl.gz"


def reviewed_bytes() -> bytes:
    root = Path(__file__).resolve().parents[1]
    source = root / REVIEWED_PATH
    if not source.exists():
        source = root / "history" / REVIEWED_PATH
    return source.read_bytes()


def write_history_manifest(root: Path, entry: dict) -> None:
    manifest = root / MANIFEST_PATH
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"schema": SCHEMA, "snapshot_commit": "a" * 40,
                                    "entries": [entry]}), encoding="utf-8")


def move_reviewed_archive(root: Path, *, index_state: str = "original") -> tuple[Path, dict]:
    content = reviewed_bytes()
    original = root / REVIEWED_PATH
    original.parent.mkdir(parents=True)
    original.write_bytes(content)
    if index_state != "untracked":
        track_files(root, REVIEWED_PATH)
    relative = "history/" + REVIEWED_PATH
    archived = root / relative
    archived.parent.mkdir(parents=True)
    original.rename(archived)
    entry = {"original": REVIEWED_PATH, "archived": relative, "bytes": len(content),
             "sha256": hashlib.sha256(content).hexdigest(), "kind": "relocated"}
    write_history_manifest(root, entry)
    if index_state == "archived":
        subprocess.run(["git", "add", "--all"], cwd=root, check=True)
    return archived, entry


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
    rel_path = REVIEWED_PATH
    content = reviewed_bytes()
    archive = tmp_path / rel_path
    archive.parent.mkdir(parents=True)
    archive.write_bytes(content)

    assert scan_release_cleanliness(tmp_path)["findings"][0]["reason"] == "archive_file"
    track_files(tmp_path, rel_path)
    assert scan_release_cleanliness(tmp_path)["status"] == "ok"

    renamed_archive = archive.with_name("other.jsonl.gz")
    renamed_archive.write_bytes(content)
    subprocess.run(["git", "add", "--", str(renamed_archive)], cwd=tmp_path, check=True)
    archive.write_bytes(b"changed bytes")

    payload = scan_release_cleanliness(tmp_path)

    assert {(item["path"], item["reason"]) for item in payload["findings"]} == {
        (rel_path, "archive_file"),
        (renamed_archive.relative_to(tmp_path).as_posix(), "archive_file"),
    }


@pytest.mark.parametrize("index_state", ["original", "archived", "untracked"])
def test_reviewed_history_requires_manifest_bytes_and_original_or_new_tracking(
    tmp_path: Path, index_state: str,
) -> None:
    archived, _ = move_reviewed_archive(tmp_path, index_state=index_state)
    payload = scan_release_cleanliness(tmp_path)
    if index_state == "untracked":
        assert [(item["path"], item["reason"]) for item in payload["findings"]] == [
            (archived.relative_to(tmp_path).as_posix(), "archive_file")]
    else:
        assert payload["status"] == "ok"


@pytest.mark.parametrize("tamper", ["content", "digest", "size", "original", "archived", "kind"])
def test_history_manifest_cannot_approve_unknown_or_changed_archives(tmp_path: Path, tamper: str) -> None:
    archived, entry = move_reviewed_archive(tmp_path)
    if tamper == "content":
        archived.write_bytes(b"changed archive")
    elif tamper == "digest":
        entry["sha256"] = "b" * 64
    elif tamper == "size":
        entry["bytes"] += 1
    elif tamper == "original":
        entry["original"] = "plan/unknown/HumanEval.jsonl.gz"
    elif tamper == "archived":
        entry["archived"] = "history/other/HumanEval.jsonl.gz"
    else:
        entry["kind"] = "snapshot"
    write_history_manifest(tmp_path, entry)
    assert (archived.relative_to(tmp_path).as_posix(), "archive_file") in {
        (item["path"], item["reason"]) for item in scan_release_cleanliness(tmp_path)["findings"]}


def test_reviewed_history_rejects_symlink_archive(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    archived, _ = move_reviewed_archive(repo)
    outside = tmp_path / "outside.gz"
    archived.rename(outside)
    archived.symlink_to(outside)
    assert (archived.relative_to(repo).as_posix(), "archive_file") in {
        (item["path"], item["reason"]) for item in scan_release_cleanliness(repo)["findings"]}


def test_invalid_history_manifest_aborts_reviewed_archive_exception(tmp_path: Path) -> None:
    move_reviewed_archive(tmp_path)
    (tmp_path / MANIFEST_PATH).write_text("{}", encoding="utf-8")
    with pytest.raises(ReleaseHistoryError, match="Cannot validate history manifest"):
        scan_release_cleanliness(tmp_path)


def test_history_ignore_rules_keep_all_published_evidence_and_hide_unknown_outputs(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    history = json.loads((root / MANIFEST_PATH).read_text(encoding="utf-8"))
    evidence = set()
    for entry in history["entries"]:
        original = Path(entry["original"])
        if original.parts[:3] != ("paper", "analysis", "results") or len(original.parts) < 5:
            continue
        group = original.parts[3]
        if entry["kind"] == "relocated" and ("_raw" in group or group == "top_tier_existing_pmlb_audit"):
            evidence.add(entry["archived"])
    assert len(evidence) == 76
    (tmp_path / ".gitignore").write_bytes((root / ".gitignore").read_bytes())
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    unknown = {
        "history/paper/analysis/results/unreviewed_raw/output.json",
        "history/paper/analysis/results/unreviewed_literature/paper.json",
        "history/paper/analysis/results/unreviewed_literature/nested/paper.json",
    }
    for relative in evidence:
        parent = Path(relative).parent
        unknown.add((parent / "unreviewed-output.json").as_posix())
        unknown.add((parent / "unreviewed-subdirectory/output.json").as_posix())
    for relative in evidence | unknown:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n", encoding="utf-8")
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "-z"], cwd=tmp_path,
        input="\0".join(sorted(evidence | unknown)) + "\0", capture_output=True,
        text=True, check=False,
    )
    assert result.returncode in {0, 1}, result.stderr
    ignored = set(result.stdout.split("\0")) - {""}
    assert ignored.isdisjoint(evidence), sorted(ignored & evidence)
    assert unknown <= ignored, sorted(unknown - ignored)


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
