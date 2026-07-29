#!/usr/bin/env python3
"""Acquire retained task-prior sources into an inspectable local package."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import re
import shutil
import stat
import subprocess
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from scripts.task_prior_contracts import atomic_write_json


USER_AGENT = "evidence-guided-agent-briefing/0.1 task-prior"
TEMPORARY_CLONE_CLEANUP_ATTEMPTS = 5


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _download(url: str, *, timeout: int = 30) -> bytes:
    for attempt in range(3):
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except (http.client.IncompleteRead, ConnectionResetError):
            if attempt == 2:
                raise
            time.sleep(0.25 * (attempt + 1))
    raise AssertionError("unreachable download retry state")


def _normalized_doi(value: object) -> str:
    return re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
        "",
        str(value or "").strip(),
        flags=re.IGNORECASE,
    ).casefold()


def _download_json(url: str, *, timeout: int) -> dict[str, object]:
    payload = json.loads(_download(url, timeout=timeout).decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON endpoint returned a non-object: {url}")
    return payload


def _europe_pmc_full_text(doi: str, *, timeout: int) -> tuple[str, bytes] | None:
    query = urlencode({"query": f'DOI:"{doi}"', "format": "json"})
    search_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{query}"
    payload = _download_json(search_url, timeout=timeout)
    result_list = payload.get("resultList")
    rows = result_list.get("result", []) if isinstance(result_list, dict) else []
    if not isinstance(rows, list):
        return None
    match = next(
        (
            row
            for row in rows
            if isinstance(row, dict)
            and _normalized_doi(row.get("doi")) == doi
            and re.fullmatch(r"PMC[0-9]+", str(row.get("pmcid", "")))
        ),
        None,
    )
    if match is None:
        return None
    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/"
        f"{match['pmcid']}/fullTextXML"
    )
    content = _download(url, timeout=timeout)
    prefix = content.lstrip()[:1024].lower()
    if b"<article" not in prefix and not prefix.startswith(b"<?xml"):
        raise ValueError("Europe PMC full-text endpoint did not return JATS XML")
    return url, content


def _unpaywall_full_text_urls(
    doi: str, *, contact_email: str, timeout: int
) -> list[tuple[str, str]]:
    if not contact_email or "@" not in contact_email:
        return []
    url = (
        f"https://api.unpaywall.org/v2/{quote(doi, safe='')}?"
        + urlencode({"email": contact_email})
    )
    payload = _download_json(url, timeout=timeout)
    if _normalized_doi(payload.get("doi")) != doi or payload.get("is_oa") is not True:
        return []
    locations = payload.get("oa_locations", [])
    if not isinstance(locations, list):
        return []
    resolved: list[tuple[str, str]] = []
    ordered_locations = sorted(
        (location for location in locations if isinstance(location, dict)),
        key=lambda location: location.get("host_type") != "repository",
    )
    for location in ordered_locations:
        pmh_id = str(location.get("pmh_id") or "")
        figshare = re.fullmatch(r"oai:figshare\.com:article/([0-9]+)", pmh_id)
        if figshare:
            resolved.append(
                (
                    "https://ndownloader.figshare.com/articles/"
                    f"{figshare.group(1)}/versions/1",
                    "unpaywall_figshare_archive",
                )
            )
        pdf_url = str(location.get("url_for_pdf") or "").strip()
        if pdf_url:
            resolved.append((pdf_url, "unpaywall_oa_pdf"))
    return list(dict.fromkeys(resolved))


def _materialize_open_full_text(
    content: bytes,
    source_root: Path,
    *,
    acquired_url: str,
    retrieval_method: str,
) -> dict[str, object]:
    prefix = content.lstrip()[:1024].lower()
    archive_member = ""
    if content.startswith(b"%PDF-"):
        artifact = "paper.pdf"
        acquisition_kind = "paper"
    elif content.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            pdf_members = [
                member
                for member in archive.infolist()
                if not member.is_dir() and member.filename.casefold().endswith(".pdf")
            ]
            if len(pdf_members) != 1:
                raise ValueError(
                    "open-access archive must contain exactly one PDF; "
                    f"found {len(pdf_members)}"
                )
            archive_member = pdf_members[0].filename
            content = archive.read(pdf_members[0])
        if not content.startswith(b"%PDF-"):
            raise ValueError("open-access archive PDF has an invalid signature")
        artifact = "paper.pdf"
        acquisition_kind = "paper"
    elif prefix.startswith(b"<?xml") or b"<article" in prefix:
        artifact = "page.html"
        acquisition_kind = "page"
    else:
        raise ValueError("open-access resolver did not return PDF, JATS XML, or a PDF archive")
    (source_root / artifact).write_bytes(content)
    record: dict[str, object] = {
        "status": "retained",
        "acquisition_kind": acquisition_kind,
        "artifact": artifact,
        "sha256": _sha256_bytes(content),
        "acquired_url": acquired_url,
        "retrieval_method": retrieval_method,
    }
    if archive_member:
        record["archive_member"] = archive_member
    return record


def _acquire_open_access_fallback(
    selected: dict[str, object],
    source_root: Path,
    *,
    contact_email: str,
    timeout: int,
) -> dict[str, object] | None:
    doi = _normalized_doi(selected.get("doi"))
    if not doi:
        return None
    failures: list[str] = []
    try:
        europe_pmc = None
        for attempt in range(2):
            europe_pmc = _europe_pmc_full_text(doi, timeout=timeout)
            if europe_pmc is not None:
                break
            if attempt == 0:
                time.sleep(0.25)
        if europe_pmc is not None:
            url, content = europe_pmc
            return _materialize_open_full_text(
                content,
                source_root,
                acquired_url=url,
                retrieval_method="europe_pmc_full_text_xml",
            )
    except Exception as exc:
        failures.append(f"EuropePMC:{type(exc).__name__}:{exc}")
    try:
        urls = _unpaywall_full_text_urls(
            doi, contact_email=contact_email, timeout=timeout
        )
    except Exception as exc:
        failures.append(f"Unpaywall:{type(exc).__name__}:{exc}")
        urls = []
    for url, method in urls:
        try:
            return _materialize_open_full_text(
                _download(url, timeout=timeout),
                source_root,
                acquired_url=url,
                retrieval_method=method,
            )
        except Exception as exc:
            failures.append(f"{method}:{type(exc).__name__}:{exc}")
    if failures:
        raise RuntimeError("; ".join(failures))
    return None


def _run_git(command: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        ["git", *command],
        cwd=cwd,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return completed.stdout.strip()


def _directory_bytes(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def _repository_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(
        (item for item in root.rglob("*") if item.is_file() and ".git" not in item.parts),
        key=lambda item: item.relative_to(root).as_posix(),
    ):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _remove_verified_temporary_clone(path: Path, source_root: Path) -> None:
    resolved = path.resolve()
    if resolved.parent != source_root.resolve() or not resolved.name.startswith(".clone-"):
        raise ValueError(f"refusing to remove unverified clone path: {resolved}")
    if resolved.exists():
        for child in resolved.rglob("*"):
            if child.is_file():
                child.chmod(stat.S_IWRITE)
        for attempt in range(TEMPORARY_CLONE_CLEANUP_ATTEMPTS):
            try:
                shutil.rmtree(resolved)
                return
            except PermissionError:
                if attempt + 1 == TEMPORARY_CLONE_CLEANUP_ATTEMPTS:
                    raise
                time.sleep(0.1 * (attempt + 1))


def _move_completed_repository_clone(temporary: Path, repo_root: Path, source_root: Path) -> None:
    try:
        shutil.move(str(temporary), str(repo_root))
    except PermissionError:
        if _run_git(["rev-parse", "--is-inside-work-tree"], cwd=repo_root) != "true":
            raise
        _run_git(["fsck", "--connectivity-only"], cwd=repo_root)
        _remove_verified_temporary_clone(temporary, source_root)


def _acquire_repository(
    selected: dict[str, object], source_root: Path, max_repository_bytes: int
) -> dict[str, object]:
    url = str(selected["url"])
    include_paths = [str(item) for item in selected.get("include_paths", [])]
    excluded_paths: list[str] = []
    if include_paths:
        temporary = source_root / ".clone-sparse"
        _run_git(["clone", "--filter=blob:none", "--no-checkout", url, str(temporary)])
        _run_git(["sparse-checkout", "init", "--no-cone"], cwd=temporary)
        _run_git(["sparse-checkout", "set", "--no-cone", *include_paths], cwd=temporary)
        _run_git(["checkout"], cwd=temporary)
        missing_paths = [
            include_path
            for include_path in include_paths
            if not (temporary / include_path).exists()
        ]
        if missing_paths:
            raise FileNotFoundError(
                "sparse include_paths did not materialize: " + ", ".join(missing_paths)
            )
        clone_mode = "sparse"
        excluded_paths = [f"all paths except: {', '.join(include_paths)}"]
    else:
        temporary = source_root / ".clone-full"
        _run_git(["clone", "--no-hardlinks", url, str(temporary)])
        clone_mode = "full"
        if _directory_bytes(temporary) > max_repository_bytes:
            _remove_verified_temporary_clone(temporary, source_root)
            raise ValueError("repository exceeds size limit and has no sparse include_paths")

    repo_root = source_root / "repo"
    _move_completed_repository_clone(temporary, repo_root, source_root)
    commit_sha = _run_git(["rev-parse", "HEAD"], cwd=repo_root)
    dirty = bool(_run_git(["status", "--porcelain"], cwd=repo_root))
    return {
        "status": "retained",
        "artifact": "repo",
        "sha256": _repository_hash(repo_root),
        "commit_sha": commit_sha,
        "dirty": dirty,
        "clone_mode": clone_mode,
        "excluded_paths": excluded_paths,
    }


def _base_record(selected: dict[str, object]) -> dict[str, object]:
    keys = (
        "source_id",
        "candidate_id",
        "acquisition_kind",
        "url",
        "pdf_url",
        "retain_reason",
        "source_type",
        "bucket",
        "provider",
        "title",
        "doi",
    )
    return {key: selected.get(key, "") for key in keys}


def _metadata_snapshot(selected: dict[str, object], source_root: Path) -> dict[str, object] | None:
    abstract = str(selected.get("abstract") or "").strip()
    if not abstract:
        return None
    title = str(selected.get("title") or "").strip()
    doi = str(selected.get("doi") or "").strip()
    url = str(selected.get("url") or "").strip()
    content = (
        f"# {title}\n\n{abstract}\n\n"
        f"DOI: {doi or 'not provided'}\n\nSource: {url}\n"
    ).encode("utf-8")
    (source_root / "metadata.md").write_bytes(content)
    return {
        "status": "retained",
        "acquisition_kind": "metadata_only",
        "artifact": "metadata.md",
        "sha256": _sha256_bytes(content),
    }


def _looks_like_html(content: bytes) -> bool:
    prefix = content.lstrip()[:64].lower()
    return prefix.startswith(b"<!doctype html") or prefix.startswith(b"<html")


def acquire_sources(
    selected: list[dict[str, object]],
    task_prior_root: Path,
    *,
    max_repository_bytes: int,
    oa_contact_email: str = "",
    download_timeout: int = 30,
) -> list[dict[str, object]]:
    if max_repository_bytes < 1:
        raise ValueError("max_repository_bytes must be positive")
    if download_timeout < 1:
        raise ValueError("download_timeout must be positive")
    sources_root = task_prior_root / "sources"
    sources_root.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    for selection in selected:
        source_id = str(selection.get("source_id", ""))
        if not source_id:
            raise ValueError("selected source requires source_id")
        if re.fullmatch(r"S[0-9]+", source_id) is None:
            raise ValueError(f"invalid source_id: {source_id}")
        source_root = sources_root / source_id
        source_root.mkdir()
        record = {
            **_base_record(selection),
            "selected_acquisition_kind": str(selection.get("acquisition_kind", "")),
            "retrieved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        }
        kind = selection.get("acquisition_kind")
        direct_error: Exception | None = None
        try:
            if kind == "repository":
                record.update(_acquire_repository(selection, source_root, max_repository_bytes))
            elif kind in {"paper", "page"}:
                url_key = "pdf_url" if kind == "paper" and selection.get("pdf_url") else "url"
                try:
                    acquired_url = str(selection[url_key])
                    content = _download(acquired_url, timeout=download_timeout)
                    if kind == "paper" and _looks_like_html(content):
                        raise ValueError("paper URL returned HTML instead of a PDF")
                    artifact = "paper.pdf" if kind == "paper" else "page.html"
                    (source_root / artifact).write_bytes(content)
                    record.update(
                        {
                            "status": "retained",
                            "artifact": artifact,
                            "sha256": _sha256_bytes(content),
                            "acquired_url": acquired_url,
                            "retrieval_method": "selected_url",
                        }
                    )
                except Exception as exc:
                    direct_error = exc
                    fallback = _acquire_open_access_fallback(
                        selection,
                        source_root,
                        contact_email=oa_contact_email,
                        timeout=download_timeout,
                    )
                    if fallback is None:
                        raise direct_error
                    record.update(fallback)
            elif kind == "metadata_only":
                fallback = _acquire_open_access_fallback(
                    selection,
                    source_root,
                    contact_email=oa_contact_email,
                    timeout=download_timeout,
                )
                if fallback is not None:
                    record.update(fallback)
                else:
                    metadata = _metadata_snapshot(selection, source_root)
                    record.update(
                        metadata
                        if metadata is not None
                        else {"status": "metadata_only", "artifact": "", "sha256": ""}
                    )
            else:
                raise ValueError(f"unsupported acquisition_kind: {kind}")
        except Exception as exc:
            for temporary in (source_root / ".clone-full", source_root / ".clone-sparse"):
                _remove_verified_temporary_clone(temporary, source_root)
            metadata = _metadata_snapshot(selection, source_root) if kind in {"paper", "page"} else None
            record.update(
                metadata
                if metadata is not None
                else {
                    "status": "implementation_missing" if kind == "repository" else "metadata_only",
                    "artifact": "",
                    "sha256": "",
                }
            )
            reported = direct_error or exc
            record.update(
                {
                    "error_class": type(reported).__name__,
                    "error": str(reported),
                    "oa_fallback_error": str(exc) if direct_error is not None else "",
                }
            )
        atomic_write_json(source_root / "source.json", record)
        records.append(record)
    return records
