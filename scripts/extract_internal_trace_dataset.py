#!/usr/bin/env python3
"""Extract EGAB task artifacts into an internal trace JSONL dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


TRACE_VERSION = "egab.internal_trace.v1"
REQUIRED_TRACE_FILES = ("memo_for_review.md", "agent_brief.md", "evidence_registry.json")
REVIEWED_MEMO_CANDIDATES = ("reviewed_memo_v2.md", "revised_memo.md")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Directory to scan for EGAB trace artifact folders.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory that receives internal_traces.jsonl and manifest.")
    return parser.parse_args()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def first_existing(root: Path, names: tuple[str, ...]) -> Path | None:
    for name in names:
        path = root / name
        if path.is_file():
            return path
    return None


def is_trace_dir(path: Path) -> bool:
    return all((path / name).is_file() for name in REQUIRED_TRACE_FILES) and first_existing(path, REVIEWED_MEMO_CANDIDATES) is not None


def discover_trace_dirs(source_root: Path) -> list[Path]:
    if is_trace_dir(source_root):
        return [source_root]
    trace_dirs = {path.parent for name in REQUIRED_TRACE_FILES for path in source_root.rglob(name)}
    return sorted(path for path in trace_dirs if is_trace_dir(path))


def evidence_count(registry: Any) -> int:
    if isinstance(registry, list):
        return len(registry)
    if isinstance(registry, dict) and isinstance(registry.get("evidence_cards"), list):
        return len(registry["evidence_cards"])
    if isinstance(registry, dict) and isinstance(registry.get("items"), list):
        return len(registry["items"])
    return 0


def evidence_ids(registry: Any) -> list[str]:
    if isinstance(registry, dict):
        candidates = registry.get("evidence_cards") or registry.get("items") or []
    else:
        candidates = registry
    if not isinstance(candidates, list):
        return []
    ids: list[str] = []
    for item in candidates:
        if isinstance(item, dict):
            evidence_id = str(item.get("evidence_id") or "").strip()
            if evidence_id and evidence_id not in ids:
                ids.append(evidence_id)
    return ids


def trace_record(trace_dir: Path, source_root: Path) -> dict[str, Any]:
    reviewed_memo_path = first_existing(trace_dir, REVIEWED_MEMO_CANDIDATES)
    assert reviewed_memo_path is not None
    memo = read_text(trace_dir / "memo_for_review.md")
    reviewed_memo = read_text(reviewed_memo_path)
    agent_brief = read_text(trace_dir / "agent_brief.md")
    registry = read_json(trace_dir / "evidence_registry.json")
    coverage = read_json(trace_dir / "coverage_report.json")
    proxy_review = read_json(trace_dir / "proxy_review_response.json")
    relative_dir = trace_dir.resolve().relative_to(source_root.resolve()) if trace_dir.resolve() != source_root.resolve() else Path(trace_dir.name)
    content_hash = short_hash("\n".join([memo, reviewed_memo, agent_brief, json.dumps(registry, sort_keys=True, ensure_ascii=False)]))
    return {
        "contract_version": TRACE_VERSION,
        "trace_id": str(relative_dir).replace("/", "__"),
        "trace_dir": str(trace_dir.resolve()),
        "content_hash": content_hash,
        "artifact_presence": {
            "memo_for_review": bool(memo),
            "reviewed_memo": bool(reviewed_memo),
            "agent_brief": bool(agent_brief),
            "evidence_registry": registry is not None,
            "coverage_report": coverage is not None,
            "proxy_review_response": proxy_review is not None,
        },
        "artifact_lengths": {
            "memo_for_review_chars": len(memo),
            "reviewed_memo_chars": len(reviewed_memo),
            "agent_brief_chars": len(agent_brief),
        },
        "texts": {
            "memo_for_review": memo,
            "reviewed_memo": reviewed_memo,
            "agent_brief": agent_brief,
        },
        "reviewed_memo_file": reviewed_memo_path.name,
        "evidence_count": evidence_count(registry),
        "registry_evidence_ids": evidence_ids(registry),
        "coverage_bucket_count": len(coverage.get("bucket_counts", {})) if isinstance(coverage, dict) else 0,
        "proxy_review_accept": proxy_review.get("accept_memo") if isinstance(proxy_review, dict) else None,
        "recommended_uses": [
            "memo_to_brief_regression",
            "evidence_grounding_regression",
            "brief_constraint_preservation",
        ],
    }


def write_outputs(source_root: Path, output_dir: Path) -> dict[str, Any]:
    traces = [trace_record(path, source_root) for path in discover_trace_dirs(source_root)]
    output_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_dir / "internal_traces.jsonl"
    manifest_path = output_dir / "internal_traces_manifest.json"
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for row in traces:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    manifest = {
        "contract_version": "egab.internal_trace_manifest.v1",
        "status": "ok",
        "source_root": str(source_root.resolve()),
        "trace_count": len(traces),
        "jsonl_path": str(jsonl_path.resolve()),
        "required_trace_files": list(REQUIRED_TRACE_FILES),
        "reviewed_memo_candidates": list(REVIEWED_MEMO_CANDIDATES),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "status": "ok",
        "trace_count": len(traces),
        "internal_traces_jsonl": str(jsonl_path.resolve()),
        "manifest": str(manifest_path.resolve()),
    }


def main() -> int:
    args = parse_args()
    payload = write_outputs(args.source_root.expanduser(), args.output_dir.expanduser())
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
