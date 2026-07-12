import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from pypdf import PdfWriter

from scripts.acquire_task_prior_sources import acquire_sources
from scripts.parse_task_prior_sources import parse_sources


def initialize_repository(root: Path, files: dict[str, str]) -> str:
    root.mkdir()
    subprocess.run(["git", "init"], cwd=root, check=True, stdout=subprocess.PIPE)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2024-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2024-01-01T00:00:00Z",
    }
    subprocess.run(
        ["git", "commit", "-m", "fixture"],
        cwd=root,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
    )
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()


def test_local_page_and_repository_are_snapshotted(tmp_path: Path) -> None:
    page = tmp_path / "source.html"
    page.write_text(
        "<html><body><h1>Method</h1><p>Exact finding.</p></body></html>",
        encoding="utf-8",
    )
    repo = tmp_path / "upstream"
    expected_commit = initialize_repository(repo, {"README.md": "# Official implementation\n"})
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "page",
            "url": page.as_uri(),
            "pdf_url": "",
            "retain_reason": "docs",
            "include_paths": [],
        },
        {
            "source_id": "S002",
            "candidate_id": "C2",
            "acquisition_kind": "repository",
            "url": repo.as_uri(),
            "pdf_url": "",
            "retain_reason": "code",
            "include_paths": ["README.md"],
        },
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=10_000_000)
    parsed = parse_sources(root, records)

    assert (root / "sources" / "S001" / "page.html").read_bytes() == page.read_bytes()
    assert "# Method" in (root / "sources" / "S001" / "parsed.md").read_text(encoding="utf-8")
    assert "Exact finding." in (root / "sources" / "S001" / "parsed.md").read_text(
        encoding="utf-8"
    )
    source = json.loads(
        (root / "sources" / "S002" / "source.json").read_text(encoding="utf-8")
    )
    assert source["commit_sha"] == expected_commit
    assert source["dirty"] is False
    assert source["clone_mode"] == "full"
    assert len(source["sha256"]) == 64
    assert (root / "sources" / "S002" / "repo" / "README.md").is_file()
    assert (root / "sources" / "S002" / "repo_inventory.json").is_file()
    assert [row["status"] for row in parsed] == ["retained", "retained"]


def test_repository_over_limit_uses_recorded_sparse_clone(tmp_path: Path) -> None:
    repo = tmp_path / "upstream"
    initialize_repository(
        repo,
        {
            "README.md": "# Keep me\n",
            "large/unused.txt": "x" * 4096,
        },
    )
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "repository",
            "url": repo.as_uri(),
            "pdf_url": "",
            "retain_reason": "code",
            "include_paths": ["README.md"],
        }
    ]

    records = acquire_sources(selected, tmp_path / "task_prior", max_repository_bytes=1024)

    assert records[0]["status"] == "retained"
    assert records[0]["clone_mode"] == "sparse"
    assert records[0]["excluded_paths"] == ["all paths except: README.md"]
    repo_root = tmp_path / "task_prior" / "sources" / "S001" / "repo"
    assert (repo_root / "README.md").is_file()
    assert not (repo_root / "large" / "unused.txt").exists()


def test_completed_repository_move_survives_windows_cleanup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upstream = tmp_path / "upstream"
    expected_commit = initialize_repository(upstream, {"README.md": "# Complete clone\n"})
    original_move = shutil.move

    def move_then_raise(source: str, destination: str) -> str:
        result = original_move(source, destination)
        raise PermissionError("simulated locked git pack after completed move")

    monkeypatch.setattr("scripts.acquire_task_prior_sources.shutil.move", move_then_raise)
    records = acquire_sources(
        [
            {
                "source_id": "S001",
                "candidate_id": "C1",
                "acquisition_kind": "repository",
                "url": upstream.as_uri(),
                "pdf_url": "",
                "retain_reason": "official implementation",
                "include_paths": ["README.md"],
            }
        ],
        tmp_path / "task_prior",
        max_repository_bytes=10_000_000,
    )

    assert records[0]["status"] == "retained"
    assert records[0]["commit_sha"] == expected_commit
    assert (tmp_path / "task_prior" / "sources" / "S001" / "repo" / "README.md").is_file()


def test_failed_acquisition_remains_visible_as_source_status(tmp_path: Path) -> None:
    missing = tmp_path / "missing.html"
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "page",
            "url": missing.as_uri(),
            "pdf_url": "",
            "retain_reason": "docs",
            "include_paths": [],
        }
    ]

    records = acquire_sources(selected, tmp_path / "task_prior", max_repository_bytes=1024)

    assert records[0]["status"] == "metadata_only"
    assert records[0]["error_class"] == "URLError"
    source_path = tmp_path / "task_prior" / "sources" / "S001" / "source.json"
    assert json.loads(source_path.read_text(encoding="utf-8"))["status"] == "metadata_only"


def test_page_source_hash_matches_original_bytes(tmp_path: Path) -> None:
    page = tmp_path / "source.html"
    page.write_bytes(b"<html><body>bytes</body></html>\n")
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "page",
            "url": page.as_uri(),
            "pdf_url": "",
            "retain_reason": "docs",
            "include_paths": [],
        }
    ]

    records = acquire_sources(selected, tmp_path / "task_prior", max_repository_bytes=1024)

    assert records[0]["sha256"] == hashlib.sha256(page.read_bytes()).hexdigest()


def test_pdf_parser_preserves_original_and_adds_page_markers(tmp_path: Path) -> None:
    paper = tmp_path / "paper.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with paper.open("wb") as handle:
        writer.write(handle)
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "paper",
            "url": "https://example.org/paper",
            "pdf_url": paper.as_uri(),
            "retain_reason": "paper",
            "include_paths": [],
        }
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=1024)
    parsed = parse_sources(root, records)

    assert (root / "sources" / "S001" / "paper.pdf").read_bytes() == paper.read_bytes()
    assert (root / "sources" / "S001" / "parsed.md").read_text(encoding="utf-8") == (
        "<!-- page: 1 -->\n"
    )
    assert parsed[0]["status"] == "retained"


def test_pdf_parse_failure_keeps_original_and_records_error(tmp_path: Path) -> None:
    paper = tmp_path / "broken.pdf"
    paper.write_bytes(b"not a pdf")
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "paper",
            "url": "https://example.org/paper",
            "pdf_url": paper.as_uri(),
            "retain_reason": "paper",
            "include_paths": [],
        }
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=1024)
    parsed = parse_sources(root, records)

    assert (root / "sources" / "S001" / "paper.pdf").read_bytes() == b"not a pdf"
    assert parsed[0]["status"] == "parse_failed"
    assert isinstance(parsed[0]["parse_error_class"], str)
    assert parsed[0]["parse_error_class"]


def test_acquisition_rejects_source_id_outside_canonical_namespace(tmp_path: Path) -> None:
    selected = [
        {
            "source_id": "../escape",
            "candidate_id": "C1",
            "acquisition_kind": "metadata_only",
            "url": "https://example.org",
            "pdf_url": "",
            "retain_reason": "metadata",
            "include_paths": [],
        }
    ]
    with pytest.raises(ValueError, match="invalid source_id"):
        acquire_sources(selected, tmp_path / "task_prior", max_repository_bytes=1024)
