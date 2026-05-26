#!/usr/bin/env python3
"""Draft unreviewed evidence cards from retrieval candidates.

The script creates triage scaffolds only. A draft card is not retained evidence
until a human or proxy reviewer edits the card and changes `review_status`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SKIP_STATUSES = {"too_thin"}
LIST_FIELDS = {"question_ids", "secondary_buckets", "supports_claims", "contradicts_claims"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            records.append(payload)
    return records


def slugify(text: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:70]
    return slug or fallback


def stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def quality_by_round(task_root: Path, allow_thin: bool) -> dict[tuple[int, str], dict[str, Any]] | None:
    payload = read_json(task_root / "retrieval" / "retrieval_quality_report.json") or {}
    if not payload:
        return None
    mapping: dict[tuple[int, str], dict[str, Any]] = {}
    for item in payload.get("rounds", []):
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "")
        if not allow_thin and status in SKIP_STATUSES:
            continue
        key = (int(item.get("round_index") or 0), str(item.get("query") or ""))
        mapping[key] = item
    return mapping


def load_nonpaper_records(task_root: Path) -> list[dict[str, Any]]:
    payload = read_json(task_root / "retrieval" / "nonpaper_sources" / "nonpaper_sources.json") or {}
    records = payload.get("records", [])
    return [item for item in records if isinstance(item, dict)]


def source_key(record: dict[str, Any]) -> str:
    return str(record.get("doi") or record.get("url") or record.get("title") or record.get("source_id") or "")


def dedupe(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for record in records:
        key = source_key(record)
        if not key:
            key = json.dumps(record, sort_keys=True, ensure_ascii=False)
        norm = re.sub(r"\W+", " ", key.lower()).strip()
        if norm in seen:
            continue
        seen.add(norm)
        out.append(record)
    return out


def as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value in (None, ""):
        return []
    return [str(value)]


def infer_question_id(record: dict[str, Any]) -> str:
    bucket = str(record.get("bucket") or record.get("primary_bucket") or record.get("source_type") or "source")
    return f"q-{slugify(bucket, 'source')}"


def citation(record: dict[str, Any]) -> str:
    title = str(record.get("title") or "<untitled>")
    year = str(record.get("year") or "")
    venue = str(record.get("venue") or record.get("source_type") or "")
    authors = as_list(record.get("authors"))
    lead = authors[0] if authors else str(record.get("source_id") or record.get("provider") or "Unknown source")
    parts = [lead]
    if year:
        parts.append(year)
    parts.append(title)
    if venue:
        parts.append(venue)
    return ", ".join(part for part in parts if part)


def record_to_card(record: dict[str, Any], task_context: dict[str, Any], quality: dict[str, Any] | None) -> dict[str, Any]:
    text = str(record.get("abstract") or record.get("summary_excerpt") or "")
    source_type = str(record.get("source_type") or "unknown")
    evidence_type = str(record.get("evidence_type") or "retrieval_candidate")
    bucket = str(record.get("bucket") or record.get("candidate_role") or source_type or "route")
    source = source_key(record)
    paper_id = stable_id("egab", source or citation(record))
    quality_status = str((quality or {}).get("status") or "unknown")
    return {
        "paper_id": paper_id,
        "citation": citation(record),
        "question_ids": [infer_question_id(record)],
        "primary_bucket": bucket,
        "secondary_buckets": [evidence_type] if evidence_type and evidence_type != bucket else [],
        "question": str(record.get("query") or task_context.get("task_objective") or "<reviewer: fill concrete question>"),
        "core_finding": text[:600] or "<reviewer: read source and fill finding>",
        "benchmark": str(task_context.get("benchmark") or "<reviewer: fill benchmark match>"),
        "metric": str(task_context.get("metric") or "<reviewer: fill metric match>"),
        "route_implication": "<draft: decide whether this source changes route priority>",
        "failure_implication": "<draft: identify caveat, limitation, or implementation hazard>",
        "claim_implication": "Unreviewed retrieval candidate; supports no endpoint claim until triaged.",
        "supports_claims": [],
        "contradicts_claims": [],
        "benchmark_match_level": "unreviewed",
        "metric_match_level": "unreviewed",
        "transfer_risk": "unreviewed",
        "recency_flag": "unknown",
        "source_type": source_type,
        "confidence": "unreviewed",
        "review_status": "draft_unreviewed",
        "candidate_url": str(record.get("url") or ""),
        "candidate_pdf_url": str(record.get("pdf_url") or ""),
        "retrieval_provider": str(record.get("provider") or ""),
        "retrieval_round": str(record.get("round_index") or ""),
        "retrieval_query": str(record.get("query") or ""),
        "retrieval_quality_status": quality_status,
        "created_at": utc_now(),
    }


def render_card(card: dict[str, Any]) -> str:
    lines = [
        "# Draft Evidence Card",
        "",
        "This is an unreviewed draft generated from retrieval candidates. It is not retained evidence until reviewed.",
        "",
    ]
    for key, value in card.items():
        if key in LIST_FIELDS:
            rendered = "[" + ", ".join(json.dumps(item, ensure_ascii=False) for item in value) + "]"
        else:
            rendered = str(value).replace("\n", " ").strip()
        lines.append(f"{key}: {rendered}")
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--max-cards", type=int, default=24)
    parser.add_argument("--output-dir", default="evidence_cards/drafts")
    parser.add_argument("--include-thin", action="store_true", help="Also draft cards from too_thin retrieval rounds.")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    task_root = args.task_root.expanduser().resolve()
    task_context = read_json(task_root / "task_context.json") or {}
    task_context = task_context if isinstance(task_context, dict) else {}
    quality_map = quality_by_round(task_root, allow_thin=args.include_thin)

    records: list[dict[str, Any]] = []
    for record in read_jsonl(task_root / "retrieval" / "raw_results.jsonl"):
        key = (int(record.get("round_index") or 0), str(record.get("query") or ""))
        if quality_map is not None and key not in quality_map:
            continue
        record["_retrieval_quality"] = quality_map.get(key) if quality_map is not None else None
        records.append(record)
    for record in load_nonpaper_records(task_root):
        record["_retrieval_quality"] = None
        records.append(record)

    records = dedupe(records)[: max(0, args.max_cards)]
    output_dir = task_root / args.output_dir
    if output_dir.exists() and any(output_dir.glob("*.md")) and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite existing draft cards in {output_dir}; use --overwrite")
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "generated_at": utc_now(),
        "review_status": "draft_unreviewed",
        "card_count": len(records),
        "output_dir": str(output_dir),
        "include_thin": bool(args.include_thin),
        "cards": [],
    }
    for index, record in enumerate(records, start=1):
        card = record_to_card(record, task_context, record.get("_retrieval_quality"))
        title_slug = slugify(str(record.get("title") or record.get("source_id") or card["paper_id"]), card["paper_id"])
        path = output_dir / f"{index:03d}-{title_slug}.md"
        path.write_text(render_card(card), encoding="utf-8")
        manifest["cards"].append({"path": str(path), "paper_id": card["paper_id"], "review_status": card["review_status"]})

    manifest_path = output_dir / "draft_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "card_count": len(records), "manifest": str(manifest_path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
