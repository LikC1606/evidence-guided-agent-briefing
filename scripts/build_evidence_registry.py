#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_FIELDS = [
    "evidence_id",
    "paper_id",
    "citation",
    "question_ids",
    "primary_bucket",
    "secondary_buckets",
    "question",
    "core_finding",
    "benchmark",
    "metric",
    "route_implication",
    "failure_implication",
    "claim_implication",
    "supports_claims",
    "contradicts_claims",
    "benchmark_match_level",
    "metric_match_level",
    "transfer_risk",
    "recency_flag",
    "source_type",
    "confidence",
    "review_status",
]


def parse_scalar(value: str):
    text = value.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [part.strip().strip("'\"") for part in inner.split(",")]
    return text.strip("'\"")


def parse_card(path: Path) -> dict[str, object]:
    entry: dict[str, object] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ": " not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key in REQUIRED_FIELDS:
            entry[key] = parse_scalar(value)

    for field in REQUIRED_FIELDS:
        if field not in entry:
            entry[field] = [] if field in {"question_ids", "secondary_buckets", "supports_claims", "contradicts_claims"} else ""

    if not isinstance(entry["question_ids"], list):
        entry["question_ids"] = [entry["question_ids"]] if entry["question_ids"] else []
    if not isinstance(entry["secondary_buckets"], list):
        entry["secondary_buckets"] = [entry["secondary_buckets"]] if entry["secondary_buckets"] else []
    if not isinstance(entry["supports_claims"], list):
        entry["supports_claims"] = [entry["supports_claims"]] if entry["supports_claims"] else []
    if not isinstance(entry["contradicts_claims"], list):
        entry["contradicts_claims"] = [entry["contradicts_claims"]] if entry["contradicts_claims"] else []

    return entry


def validate_entries(entries: list[dict[str, object]]) -> list[str]:
    errors: list[str] = []
    ids = [str(entry.get("evidence_id", "")) for entry in entries]
    if any(not value for value in ids):
        errors.append("every retained card requires evidence_id")
    if len(ids) != len(set(ids)):
        errors.append("duplicate evidence_id")
    if any(entry.get("review_status") != "accepted" for entry in entries):
        errors.append("registry accepts only review_status=accepted cards")
    return errors


def render_summary(entries: list[dict[str, object]]) -> str:
    lines = [
        "# Evidence Registry",
        "",
        "Generated from `evidence_cards/*.md`.",
        "",
        "| evidence_id | paper_id | primary_bucket | question_ids | supports_claims | confidence |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for entry in entries:
        question_ids = ", ".join(entry["question_ids"])
        supports_claims = ", ".join(entry["supports_claims"])
        lines.append(
            f"| {entry['evidence_id']} | {entry['paper_id']} | {entry['primary_bucket']} | {question_ids} | {supports_claims} | {entry['confidence']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build evidence registry from retained evidence cards.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    cards_dir = task_root / "evidence_cards"
    if not cards_dir.is_dir():
        raise SystemExit(f"Missing evidence_cards directory: {cards_dir}")

    entries = [parse_card(path) for path in sorted(cards_dir.glob("*.md")) if path.name != "README.md"]
    errors = validate_entries(entries)
    if errors:
        raise SystemExit("; ".join(errors))

    registry_path = task_root / "evidence_registry.json"
    registry_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    summary_path = task_root / "evidence_registry.md"
    summary_path.write_text(render_summary(entries), encoding="utf-8")

    print(f"Wrote: {registry_path}")
    print(f"Wrote: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
