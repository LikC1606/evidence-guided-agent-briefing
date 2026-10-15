#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_doc_links import (
    LinkPolicy, POLICY_PATH, POLICY_VERSION, check_file, iter_markdown_files, load_policy,
)


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_doc_links.py"


def test_doc_link_checker_exists_and_accepts_current_docs() -> None:
    assert SCRIPT.is_file()
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Documentation link check passed" in result.stdout
    assert "declared local evidence targets absent" in result.stdout


def test_doc_link_checker_reports_missing_relative_link(tmp_path: Path) -> None:
    broken = tmp_path / "broken.md"
    broken.write_text("[missing](missing-file.md)\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(broken)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "missing-file.md" in result.stdout


def test_document_discovery_skips_local_virtualenvs(tmp_path: Path) -> None:
    for name in ("docs", ".venv", ".venv-py310", ".venv-ci", "artifacts/local"):
        directory = tmp_path / name
        directory.mkdir(parents=True)
        (directory / "README.md").write_text("# Example\n", encoding="utf-8")
    assert iter_markdown_files(tmp_path) == [tmp_path / "docs/README.md"]


def write_policy(root: Path, targets: list[str], bases: dict[str, str] | None = None) -> None:
    path = root / POLICY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "version": POLICY_VERSION,
        "description": "Exact historical local references; no existence claim.",
        "optional_local_targets": targets,
        "archived_source_bases": bases or {},
    }), encoding="utf-8")


def test_local_evidence_exceptions_are_exact_and_do_not_hide_broken_docs_or_code(tmp_path: Path) -> None:
    write_policy(tmp_path, ["artifacts/local", "artifacts/local/result.json"])
    source = tmp_path / "README.md"
    source.write_text(
        "[local directory](artifacts/local/)\n"
        "[local result](artifacts/local/result.json)\n"
        "[typo](artifacts/local/reslut.json)\n"
        "[new result](artifacts/local/another.json)\n"
        "[published result](artifacts/published/result.json)\n"
        "[docs](docs/missing.md)\n"
        "[code](scripts/missing.py)\n",
        encoding="utf-8",
    )
    absent: set[str] = set()
    findings = check_file(source, root=tmp_path, policy=load_policy(tmp_path), optional_missing=absent)
    assert absent == {"artifacts/local", "artifacts/local/result.json"}
    assert len(findings) == 5
    for target in ("reslut.json", "another.json", "artifacts/published/result.json",
                   "docs/missing.md", "scripts/missing.py"):
        assert any(target in finding for finding in findings)


def test_present_local_evidence_is_not_counted_as_absent(tmp_path: Path) -> None:
    target = tmp_path / "artifacts/local/result.json"
    target.parent.mkdir(parents=True)
    target.write_text("{}", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text("[local](artifacts/local/result.json)\n", encoding="utf-8")
    absent: set[str] = set()
    policy = LinkPolicy(frozenset({"artifacts/local/result.json"}))
    assert check_file(source, root=tmp_path, policy=policy, optional_missing=absent) == []
    assert absent == set()
    target.unlink()
    assert check_file(source, root=tmp_path, policy=policy, optional_missing=absent) == []
    assert absent == {"artifacts/local/result.json"}


def test_archived_readmes_resolve_against_original_locations_and_still_report_typos(tmp_path: Path) -> None:
    archive = tmp_path / "docs/archive/reset"
    archive.mkdir(parents=True)
    guide = tmp_path / "docs/guide.md"
    guide.write_text("# Guide\n", encoding="utf-8")
    root_snapshot = archive / "README.before-reset.md"
    root_snapshot.write_text("[guide](docs/guide.md)\n[typo](docs/gudie.md)\n", encoding="utf-8")
    paper_snapshot = archive / "paper-README.before-reset.md"
    paper_snapshot.write_text("[guide](../docs/guide.md)\n", encoding="utf-8")
    policy = LinkPolicy(archived_source_bases={
        root_snapshot.relative_to(tmp_path).as_posix(): "README.md",
        paper_snapshot.relative_to(tmp_path).as_posix(): "paper/README.md",
    })
    findings = check_file(root_snapshot, root=tmp_path, policy=policy)
    assert len(findings) == 1
    assert "docs/gudie.md" in findings[0]
    assert check_file(paper_snapshot, root=tmp_path, policy=policy) == []
    ordinary = tmp_path / "docs/ordinary.md"
    ordinary.write_text("[guide](guide.md)\n", encoding="utf-8")
    assert check_file(ordinary, root=tmp_path, policy=policy) == []


@pytest.mark.parametrize("target", [
    "artifacts/*/result.json", "artifacts/local/../result.json", "/tmp/result.json",
    "docs/missing.md", "scripts/missing.py", "artifacts", "paper/analysis/results/summary.json",
])
def test_policy_rejects_wildcards_and_non_evidence_exceptions(tmp_path: Path, target: str) -> None:
    write_policy(tmp_path, [target])
    with pytest.raises(ValueError):
        load_policy(tmp_path)


def test_policy_rejects_duplicate_targets_and_escaping_archive_bases(tmp_path: Path) -> None:
    write_policy(tmp_path, ["artifacts/local/result.json"] * 2)
    with pytest.raises(ValueError, match="unique"):
        load_policy(tmp_path)
    write_policy(tmp_path, [], {"docs/archive/README.md": "../README.md"})
    with pytest.raises(ValueError, match="repository-relative"):
        load_policy(tmp_path)


@pytest.mark.parametrize("optional_target", ["artifacts/published/result.json", "artifacts/published"])
def test_published_evidence_cannot_be_hidden_by_a_stale_exception(tmp_path: Path, optional_target: str) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    target = tmp_path / "artifacts/published/result.json"
    target.parent.mkdir(parents=True)
    target.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "add", "artifacts/published/result.json"], cwd=tmp_path, check=True)
    target.unlink()
    write_policy(tmp_path, [optional_target])
    with pytest.raises(ValueError, match="published targets cannot be optional"):
        load_policy(tmp_path)


@pytest.mark.parametrize("git_failure", ["missing", "timeout", "nonzero"])
def test_policy_cannot_skip_published_file_validation_when_git_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_failure: str,
) -> None:
    (tmp_path / ".git").write_text("gitdir: unavailable\n", encoding="utf-8")
    write_policy(tmp_path, ["artifacts/local/result.json"])

    def failing_git(*args, **kwargs):
        if git_failure == "missing":
            raise OSError("git unavailable")
        if git_failure == "timeout":
            raise subprocess.TimeoutExpired("git", 10)
        return subprocess.CompletedProcess(args[0], 128, "", "unavailable index")

    monkeypatch.setattr(subprocess, "run", failing_git)
    with pytest.raises(ValueError, match="cannot read Git index"):
        load_policy(tmp_path)
