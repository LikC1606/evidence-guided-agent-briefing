#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import plan_release_cleanup
from scripts.check_release_cleanliness import ReleaseIndexError
from scripts.plan_release_cleanup import build_cleanup_plan, render_cleanup_plan_markdown


ROOT = Path(__file__).resolve().parents[1]


def test_release_cleanup_plan_is_dry_run_and_groups_safe_removals(tmp_path: Path) -> None:
    (tmp_path / "tmp").mkdir()
    scratch_file = tmp_path / "tmp" / "scratch.txt"
    scratch_file.write_text("scratch", encoding="utf-8")
    archive_file = tmp_path / "bundle.tar.gz"
    archive_file.write_bytes(b"x")
    large_file = tmp_path / "large.bin"
    large_file.write_bytes(b"x" * 1025)
    secret_file = tmp_path / "auth.json"
    secret_file.write_text("{}", encoding="utf-8")

    payload = build_cleanup_plan(tmp_path, max_file_bytes=1024)

    assert scratch_file.exists()
    assert archive_file.exists()
    assert large_file.exists()
    assert secret_file.exists()
    assert payload["status"] == "needs_review"
    assert payload["dry_run"] is True
    assert {
        "target": "tmp",
        "reason": "ignored_release_path",
        "command": "rm -rf -- tmp",
        "description": "Remove generated release output from the working tree.",
    } in payload["safe_commands"]
    assert {
        "target": "bundle.tar.gz",
        "reason": "archive_file",
        "command": "rm -f -- bundle.tar.gz",
        "description": "Remove generated archive from the release tree.",
    } in payload["safe_commands"]
    assert {
        "target": "auth.json",
        "reason": "sensitive_filename",
        "recommended_action": "delete or move outside the repository before publishing",
    } in payload["manual_review"]
    assert {
        "target": "large.bin",
        "reason": "large_file",
        "recommended_action": "move to external storage or justify in release notes",
    } in payload["manual_review"]


def test_release_cleanup_plan_reports_clean_tree_without_commands(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    payload = build_cleanup_plan(tmp_path, max_file_bytes=1024)

    assert payload == {
        "status": "ok",
        "dry_run": True,
        "finding_count": 0,
        "safe_commands": [],
        "manual_review": [],
    }


def test_release_cleanup_plan_script_runs_directly(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "plan_release_cleanup.py"), str(tmp_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["dry_run"] is True


def test_release_cleanup_plan_renders_markdown_with_safe_and_manual_sections(tmp_path: Path) -> None:
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp" / "scratch.txt").write_text("scratch", encoding="utf-8")
    (tmp_path / "auth.json").write_text("{}", encoding="utf-8")

    payload = build_cleanup_plan(tmp_path, max_file_bytes=1024)
    markdown = render_cleanup_plan_markdown(payload)

    assert "# Release Cleanup Plan" in markdown
    assert "**Status:** `needs_review`" in markdown
    assert "This is a dry-run plan. It does not delete files." in markdown
    assert "## Safe Commands" in markdown
    assert "`rm -rf -- tmp`" in markdown
    assert "## Manual Review" in markdown
    assert "`auth.json`" in markdown


def test_release_cleanup_plan_cli_supports_markdown_format(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "plan_release_cleanup.py"), str(tmp_path), "--format", "markdown"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("# Release Cleanup Plan")
    assert "**Status:** `ok`" in result.stdout


def test_cleanup_plan_protects_tracked_evidence_and_parent_directories(tmp_path: Path) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "selected.json").write_text("{}", encoding="utf-8")
    (artifacts / "unreviewed.zip").write_bytes(b"archive")
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp" / "tracked.md").write_text("keep", encoding="utf-8")
    tracked_paths = {"artifacts/selected.json", "artifacts/unreviewed.zip", "tmp/tracked.md"}
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    subprocess.run(["git", "add", "--", *sorted(tracked_paths)], cwd=tmp_path, check=True)
    (artifacts / "local.json").write_text("{}", encoding="utf-8")

    payload = build_cleanup_plan(tmp_path)

    assert [item["target"] for item in payload["safe_commands"]] == ["artifacts/local.json"]
    for item in payload["safe_commands"]:
        assert not any(path == item["target"] or path.startswith(item["target"] + "/") for path in tracked_paths)
    assert {(item["target"], item["reason"]) for item in payload["manual_review"]} == {
        ("artifacts/unreviewed.zip", "archive_file"),
        ("tmp/tracked.md", "ignored_release_path"),
    }


def test_cleanup_plan_limits_nested_output_removal_to_generated_directory(tmp_path: Path) -> None:
    artifacts = tmp_path / "source" / "artifacts"
    artifacts.mkdir(parents=True)
    (artifacts / "local.json").write_text("{}", encoding="utf-8")
    source_file = artifacts.parent / "tool.py"
    source_file.write_text("print('ok')\n", encoding="utf-8")

    payload = build_cleanup_plan(tmp_path)

    assert [item["target"] for item in payload["safe_commands"]] == ["source/artifacts"]
    assert source_file.exists()


@pytest.mark.parametrize("failure", ["os_error", "timeout", "nonzero"])
@pytest.mark.parametrize("output_format", ["json", "markdown"])
def test_cleanup_plan_never_suggests_deletion_after_git_index_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: str,
    output_format: str,
) -> None:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    evidence = artifacts / "selected.json"
    evidence.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    subprocess.run(["git", "add", "--", "artifacts/selected.json"], cwd=tmp_path, check=True)
    (artifacts / "local.json").write_text("{}", encoding="utf-8")

    def failing_git(*args, **kwargs):
        if failure == "os_error":
            raise OSError("git unavailable")
        if failure == "timeout":
            raise subprocess.TimeoutExpired("git ls-files", 10)
        return subprocess.CompletedProcess(["git"], 128, stdout="")

    monkeypatch.setattr(subprocess, "run", failing_git)
    monkeypatch.setattr(sys, "argv", ["plan_release_cleanup.py", str(tmp_path), "--format", output_format])

    with pytest.raises(ReleaseIndexError, match="Cannot read Git index"):
        build_cleanup_plan(tmp_path)
    assert plan_release_cleanup.main() == 1

    output = capsys.readouterr().out
    assert "rm -" not in output
    assert "Cannot read Git index" in output
    if output_format == "json":
        payload = json.loads(output)
        assert payload["status"] == "failed"
        assert payload["safe_commands"] == []
    else:
        assert "**Status:** `failed`" in output
        assert "No cleanup commands were generated." in output
    assert evidence.exists()
