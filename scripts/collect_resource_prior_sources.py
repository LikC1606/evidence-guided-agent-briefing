#!/usr/bin/env python3
"""Collect explicit public/local sources for an EGAB resource-prior package."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen


CONTRACT_VERSION = "egab.resource_prior_sources.v1"
USER_AGENT = "evidence-guided-agent-briefing-resource-prior/0.1"
DEFAULT_MAX_BYTES = 50 * 1024 * 1024
FORBIDDEN_FRAGMENTS = [
    "hidden",
    "gold",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def stable_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:64]
    return slug or hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def safe_filename(value: str, fallback: str, content_type: str = "") -> str:
    parsed = urlparse(value)
    raw_name = Path(unquote(parsed.path)).name if parsed.scheme else Path(value).name
    raw_name = raw_name or fallback
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_name).strip(".-")
    if not name:
        name = fallback
    if "." not in name:
        extension = mimetypes.guess_extension(content_type.split(";")[0].strip()) if content_type else None
        name = f"{name}{extension or '.txt'}"
    return name[:160]


def risky_fragments(value: str) -> list[str]:
    lower = value.lower()
    return [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in lower]


def relative_or_absolute(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def source_rows(spec: dict[str, Any], explicit_urls: list[str], explicit_local_paths: list[str]) -> list[dict[str, Any]]:
    rows = spec.get("sources", [])
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError("resource prior source spec field `sources` must be a list")
    result = [dict(row) for row in rows if isinstance(row, dict)]
    for url in explicit_urls:
        result.append({"kind": "url", "url": url, "source_id": stable_id(url), "role": "explicit_url"})
    for local_path in explicit_local_paths:
        result.append({"kind": "local_path", "path": local_path, "source_id": stable_id(local_path), "role": "explicit_local_path"})
    return result


def resolve_local_path(task_root: Path, value: str, allow_external_local: bool) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = task_root / path
    path = path.resolve()
    if not allow_external_local:
        try:
            path.relative_to(task_root)
        except ValueError as exc:
            raise ValueError(f"local source must stay under task_root unless --allow-external-local is set: {path}") from exc
    return path


def read_url_bytes(url: str, timeout: int, max_bytes: int) -> tuple[bytes, dict[str, str]]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"unsupported URL scheme for resource prior source: {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urlopen(request, timeout=timeout) as response:
        headers = {key.lower(): value for key, value in response.headers.items()}
        content_length = headers.get("content-length")
        if content_length and int(content_length) > max_bytes:
            raise ValueError(f"source exceeds max bytes before download: {url}")
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"source exceeds max bytes after download: {url}")
    return data, headers


def collect_url(row: dict[str, Any], task_root: Path, output_dir: Path, timeout: int, max_bytes: int) -> dict[str, Any]:
    url = str(row.get("url") or "").strip()
    if not url:
        raise ValueError("url source row missing `url`")
    risky = risky_fragments(url)
    if risky:
        raise ValueError(f"url source path contains forbidden fragment(s) {', '.join(risky)}: {url}")
    data, headers = read_url_bytes(url, timeout, max_bytes)
    source_id = str(row.get("source_id") or stable_id(url))
    content_type = headers.get("content-type", "")
    filename = f"{stable_id(source_id)}-{safe_filename(url, 'resource', content_type)}"
    target = output_dir / filename
    target.write_bytes(data)
    return {
        "source_id": source_id,
        "kind": "url",
        "role": str(row.get("role") or "resource_prior_source"),
        "title": str(row.get("title") or source_id),
        "source": url,
        "stored_path": str(target),
        "stored_relative_path": relative_or_absolute(target, task_root),
        "content_type": content_type,
        "byte_count": len(data),
        "sha256": "sha256:" + sha256_bytes(data),
        "allowed_use": str(row.get("allowed_use") or "pre-run resource-prior evidence"),
        "license": str(row.get("license") or ""),
        "requirement_id": str(row.get("requirement_id") or ""),
        "evidence_to_extract": [str(item) for item in row.get("evidence_to_extract", [])] if isinstance(row.get("evidence_to_extract"), list) else [],
        "contamination_guard": str(row.get("contamination_guard") or ""),
        "resolution_score": row.get("resolution_score", ""),
        "status": "collected",
    }


def collect_local(row: dict[str, Any], task_root: Path, output_dir: Path, allow_external_local: bool) -> dict[str, Any]:
    value = str(row.get("path") or "").strip()
    if not value:
        raise ValueError("local_path source row missing `path`")
    risky = risky_fragments(value)
    if risky:
        raise ValueError(f"local source path contains forbidden fragment(s) {', '.join(risky)}: {value}")
    source = resolve_local_path(task_root, value, allow_external_local)
    if not source.is_file():
        raise FileNotFoundError(f"local source is not a file: {source}")
    source_id = str(row.get("source_id") or stable_id(str(source)))
    filename = f"{stable_id(source_id)}-{safe_filename(source.name, 'resource')}"
    target = output_dir / filename
    shutil.copy2(source, target)
    return {
        "source_id": source_id,
        "kind": "local_path",
        "role": str(row.get("role") or "resource_prior_source"),
        "title": str(row.get("title") or source.name),
        "source": str(source),
        "stored_path": str(target),
        "stored_relative_path": relative_or_absolute(target, task_root),
        "content_type": mimetypes.guess_type(target.name)[0] or "",
        "byte_count": target.stat().st_size,
        "sha256": "sha256:" + sha256_file(target),
        "allowed_use": str(row.get("allowed_use") or "pre-run resource-prior evidence"),
        "license": str(row.get("license") or ""),
        "requirement_id": str(row.get("requirement_id") or ""),
        "evidence_to_extract": [str(item) for item in row.get("evidence_to_extract", [])] if isinstance(row.get("evidence_to_extract"), list) else [],
        "contamination_guard": str(row.get("contamination_guard") or ""),
        "resolution_score": row.get("resolution_score", ""),
        "status": "collected",
    }


def collect_sources(
    *,
    task_root: Path,
    spec_path: Path,
    output_dir: Path,
    timeout: int,
    max_bytes: int,
    explicit_urls: list[str],
    explicit_local_paths: list[str],
    overwrite: bool,
    allow_external_local: bool,
) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    spec_path = spec_path.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not task_root.is_dir():
        raise FileNotFoundError(f"task_root not found: {task_root}")
    if output_dir.exists() and overwrite:
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    spec = load_json(spec_path) if spec_path.is_file() else {}
    rows = source_rows(spec, explicit_urls, explicit_local_paths)
    collected: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, row in enumerate(rows, start=1):
        kind = str(row.get("kind") or row.get("type") or "").strip()
        try:
            if kind == "url":
                collected.append(collect_url(row, task_root, output_dir, timeout, max_bytes))
            elif kind == "local_path":
                collected.append(collect_local(row, task_root, output_dir, allow_external_local))
            else:
                raise ValueError(f"unknown source kind: {kind or '<missing>'}")
        except Exception as exc:
            errors.append(f"source[{index}] failed: {exc}")
    manifest = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if not errors else "failed",
        "generated_at": now_iso(),
        "task_root": str(task_root),
        "spec_path": str(spec_path) if spec_path.is_file() else "",
        "output_dir": str(output_dir),
        "source_count": len(rows),
        "collected_count": len(collected),
        "max_bytes_per_source": max_bytes,
        "runtime_refresh_allowed": False,
        "pre_run_only": True,
        "forbidden_fragments": FORBIDDEN_FRAGMENTS,
        "sources": collected,
        "errors": errors,
        "claim_boundary": "Collected files are pre-run source material for resource-prior indexing, not endpoint evidence.",
    }
    manifest_path = task_root / "resource_prior_download_manifest.json"
    write_json(manifest_path, manifest)
    return {**manifest, "manifest_path": str(manifest_path)}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--spec", type=Path, help="JSON source spec. Defaults to <task_root>/resource_prior_sources.json.")
    parser.add_argument("--output-dir", type=Path, help="Defaults to <task_root>/source_docs/resource_prior.")
    parser.add_argument("--url", action="append", default=[], help="Explicit public URL to collect. Can be repeated.")
    parser.add_argument("--local-path", action="append", default=[], help="Task-root-relative local file to copy. Can be repeated.")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--allow-external-local", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    task_root = args.task_root.expanduser().resolve()
    spec_path = args.spec.expanduser().resolve() if args.spec else task_root / "resource_prior_sources.json"
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else task_root / "source_docs" / "resource_prior"
    try:
        payload = collect_sources(
            task_root=task_root,
            spec_path=spec_path,
            output_dir=output_dir,
            timeout=args.timeout,
            max_bytes=args.max_bytes,
            explicit_urls=args.url,
            explicit_local_paths=args.local_path,
            overwrite=args.overwrite,
            allow_external_local=args.allow_external_local,
        )
    except Exception as exc:
        payload = {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "task_root": str(task_root),
            "spec_path": str(spec_path),
            "output_dir": str(output_dir),
            "errors": [str(exc)],
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
