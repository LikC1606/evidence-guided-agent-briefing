#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MANDATORY_YES_BUCKETS = {"route", "benchmark", "metric"}
CANONICAL_BUCKETS = {"route", "benchmark", "metric", "baseline", "failure_mode", "claim_boundary"}

REQUIRED_KEYS = [
    "question_id",
    "bucket",
    "decision_target",
    "question_text",
    "must_answer_for_downstream",
    "evidence_sufficiency_rule",
    "notes",
]


def parse_questions(path: Path) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("- question_id:"):
            if current:
                questions.append(current)
            current = {"question_id": stripped.split(":", 1)[1].strip()}
            continue
        if current is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            current[key.strip()] = value.strip()
    if current:
        questions.append(current)
    return questions


def has_placeholder(value: str) -> bool:
    return bool(re.search(r"<[^>]+>", value))


def parse_list_scalar(value: str) -> list[str]:
    text = value.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [part.strip().strip("'\"") for part in inner.split(",")]
    return [text] if text else []


def parse_evidence_card_question_ids(cards_dir: Path) -> set[str]:
    question_ids: set[str] = set()
    if not cards_dir.is_dir():
        return question_ids
    for path in sorted(cards_dir.glob("*.md")):
        if path.name == "README.md":
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line.startswith("question_ids:"):
                _, value = line.split(":", 1)
                question_ids.update(parse_list_scalar(value))
    return question_ids


def parse_coverage_question_ids(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 3:
        return set()
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    try:
        idx = headers.index("question_id")
    except ValueError:
        return set()
    values = set()
    for line in table_lines[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if idx < len(cells):
            values.add(cells[idx])
    return values


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Validate question_tree.md for v2.1 bootstrap.")
    parser.add_argument("question_tree_path", type=Path)
    args = parser.parse_args(argv[1:])

    path = args.question_tree_path
    if not path.is_file():
        print(f"missing question tree: {path}", file=sys.stderr)
        return 2

    questions = parse_questions(path)
    if not questions:
        print("question tree contains no questions", file=sys.stderr)
        return 1

    question_ids: list[str] = []
    bucket_counts: dict[str, int] = {}
    mandatory_yes_buckets: set[str] = set()
    for question in questions:
        for key in REQUIRED_KEYS:
            value = question.get(key, "")
            if not value:
                print(f"missing required field: {key}", file=sys.stderr)
                return 1
            if has_placeholder(value):
                print(f"placeholder detected in field: {key}", file=sys.stderr)
                return 1
        question_id = question["question_id"]
        bucket = question["bucket"]
        if bucket not in CANONICAL_BUCKETS:
            print(f"invalid bucket: {bucket}", file=sys.stderr)
            return 1
        question_ids.append(question_id)
        bucket_counts[bucket] = bucket_counts.get(bucket, 0) + 1
        if question.get("must_answer_for_downstream") == "yes":
            mandatory_yes_buckets.add(bucket)

    if len(question_ids) != len(set(question_ids)):
        print("duplicate question_id detected", file=sys.stderr)
        return 1

    duplicate_buckets = [bucket for bucket, count in bucket_counts.items() if count > 1]
    if duplicate_buckets:
        print(f"duplicate bucket detected: {', '.join(sorted(duplicate_buckets))}", file=sys.stderr)
        return 1

    missing_mandatory = sorted(MANDATORY_YES_BUCKETS - mandatory_yes_buckets)
    if missing_mandatory:
        print(f"mandatory downstream buckets missing or not marked yes: {', '.join(missing_mandatory)}", file=sys.stderr)
        return 1

    task_root = path.parent
    known_question_ids = set(question_ids)
    evidence_question_ids = parse_evidence_card_question_ids(task_root / "evidence_cards")
    unknown_evidence_ids = sorted(evidence_question_ids - known_question_ids)
    if unknown_evidence_ids:
        print(f"evidence_cards question_ids missing from question_tree: {', '.join(unknown_evidence_ids)}", file=sys.stderr)
        return 1

    coverage_question_ids = parse_coverage_question_ids(task_root / "coverage_matrix.md")
    if coverage_question_ids:
        extra_coverage_ids = sorted(coverage_question_ids - known_question_ids)
        missing_coverage_ids = sorted(known_question_ids - coverage_question_ids)
        if extra_coverage_ids or missing_coverage_ids:
            problems = []
            if extra_coverage_ids:
                problems.append(f"extra ids: {', '.join(extra_coverage_ids)}")
            if missing_coverage_ids:
                problems.append(f"missing ids: {', '.join(missing_coverage_ids)}")
            print(f"coverage matrix question_id mismatch ({'; '.join(problems)})", file=sys.stderr)
            return 1

    print(json.dumps({"status": "ok", "question_count": len(questions)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
