#!/usr/bin/env python3
"""Acquire retained task-prior sources into an inspectable local package."""

from __future__ import annotations

import hashlib
import re
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.task_prior_contracts import atomic_write_json


USER_AGENT = "evidence-guided-agent-briefing/0.1 task-prior"


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _download(url: str, *, timeout: int = 30) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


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
        shutil.rmtree(resolved)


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
    temporary = source_root / ".clone-full"
    _run_git(["clone", "--no-hardlinks", url, str(temporary)])
    clone_mode = "full"
    excluded_paths: list[str] = []
    if _directory_bytes(temporary) > max_repository_bytes:
        _remove_verified_temporary_clone(temporary, source_root)
        include_paths = [str(item) for item in selected.get("include_paths", [])]
        if not include_paths:
            raise ValueError("repository exceeds size limit and has no sparse include_paths")
        temporary = source_root / ".clone-sparse"
        _run_git(["clone", "--filter=blob:none", "--no-checkout", url, str(temporary)])
        _run_git(["sparse-checkout", "init", "--no-cone"], cwd=temporary)
        _run_git(["sparse-checkout", "set", "--no-cone", *include_paths], cwd=temporary)
        _run_git(["checkout"], cwd=temporary)
        clone_mode = "sparse"
        excluded_paths = [f"all paths except: {', '.join(include_paths)}"]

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
    )
    return {key: selected.get(key, "") for key in keys}


def acquire_sources(
    selected: list[dict[str, object]],
    task_prior_root: Path,
    *,
    max_repository_bytes: int,
) -> list[dict[str, object]]:
    if max_repository_bytes < 1:
        raise ValueError("max_repository_bytes must be positive")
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
            "retrieved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        }
        kind = selection.get("acquisition_kind")
        try:
            if kind == "repository":
                record.update(_acquire_repository(selection, source_root, max_repository_bytes))
            elif kind in {"paper", "page"}:
                url_key = "pdf_url" if kind == "paper" and selection.get("pdf_url") else "url"
                content = _download(str(selection[url_key]))
                artifact = "paper.pdf" if kind == "paper" else "page.html"
                (source_root / artifact).write_bytes(content)
                record.update(
                    {
                        "status": "retained",
                        "artifact": artifact,
                        "sha256": _sha256_bytes(content),
                    }
                )
            elif kind == "metadata_only":
                record.update({"status": "metadata_only", "artifact": "", "sha256": ""})
            else:
                raise ValueError(f"unsupported acquisition_kind: {kind}")
        except Exception as exc:
            for temporary in (source_root / ".clone-full", source_root / ".clone-sparse"):
                _remove_verified_temporary_clone(temporary, source_root)
            record.update(
                {
                    "status": "implementation_missing" if kind == "repository" else "metadata_only",
                    "artifact": "",
                    "sha256": "",
                    "error_class": type(exc).__name__,
                    "error": str(exc),
                }
            )
        atomic_write_json(source_root / "source.json", record)
        records.append(record)
    return records
