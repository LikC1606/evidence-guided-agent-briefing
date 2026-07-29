import hashlib
import io
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfWriter

from scripts.acquire_task_prior_sources import acquire_sources
from scripts.parse_task_prior_sources import _normalize_extracted_text, parse_sources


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


def test_pdf_text_normalization_expands_common_ligatures() -> None:
    assert _normalize_extracted_text("dif\ufb01cult \ufb02ow o\ufb03ce \ufb04") == (
        "difficult flow office ffl"
    )


def test_local_page_and_repository_are_snapshotted(tmp_path: Path) -> None:
    page = tmp_path / "source.html"
    page.write_text(
        "<html><body><h1>Method</h1><p>Exact finding.</p></body></html>",
        encoding="utf-8",
    )
    repo = tmp_path / "upstream"
    expected_commit = initialize_repository(
        repo,
        {
            "README.md": "# Official implementation\n",
            "unused/details.txt": "Do not retain this file.\n",
        },
    )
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
    assert source["clone_mode"] == "sparse"
    assert source["excluded_paths"] == ["all paths except: README.md"]
    assert len(source["sha256"]) == 64
    assert (root / "sources" / "S002" / "repo" / "README.md").is_file()
    assert not (root / "sources" / "S002" / "repo" / "unused" / "details.txt").exists()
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


def test_missing_sparse_repository_path_is_not_marked_retained(tmp_path: Path) -> None:
    repo = tmp_path / "upstream"
    initialize_repository(repo, {"README.md": "# Available\n"})
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "repository",
            "url": repo.as_uri(),
            "pdf_url": "",
            "retain_reason": "code",
            "include_paths": ["missing.py"],
        }
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=10_000_000)

    assert records[0]["status"] == "implementation_missing"
    assert records[0]["error_class"] == "FileNotFoundError"
    assert "missing.py" in records[0]["error"]
    assert not (root / "sources" / "S001" / "repo").exists()


def test_failed_clone_cleanup_retries_transient_windows_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "upstream"
    initialize_repository(repo, {"README.md": "# Available\n"})
    original_rmtree = shutil.rmtree
    attempts = 0

    def transiently_locked(path: str | Path, *args: object, **kwargs: object) -> None:
        nonlocal attempts
        if Path(path).name == ".clone-sparse" and attempts < 2:
            attempts += 1
            raise PermissionError("simulated transient Windows clone lock")
        original_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(
        "scripts.acquire_task_prior_sources.shutil.rmtree", transiently_locked
    )
    records = acquire_sources(
        [
            {
                "source_id": "S001",
                "candidate_id": "C1",
                "acquisition_kind": "repository",
                "url": repo.as_uri(),
                "pdf_url": "",
                "retain_reason": "code",
                "include_paths": ["missing.py"],
            }
        ],
        tmp_path / "task_prior",
        max_repository_bytes=10_000_000,
    )

    assert attempts == 2
    assert records[0]["status"] == "implementation_missing"
    assert not (tmp_path / "task_prior" / "sources" / "S001" / ".clone-sparse").exists()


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


def test_provider_abstract_is_frozen_without_model_selection_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "scripts.acquire_task_prior_sources._europe_pmc_full_text",
        lambda doi, timeout: None,
    )
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "metadata_only",
            "url": "https://example.org/paper",
            "pdf_url": "",
            "doi": "10.1234/example",
            "title": "Provider title",
            "abstract": "Provider supplied abstract.",
            "retain_reason": "Model-generated selection reason must not become evidence.",
            "include_paths": [],
        }
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=1024)
    parsed = parse_sources(root, records)

    text = (root / "sources" / "S001" / "metadata.md").read_text(encoding="utf-8")
    assert records[0]["status"] == "retained"
    assert parsed[0]["parsed_artifact"] == "metadata.md"
    assert "Provider supplied abstract." in text
    assert "Model-generated selection reason" not in text


def test_failed_paper_url_falls_back_to_europe_pmc_full_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    selected_url = "https://publisher.example/paper.pdf"
    full_text_url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1234567/fullTextXML"
    )

    def download(url: str, *, timeout: int = 30) -> bytes:
        assert timeout == 17
        if url == selected_url:
            return b"<!doctype html><html><body>blocked</body></html>"
        if "europepmc/webservices/rest/search?" in url:
            return json.dumps(
                {
                    "resultList": {
                        "result": [
                            {
                                "doi": "10.1234/EXAMPLE",
                                "pmcid": "PMC1234567",
                            }
                        ]
                    }
                }
            ).encode("utf-8")
        if url == full_text_url:
            return b"<?xml version='1.0'?><article><body><p>Full text finding.</p></body></article>"
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr("scripts.acquire_task_prior_sources._download", download)
    root = tmp_path / "task_prior"
    records = acquire_sources(
        [
            {
                "source_id": "S001",
                "candidate_id": "C1",
                "acquisition_kind": "paper",
                "url": "https://doi.org/10.1234/example",
                "pdf_url": selected_url,
                "doi": "10.1234/example",
                "title": "Example",
                "abstract": "Metadata fallback.",
                "retain_reason": "paper",
                "include_paths": [],
            }
        ],
        root,
        max_repository_bytes=1024,
        download_timeout=17,
    )
    parsed = parse_sources(root, records)

    assert records[0]["status"] == "retained"
    assert records[0]["selected_acquisition_kind"] == "paper"
    assert records[0]["acquisition_kind"] == "page"
    assert records[0]["retrieval_method"] == "europe_pmc_full_text_xml"
    assert records[0]["acquired_url"] == full_text_url
    assert "Full text finding." in (
        root / "sources" / "S001" / "parsed.md"
    ).read_text(encoding="utf-8")
    assert parsed[0]["parsed_artifact"] == "parsed.md"


def test_metadata_selection_resolves_figshare_pdf_through_unpaywall(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("accepted_manuscript.pdf", pdf.getvalue())
    figshare_url = "https://ndownloader.figshare.com/articles/24006795/versions/1"

    def download(url: str, *, timeout: int = 30) -> bytes:
        if "europepmc/webservices/rest/search?" in url:
            return b'{"resultList":{"result":[]}}'
        if "api.unpaywall.org" in url:
            return json.dumps(
                {
                    "doi": "10.1109/jsen.2020.3041949",
                    "is_oa": True,
                    "oa_locations": [
                        {
                            "url_for_pdf": None,
                            "pmh_id": "oai:figshare.com:article/24006795",
                        }
                    ],
                }
            ).encode("utf-8")
        if url == figshare_url:
            return archive.getvalue()
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr("scripts.acquire_task_prior_sources._download", download)
    root = tmp_path / "task_prior"
    records = acquire_sources(
        [
            {
                "source_id": "S001",
                "candidate_id": "C1",
                "acquisition_kind": "metadata_only",
                "url": "https://doi.org/10.1109/jsen.2020.3041949",
                "pdf_url": "",
                "doi": "10.1109/jsen.2020.3041949",
                "title": "Transient features",
                "abstract": "Provider abstract.",
                "retain_reason": "paper",
                "include_paths": [],
            }
        ],
        root,
        max_repository_bytes=1024,
        oa_contact_email="research@example.com",
    )
    parsed = parse_sources(root, records)

    assert records[0]["status"] == "retained"
    assert records[0]["selected_acquisition_kind"] == "metadata_only"
    assert records[0]["acquisition_kind"] == "paper"
    assert records[0]["retrieval_method"] == "unpaywall_figshare_archive"
    assert records[0]["archive_member"] == "accepted_manuscript.pdf"
    assert records[0]["acquired_url"] == figshare_url
    assert (root / "sources" / "S001" / "paper.pdf").read_bytes().startswith(b"%PDF-")
    assert parsed[0]["parsed_artifact"] == "parsed.md"


def test_html_returned_for_pdf_falls_back_to_provider_abstract(tmp_path: Path) -> None:
    challenge = tmp_path / "challenge.html"
    challenge.write_text("<!DOCTYPE html><html><body>challenge</body></html>", encoding="utf-8")
    selected = [
        {
            "source_id": "S001",
            "candidate_id": "C1",
            "acquisition_kind": "paper",
            "url": "https://example.org/paper",
            "pdf_url": challenge.as_uri(),
            "title": "Provider title",
            "abstract": "Provider supplied abstract.",
            "retain_reason": "paper",
            "include_paths": [],
        }
    ]
    root = tmp_path / "task_prior"

    records = acquire_sources(selected, root, max_repository_bytes=1024)
    parsed = parse_sources(root, records)

    assert records[0]["status"] == "retained"
    assert records[0]["acquisition_kind"] == "metadata_only"
    assert parsed[0]["parsed_artifact"] == "metadata.md"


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
