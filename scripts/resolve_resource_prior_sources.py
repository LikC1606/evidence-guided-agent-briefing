#!/usr/bin/env python3
"""Resolve EGAB source requirements into a resource_prior_sources.json spec.

This is a pre-run planning step. It does not download anything and does not
refresh evidence. It turns policy_ir.diagnostic_prior.source_requirements into
explicit URL/local-path candidates that collect_resource_prior_sources.py can
freeze later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


CONTRACT_VERSION = "egab.resource_prior_source_resolution.v1"
SOURCE_SPEC_VERSION = "egab.resource_prior_source_spec.v1"
DEFAULT_OUTPUT = "resource_prior_sources.json"
DEFAULT_REPORT = "resource_prior_source_resolution.json"
MAX_TEXT_CHARS = 12000
DEFAULT_PER_REQUIREMENT = 3
DEFAULT_TOTAL_LIMIT = 30
LOCAL_SOURCE_DIRS = [
    "source_docs",
    "parsed_docs",
    "public_assets",
    "retrieval",
    "storm",
    "mcp_sources",
]
LOCAL_SOURCE_FILES = [
    "task_context.json",
    "project_context.md",
    "README.md",
    "TASK.md",
    "baseline.md",
    "baseline.json",
    "starter_code.md",
    "sample_submission.csv",
    "submission_format.json",
]
LOCAL_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".py", ".ipynb"}
FORBIDDEN_FRAGMENTS = [
    "hidden",
    "gold",
    "label",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
]
STOPWORDS = {
    "allowed",
    "baseline",
    "benchmark",
    "candidate",
    "contract",
    "evidence",
    "extract",
    "format",
    "metric",
    "output",
    "public",
    "requirement",
    "resource",
    "route",
    "schema",
    "source",
    "task",
    "validation",
    "with",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def stable_id(prefix: str, *parts: str) -> str:
    payload = "\n".join(parts)
    return f"{prefix}_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


def tokens_for(value: object) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", str(value or ""))
        if token.lower() not in STOPWORDS
    }


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def risky_fragments(value: str) -> list[str]:
    lowered = value.lower()
    return [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in lowered]


def safe_relative(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def compact_text(value: object, limit: int = 240) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip(" ,;:") + "..."


def source_requirements(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    diagnostic = policy_ir.get("diagnostic_prior")
    if not isinstance(diagnostic, dict):
        return []
    rows = diagnostic.get("source_requirements")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def requirement_text(row: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ["requirement_id", "role", "query_seed", "contamination_guard"]:
        value = row.get(key)
        if isinstance(value, str):
            parts.append(value)
    for key in ["acceptable_source_kinds", "evidence_to_extract"]:
        parts.extend(normalize_list(row.get(key)))
    return " ".join(parts)


def read_text_preview(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_CHARS]
    except OSError:
        return ""


def local_candidate_paths(task_root: Path) -> Iterable[Path]:
    seen: set[Path] = set()
    for name in LOCAL_SOURCE_FILES:
        path = task_root / name
        if path.is_file():
            resolved = path.resolve()
            seen.add(resolved)
            yield resolved
    for dirname in LOCAL_SOURCE_DIRS:
        directory = task_root / dirname
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in LOCAL_SUFFIXES:
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            yield resolved


def local_candidates(task_root: Path) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for path in local_candidate_paths(task_root):
        relative = safe_relative(path, task_root)
        if risky_fragments(relative):
            continue
        text = read_text_preview(path)
        candidates.append(
            {
                "candidate_id": stable_id("local", relative),
                "kind": "local_path",
                "path": relative,
                "title": relative,
                "summary": compact_text(text, 500),
                "text": f"{relative}\n{text}",
                "source_rank": 2,
            }
        )
    return candidates


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    if not path.is_file():
        return
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                yield payload


def retrieval_candidates(task_root: Path) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for item in iter_jsonl(task_root / "retrieval" / "raw_results.jsonl"):
        url = str(item.get("url") or item.get("source") or "").strip()
        title = str(item.get("title") or item.get("name") or url).strip()
        summary = str(item.get("abstract") or item.get("summary") or item.get("description") or "").strip()
        if not url or risky_fragments(url):
            continue
        candidates.append(
            {
                "candidate_id": stable_id("url", url),
                "kind": "url",
                "url": url,
                "title": title or url,
                "summary": compact_text(summary, 500),
                "text": f"{title}\n{summary}\n{url}",
                "source_rank": 1,
            }
        )
    nonpaper = read_json(task_root / "retrieval" / "nonpaper_sources" / "nonpaper_sources.json")
    if isinstance(nonpaper, dict):
        rows = nonpaper.get("sources") or nonpaper.get("items") or []
    elif isinstance(nonpaper, list):
        rows = nonpaper
    else:
        rows = []
    if isinstance(rows, list):
        for item in rows:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or item.get("source") or "").strip()
            title = str(item.get("title") or item.get("name") or url).strip()
            summary = str(item.get("summary") or item.get("description") or "").strip()
            if not url or risky_fragments(url):
                continue
            candidates.append(
                {
                    "candidate_id": stable_id("url", url),
                    "kind": "url",
                    "url": url,
                    "title": title or url,
                    "summary": compact_text(summary, 500),
                    "text": f"{title}\n{summary}\n{url}",
                    "source_rank": 1,
                }
            )
    return candidates


def score_candidate(requirement: dict[str, Any], candidate: dict[str, Any]) -> float:
    req_tokens = tokens_for(requirement_text(requirement))
    cand_tokens = tokens_for(" ".join([str(candidate.get("title") or ""), str(candidate.get("summary") or ""), str(candidate.get("text") or "")]))
    if not req_tokens or not cand_tokens:
        return 0.0
    overlap = req_tokens & cand_tokens
    score = len(overlap) / max(4, len(req_tokens))
    role = str(requirement.get("role") or "").lower()
    title = str(candidate.get("title") or "").lower()
    if role and any(token in title for token in role.replace("_", " ").split()):
        score += 0.2
    score += 0.05 * int(candidate.get("source_rank") or 0)
    return round(score, 4)


def source_row(requirement: dict[str, Any], candidate: dict[str, Any], score: float) -> dict[str, Any]:
    requirement_id = str(requirement.get("requirement_id") or stable_id("req", requirement_text(requirement)))
    title = str(candidate.get("title") or candidate.get("url") or candidate.get("path") or requirement_id)
    row = {
        "source_id": stable_id("src", requirement_id, str(candidate.get("candidate_id") or title)),
        "kind": str(candidate.get("kind") or ""),
        "role": str(requirement.get("role") or "resource_prior_source"),
        "title": title,
        "allowed_use": "pre-run resource-prior evidence",
        "requirement_id": requirement_id,
        "required_before_downstream": bool(requirement.get("required_before_downstream")),
        "acceptable_source_kinds": normalize_list(requirement.get("acceptable_source_kinds")),
        "evidence_to_extract": normalize_list(requirement.get("evidence_to_extract")),
        "contamination_guard": str(requirement.get("contamination_guard") or ""),
        "resolution_score": score,
        "resolution_reason": "token overlap between generic source requirement and pre-run local/retrieval candidate",
    }
    if row["kind"] == "url":
        row["url"] = str(candidate.get("url") or "")
    else:
        row["path"] = str(candidate.get("path") or "")
    return row


def resolve_sources(
    task_root: Path,
    *,
    per_requirement: int,
    total_limit: int,
) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    if not task_root.is_dir():
        raise FileNotFoundError(f"task_root not found: {task_root}")
    policy_payload = read_json(task_root / "policy_ir.json")
    policy_ir = policy_payload if isinstance(policy_payload, dict) else {}
    requirements = source_requirements(policy_ir)
    candidates = [*retrieval_candidates(task_root), *local_candidates(task_root)]
    selected: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    resolution_rows: list[dict[str, Any]] = []
    for requirement in requirements:
        requirement_id = str(requirement.get("requirement_id") or stable_id("req", requirement_text(requirement)))
        scored = [
            (score_candidate(requirement, candidate), candidate)
            for candidate in candidates
        ]
        scored = [(score, candidate) for score, candidate in scored if score > 0]
        scored.sort(key=lambda item: (-item[0], str(item[1].get("title") or "")))
        chosen: list[dict[str, Any]] = []
        for score, candidate in scored:
            row = source_row(requirement, candidate, score)
            if row["kind"] == "url" and not row.get("url"):
                continue
            if row["kind"] == "local_path" and not row.get("path"):
                continue
            selected.append(row)
            chosen.append(row)
            if len(chosen) >= per_requirement or len(selected) >= total_limit:
                break
        resolution_rows.append(
            {
                "requirement_id": requirement_id,
                "role": str(requirement.get("role") or ""),
                "candidate_count": len(scored),
                "selected_count": len(chosen),
                "selected_source_ids": [str(row.get("source_id") or "") for row in chosen],
                "required_before_downstream": bool(requirement.get("required_before_downstream")),
            }
        )
        if not chosen:
            unresolved.append(
                {
                    "requirement_id": requirement_id,
                    "role": str(requirement.get("role") or ""),
                    "query_seed": str(requirement.get("query_seed") or ""),
                    "required_before_downstream": bool(requirement.get("required_before_downstream")),
                    "reason": "no pre-run local/retrieval candidate matched this source requirement",
                }
            )
        if len(selected) >= total_limit:
            break
    spec = {
        "contract_version": SOURCE_SPEC_VERSION,
        "generated_at": now_iso(),
        "source": "resolve_resource_prior_sources.py",
        "task_root": str(task_root),
        "source_requirements_count": len(requirements),
        "candidate_count": len(candidates),
        "selected_count": len(selected),
        "sources": selected,
        "unresolved_requirements": unresolved,
        "runtime_refresh_allowed": False,
        "pre_run_only": True,
        "claim_boundary": "Resolved source candidates are pre-run public/local resources for freezing, not endpoint evidence.",
    }
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if requirements and not any(row.get("required_before_downstream") for row in unresolved) else "needs_sources",
        "generated_at": spec["generated_at"],
        "task_root": str(task_root),
        "source_requirements_count": len(requirements),
        "candidate_count": len(candidates),
        "selected_count": len(selected),
        "resolution": resolution_rows,
        "unresolved_requirements": unresolved,
        "errors": [] if requirements else ["policy_ir.json has no diagnostic_prior.source_requirements"],
        "claim_boundary": spec["claim_boundary"],
    }
    return {"spec": spec, "report": report}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--output", type=Path, help=f"Defaults to <task_root>/{DEFAULT_OUTPUT}.")
    parser.add_argument("--report", type=Path, help=f"Defaults to <task_root>/{DEFAULT_REPORT}.")
    parser.add_argument("--per-requirement", type=int, default=DEFAULT_PER_REQUIREMENT)
    parser.add_argument("--total-limit", type=int, default=DEFAULT_TOTAL_LIMIT)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    task_root = args.task_root.expanduser().resolve()
    output = args.output.expanduser().resolve() if args.output else task_root / DEFAULT_OUTPUT
    report = args.report.expanduser().resolve() if args.report else task_root / DEFAULT_REPORT
    if output.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {output}; use --overwrite")
    if report.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {report}; use --overwrite")
    try:
        payload = resolve_sources(
            task_root,
            per_requirement=max(1, args.per_requirement),
            total_limit=max(1, args.total_limit),
        )
        write_json(output, payload["spec"])
        write_json(report, payload["report"])
        result = {
            **payload["report"],
            "resource_prior_sources": str(output),
            "resolution_report": str(report),
        }
    except Exception as exc:
        result = {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "task_root": str(task_root),
            "errors": [str(exc)],
            "resource_prior_sources": str(output),
            "resolution_report": str(report),
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("status") in {"ok", "needs_sources"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
