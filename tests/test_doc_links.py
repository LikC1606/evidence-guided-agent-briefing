#!/usr/bin/env python3

from __future__ import annotations

import json
import hashlib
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


def write_policy(root: Path, targets: list[str], bases: dict[str, str] | None = None,
                 external_roots: list[str] | None = None,
                 external_targets: list[str] | None = None) -> None:
    path = root / POLICY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": POLICY_VERSION,
        "description": "Exact historical local references; no existence claim.",
        "optional_local_targets": targets,
        "archived_source_bases": bases or {},
    }
    if external_roots is not None:
        data["external_evidence_roots"] = external_roots
    if external_targets is not None:
        data["optional_external_targets"] = external_targets
    path.write_text(json.dumps(data), encoding="utf-8")


def write_history(root: Path, files: list[tuple[str, str, str, str]]) -> None:
    entries = []
    for original, archived, content, kind in files:
        path = root / archived
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8")
        path.write_bytes(data)
        entries.append({"original": original, "archived": archived, "kind": kind,
                        "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    (root / "history/manifest.json").write_text(json.dumps({
        "schema": "egab.history.v1", "snapshot_commit": "a" * 40, "entries": entries,
    }), encoding="utf-8")
    policy_path = root / POLICY_PATH
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["history_manifest"] = "history/manifest.json"
    policy_path.write_text(json.dumps(policy), encoding="utf-8")


def test_relocated_documents_use_original_bases_and_exact_target_mappings(tmp_path: Path) -> None:
    write_policy(tmp_path, ["paper/analysis/results/example_raw/result.json"])
    report = "history/docs/sub/report.md"
    write_history(tmp_path, [
        ("docs/sub/report.md", report,
         "[guide](../guide.md)\n[typo](../gudie.md)\n"
         "[data](../../paper/analysis/results/example_raw/result.json)\n", "relocated"),
        ("docs/guide.md", "history/docs/guide.md", "# Guide\n", "relocated"),
    ])
    absent: set[str] = set()
    policy = load_policy(tmp_path)
    findings = check_file(tmp_path / report, root=tmp_path, policy=policy, optional_missing=absent)
    assert len(findings) == 1
    assert "gudie.md" in findings[0]
    assert absent == {"paper/analysis/results/example_raw/result.json"}
    (tmp_path / "history/docs/guide.md").unlink()
    findings = check_file(tmp_path / report, root=tmp_path, policy=policy)
    assert len(findings) == 2
    assert any("../guide.md" in finding for finding in findings)


def test_directory_links_do_not_redirect_unrecorded_children(tmp_path: Path) -> None:
    write_policy(tmp_path, [])
    write_history(tmp_path, [
        ("paper/analysis/report.md", "history/paper/analysis/report.md", "# Report\n", "relocated"),
    ])
    (tmp_path / "history/paper/analysis/unlisted.json").write_text("{}", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text("[paper](paper/)\n[analysis](paper/analysis/)\n"
                      "[report](paper/analysis/report.md)\n"
                      "[unknown](paper/analysis/unlisted.json)\n"
                      "[typo](paper/analyses/)\n", encoding="utf-8")
    findings = check_file(source, root=tmp_path, policy=load_policy(tmp_path))
    assert len(findings) == 2
    assert "unlisted.json" in findings[0]
    assert "analyses/" in findings[1]


def test_nested_archived_snapshot_retains_its_explicit_original_base(tmp_path: Path) -> None:
    snapshot = "history/docs/archive/README.before-reset.md"
    write_policy(tmp_path, [], {snapshot: "README.md"})
    write_history(tmp_path, [
        ("docs/archive/README.before-reset.md", snapshot, "[guide](docs/guide.md)\n", "relocated"),
        ("README.md", "history/snapshots/README.md", "[guide](docs/guide.md)\n", "snapshot"),
        ("docs/guide.md", "history/docs/guide.md", "# Guide\n", "relocated"),
    ])
    policy = load_policy(tmp_path)
    assert check_file(tmp_path / snapshot, root=tmp_path, policy=policy) == []
    assert check_file(tmp_path / "history/snapshots/README.md", root=tmp_path, policy=policy) == []


def test_published_relocated_evidence_cannot_be_declared_optional(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    original = "paper/analysis/results/example_raw/result.md"
    archived = "history/" + original
    write_policy(tmp_path, [original])
    write_history(tmp_path, [(original, archived, "# Result\n", "relocated")])
    subprocess.run(["git", "add", archived], cwd=tmp_path, check=True)
    (tmp_path / archived).unlink()
    with pytest.raises(ValueError, match="published targets cannot be optional"):
        load_policy(tmp_path)


def test_archive_policy_rejects_missing_or_unrecognized_manifests(tmp_path: Path) -> None:
    write_policy(tmp_path, [])
    path = tmp_path / POLICY_PATH
    data = json.loads(path.read_text(encoding="utf-8"))
    data["history_manifest"] = "history/manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(OSError):
        load_policy(tmp_path)
    data["history_manifest"] = "other/manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="history_manifest"):
        load_policy(tmp_path)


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


def test_declared_external_evidence_targets_are_optional_and_typos_still_fail(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    write_policy(root, [], external_roots=["research-notes"],
                 external_targets=["research-notes/study-1/run/analysis.json"])
    source = root / "docs/report.md"
    source.write_text(
        "[declared](../../research-notes/study-1/run/analysis.json)\n"
        "[typo](../../research-notes/study-1/run/analyses.json)\n"
        "[undeclared sibling](../../other-notes/study-1/run/analysis.json)\n"
        "[outside](../../../elsewhere/analysis.json)\n",
        encoding="utf-8",
    )
    absent: set[str] = set()
    findings = check_file(source, root=root, policy=load_policy(root), external_missing=absent)
    assert absent == {"research-notes/study-1/run/analysis.json"}
    assert len(findings) == 3
    for target in ("analyses.json", "other-notes", "elsewhere"):
        assert any(target in finding for finding in findings)


def test_present_external_evidence_is_not_counted_as_absent(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    record = tmp_path / "research-notes/study-1/run/analysis.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}", encoding="utf-8")
    source = root / "README.md"
    source.write_text("[run](../research-notes/study-1/run/analysis.json)\n", encoding="utf-8")
    policy = LinkPolicy(external_evidence_roots=frozenset({"research-notes"}),
                        optional_external_targets=frozenset({"research-notes/study-1/run/analysis.json"}))
    absent: set[str] = set()
    assert check_file(source, root=root, policy=policy, external_missing=absent) == []
    assert absent == set()
    record.unlink()
    assert check_file(source, root=root, policy=policy, external_missing=absent) == []
    assert absent == {"research-notes/study-1/run/analysis.json"}


@pytest.mark.parametrize(("roots", "targets", "message"), [
    (["nest/root"], [], "single directory names"),
    (["a", "a"], [], "unique"),
    (["a"], ["b/study/result.json"], "declared root"),
    (["a"], ["a/short.json"], "declared root"),
    (["a"], ["a/study/result.json"] * 2, "unique"),
    (["a"], ["a/../escape/result.json"], "invalid repository-relative"),
])
def test_external_policy_rejects_ambiguous_or_escaping_targets(
    tmp_path: Path, roots: list[str], targets: list[str], message: str,
) -> None:
    write_policy(tmp_path, [], external_roots=roots, external_targets=targets)
    with pytest.raises(ValueError, match=message):
        load_policy(tmp_path)


def test_published_directories_cannot_be_declared_external_roots(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    tracked = tmp_path / "research-notes/study-1/result.json"
    tracked.parent.mkdir(parents=True)
    tracked.write_text("{}", encoding="utf-8")
    subprocess.run(["git", "add", "research-notes/study-1/result.json"], cwd=tmp_path, check=True)
    write_policy(tmp_path, [], external_roots=["research-notes"],
                 external_targets=["research-notes/study-1/result.json"])
    with pytest.raises(ValueError, match="cannot be published directories"):
        load_policy(tmp_path)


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
