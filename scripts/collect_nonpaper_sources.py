#!/usr/bin/env python3
"""Collect non-paper technical and local evidence sources for evidence-guided-agent-briefing."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen


USER_AGENT = "evidence-guided-agent-briefing-nonpaper/0.1 (+https://github.com/openai/codex)"
URL_RE = re.compile(r"https?://[^\s)<>'\"]+")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


def fetch_text(url: str, timeout: int) -> tuple[int, str]:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json,text/plain,*/*"})
    with urlopen(request, timeout=timeout) as response:
        return response.status, response.read().decode("utf-8", errors="replace")


def fetch_json(url: str, timeout: int) -> dict[str, Any]:
    status, text = fetch_text(url, timeout)
    if status >= 400:
        raise RuntimeError(f"HTTP {status} for {url}")
    return json.loads(text)


def html_excerpt(text: str, max_chars: int = 2200) -> str:
    text = re.sub(r"(?is)<(script|style|svg|noscript).*?</\1>", " ", text)
    title_match = re.search(r"(?is)<title[^>]*>(.*?)</title>", text)
    title = " ".join(re.sub(r"<[^>]+>", " ", title_match.group(1)).split()) if title_match else ""
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    body = " ".join(text.split())
    return " ".join([title, body[:max_chars]]).strip()


def classify_url(url: str) -> tuple[str, str]:
    lower = url.lower()
    if "github.com" in lower:
        return "project_documentation", "project_documentation"
    if "pytorch.org" in lower or "docs." in lower or "/docs/" in lower:
        return "official_documentation", "official_documentation"
    if "huggingface.co/docs" in lower:
        return "technical_documentation", "technical_documentation"
    return "technical_documentation", "technical_web"


def github_repo_from_url(url: str) -> str:
    match = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", url)
    if not match:
        return ""
    return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"


def github_readme(repo: str, timeout: int) -> str:
    url = f"https://api.github.com/repos/{repo}/readme"
    try:
        payload = fetch_json(url, timeout)
    except Exception:
        return ""
    content = str(payload.get("content") or "")
    if payload.get("encoding") == "base64" and content:
        try:
            return base64.b64decode(content).decode("utf-8", errors="replace")
        except Exception:
            return ""
    return ""


def github_raw_readme(repo: str, timeout: int) -> str:
    for branch in ["master", "main"]:
        for name in ["README.md", "readme.md", "README.rst"]:
            url = f"https://raw.githubusercontent.com/{repo}/{branch}/{quote(name)}"
            try:
                _, text = fetch_text(url, timeout)
            except Exception:
                continue
            if text.strip():
                return text
    return ""


def collect_url(url: str, timeout: int) -> dict[str, object]:
    source_type, evidence_type = classify_url(url)
    repo = github_repo_from_url(url)
    if repo:
        api_url = f"https://api.github.com/repos/{repo}"
        payload: dict[str, Any] = {}
        try:
            payload = fetch_json(api_url, timeout)
            readme = github_readme(repo, timeout)
        except Exception:
            readme = github_raw_readme(repo, timeout)
        text = "\n".join([str(payload.get("description") or ""), readme]).strip()
        access_status = "content_available" if text else "metadata_url_only"
        if not text:
            text = f"GitHub repository URL collected for {repo}; README/API metadata unavailable in this environment."
        return {
            "source_id": stable_id(url),
            "title": repo,
            "url": url,
            "source_type": source_type,
            "evidence_type": evidence_type,
            "summary_excerpt": " ".join(text[:2200].split()),
            "raw_sha256": sha256_text(text),
            "access_status": access_status,
            "stars": payload.get("stargazers_count"),
            "language": payload.get("language"),
        }
    status, text = fetch_text(url, timeout)
    return {
        "source_id": stable_id(url),
        "title": url.rstrip("/").split("/")[-1] or url,
        "url": url,
        "source_type": source_type,
        "evidence_type": evidence_type,
        "summary_excerpt": html_excerpt(text),
        "raw_sha256": sha256_text(text),
        "http_status": status,
    }


def stable_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:60]
    return f"SRC-{slug or sha256_text(value)[:12]}"


def urls_from_text(text: str) -> list[str]:
    urls = []
    seen = set()
    for match in URL_RE.findall(text):
        url = match.rstrip(".,;]")
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def load_urls(task_root: Path, explicit_urls: list[str]) -> list[str]:
    urls = list(explicit_urls)
    for path in [
        task_root / "nonpaper_sources.md",
        task_root / "technical_sources.md",
        task_root / "storm" / "source_seeds.md",
        task_root / "mcp_sources" / "mcp_results.md",
    ]:
        if path.is_file():
            urls.extend(urls_from_text(path.read_text(encoding="utf-8", errors="replace")))
    seen = set()
    deduped = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            deduped.append(url)
    return deduped


def collect_local_artifacts(task_root: Path, relative_paths: list[str], max_chars: int) -> list[dict[str, object]]:
    records = []
    for relative in relative_paths:
        path = (task_root / relative).resolve()
        try:
            path.relative_to(task_root.resolve())
        except ValueError:
            continue
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        records.append(
            {
                "source_id": stable_id(str(path)),
                "title": relative,
                "url": str(path),
                "source_type": "local_artifact",
                "evidence_type": "local_artifact",
                "summary_excerpt": " ".join(text[:max_chars].split()),
                "raw_sha256": sha256_text(text),
            }
        )
    return records


def render_markdown(records: list[dict[str, object]], errors: list[str]) -> str:
    lines = [
        "# Non-Paper Source Candidates",
        "",
        f"Generated: `{utc_now()}`",
        "",
        "These are technical, implementation, documentation, or local artifact candidates. They are not scholarly endpoint evidence.",
        "",
    ]
    if not records:
        lines.append("- <no non-paper sources collected>")
    for index, record in enumerate(records, 1):
        lines.extend(
            [
                f"## {index}. {record.get('title') or record.get('url')}",
                "",
                f"- Source ID: `{record['source_id']}`",
                f"- URL/path: {record.get('url')}",
                f"- Source type: `{record.get('source_type')}`",
                f"- Evidence type: `{record.get('evidence_type')}`",
                f"- SHA256: `{record.get('raw_sha256')}`",
                f"- Excerpt: {record.get('summary_excerpt') or '<empty>'}",
                "- Triage decision: `retain|watchlist|reject|unreviewed`",
                "- Triage note: <why>",
                "",
            ]
        )
    if errors:
        lines.extend(["## Collection Errors", ""])
        lines.extend(f"- {error}" for error in errors)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--url", action="append", default=[], help="Explicit URL to collect. Can be repeated.")
    parser.add_argument("--local-path", action="append", default=[], help="Task-root-relative local artifact path. Can be repeated.")
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--max-local-chars", type=int, default=2400)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    task_root = args.task_root.resolve()
    output_dir = task_root / "retrieval" / "nonpaper_sources"
    output_json = output_dir / "nonpaper_sources.json"
    output_md = output_dir / "nonpaper_sources.md"
    if not args.overwrite and (output_json.exists() or output_md.exists()):
        raise SystemExit("Refusing to overwrite non-paper source outputs without --overwrite")
    output_dir.mkdir(parents=True, exist_ok=True)

    urls = load_urls(task_root, args.url)
    records: list[dict[str, object]] = []
    errors: list[str] = []
    for url in urls:
        try:
            records.append(collect_url(url, args.timeout))
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    default_local = ["README.md", "program.md", "train.py", "prepare.py"]
    local_paths = list(dict.fromkeys(default_local + args.local_path))
    records.extend(collect_local_artifacts(task_root, local_paths, args.max_local_chars))

    summary = {
        "generated_at": utc_now(),
        "source_count": len(records),
        "errors": errors,
        "source_type_counts": count_by(records, "source_type"),
        "evidence_type_counts": count_by(records, "evidence_type"),
        "records": records,
    }
    write_json(output_json, summary)
    write_text(output_md, render_markdown(records, errors))
    print(json.dumps({"status": "ok", "source_count": len(records), "error_count": len(errors), "output": str(output_json)}, sort_keys=True))
    return 2 if errors else 0


def count_by(records: list[dict[str, object]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        value = str(record.get(key) or "unknown")
        counts[value] = counts.get(value, 0) + 1
    return counts


if __name__ == "__main__":
    raise SystemExit(main())
