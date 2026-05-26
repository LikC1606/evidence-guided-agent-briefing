#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


CANONICAL_BUCKETS = [
    "route",
    "benchmark",
    "metric",
    "baseline",
    "failure_mode",
    "claim_boundary",
]
MANDATORY_BUCKETS = {"route", "benchmark", "metric"}
REQUIRED_FIELDS = [
    "question_id",
    "bucket",
    "decision_target",
    "question_text",
    "must_answer_for_downstream",
    "evidence_sufficiency_rule",
    "notes",
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_summary_section(text: str) -> tuple[list[str], dict[str, str]]:
    merge_hints: list[str] = []
    bucket_strengths: dict[str, str] = {}
    current_key: str | None = None
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped == "## Questions":
            break
        if stripped.startswith("- merge_hints:"):
            value = stripped.split(":", 1)[1].strip()
            if value:
                merge_hints.append(value)
            current_key = "merge_hints"
            continue
        if stripped.startswith("- bucket_strengths:"):
            current_key = "bucket_strengths"
            continue
        if current_key == "merge_hints" and stripped.startswith("- "):
            merge_hints.append(stripped[2:].strip())
            continue
        if current_key == "bucket_strengths" and stripped.startswith("- ") and ":" in stripped:
            bucket, value = stripped[2:].split(":", 1)
            bucket_strengths[bucket.strip()] = value.strip()
    return merge_hints, bucket_strengths


def parse_questions(text: str) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    in_questions = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped == "## Questions":
            in_questions = True
            continue
        if not in_questions:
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


def validate_question(question: dict[str, str], candidate_id: str) -> None:
    for field in REQUIRED_FIELDS:
        if not question.get(field, "").strip():
            raise ValueError(f"{candidate_id}: missing required field '{field}'")
    if question["bucket"] not in CANONICAL_BUCKETS:
        raise ValueError(f"{candidate_id}: invalid bucket '{question['bucket']}'")


def candidate_sort_key(score_entry: dict[str, object], candidate_id: str) -> tuple[int, str]:
    total = int(score_entry.get("total_score", 0))
    return (-total, candidate_id)


def question_priority(score_entry: dict[str, object], candidate_id: str, question_id: str) -> tuple[int, str, str]:
    total = int(score_entry.get("total_score", 0))
    return (-total, candidate_id, question_id)


def load_candidates(task_root: Path) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]]]:
    candidates_dir = task_root / "question_tree_candidates"
    score_path = candidates_dir / "candidate_scores.json"
    if not score_path.is_file():
        raise FileNotFoundError(f"missing candidate scores: {score_path}")

    scores = json.loads(read_text(score_path))
    score_map = {
        str(entry["candidate_id"]): entry
        for entry in scores.get("candidates", [])
    }
    if not score_map:
        raise ValueError("candidate_scores.json contains no candidates")

    candidate_map: dict[str, dict[str, object]] = {}
    for path in sorted(candidates_dir.glob("candidate_*.md")):
        candidate_id = path.stem
        text = read_text(path)
        merge_hints, bucket_strengths = parse_summary_section(text)
        questions = parse_questions(text)
        for question in questions:
            validate_question(question, candidate_id)
        candidate_map[candidate_id] = {
            "path": path,
            "questions": questions,
            "merge_hints": merge_hints,
            "bucket_strengths": bucket_strengths,
        }

    candidate_ids = set(candidate_map)
    score_ids = set(score_map)
    missing_score_ids = sorted(candidate_ids - score_ids)
    if missing_score_ids:
        raise ValueError(f"missing score entry for candidates: {', '.join(missing_score_ids)}")
    extra_score_ids = sorted(score_ids - candidate_ids)
    if extra_score_ids:
        raise ValueError(f"extra score entry for missing candidates: {', '.join(extra_score_ids)}")
    return candidate_map, score_map


def select_questions(
    candidate_map: dict[str, dict[str, object]],
    score_map: dict[str, dict[str, object]],
) -> list[dict[str, str]]:
    selected: list[dict[str, str]] = []
    for bucket in CANONICAL_BUCKETS:
        options: list[tuple[tuple[int, int, int, int, str], dict[str, str], str]] = []
        for candidate_id in sorted(candidate_map):
            candidate = candidate_map[candidate_id]
            score_entry = score_map.get(candidate_id, {})
            for question in list(candidate["questions"]):
                if question["bucket"] != bucket:
                    continue
                options.append(
                    (
                        question_priority(score_entry, candidate_id, question["question_id"]),
                        question,
                        candidate_id,
                    )
                )
        if not options:
            raise ValueError(f"missing bucket across candidates: {bucket}")

        _, question, candidate_id = sorted(options, key=lambda item: item[0])[0]
        merged = dict(question)
        if bucket in MANDATORY_BUCKETS:
            merged["must_answer_for_downstream"] = "yes"
        notes = merged["notes"]
        merged["notes"] = f"{notes}; merged_from: {candidate_id}"
        selected.append(merged)
    return selected


def validate_selected_questions(selected: list[dict[str, str]]) -> None:
    buckets = [question["bucket"] for question in selected]
    missing_buckets = [bucket for bucket in CANONICAL_BUCKETS if bucket not in buckets]
    if missing_buckets:
        raise ValueError(f"missing bucket across candidates: {', '.join(missing_buckets)}")

    question_ids = [question["question_id"] for question in selected]
    if len(question_ids) != len(set(question_ids)):
        raise ValueError("duplicate selected question_id detected")

    for question in selected:
        for field in REQUIRED_FIELDS:
            if not question.get(field, "").strip():
                raise ValueError(f"selected question missing required field '{field}'")


def render_merged_tree(selected: list[dict[str, str]], merged_hints: list[str]) -> str:
    lines = [
        "# Question Tree Merged",
        "",
        "Deterministic merge of scored question-tree candidates for downstream planning.",
        "",
    ]
    if merged_hints:
        lines.extend(["## Merge Notes", ""])
        for hint in merged_hints:
            lines.append(f"- {hint}")
        lines.extend(["", "## Questions", ""])
    else:
        lines.extend(["## Questions", ""])

    for question in selected:
        for field in REQUIRED_FIELDS:
            prefix = "- " if field == "question_id" else "  "
            lines.append(f"{prefix}{field}: {question[field]}")
    lines.append("")
    return "\n".join(lines)


def render_report(
    selected: list[dict[str, str]],
    candidate_map: dict[str, dict[str, object]],
    score_map: dict[str, dict[str, object]],
) -> str:
    lines = [
        "# Merge Report",
        "",
        "## Selected Buckets",
        "",
    ]
    for question in selected:
        bucket = question["bucket"]
        candidate_id = question["notes"].rsplit("merged_from:", 1)[1].strip()
        score_entry = score_map.get(candidate_id, {})
        lines.extend(
            [
                f"- bucket: {bucket}",
                f"  selected_from: {candidate_id}",
                f"  total_score: {score_entry.get('total_score', 0)}",
                f"  question_id: {question['question_id']}",
                f"  question_text: {question['question_text']}",
            ]
        )

    lines.extend(["", "## Candidate Hints", ""])
    for candidate_id in sorted(candidate_map, key=lambda item: candidate_sort_key(score_map.get(item, {}), item)):
        candidate = candidate_map[candidate_id]
        score_entry = score_map.get(candidate_id, {})
        lines.append(f"- {candidate_id}: total_score={score_entry.get('total_score', 0)}")
        for hint in list(candidate.get("merge_hints", [])):
            lines.append(f"  - {hint}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Merge scored question-tree candidates deterministically.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--deterministic-seed", default=None)
    args = parser.parse_args(argv[1:])

    task_root = args.task_root
    try:
        candidate_map, score_map = load_candidates(task_root)
        merged_hints: list[str] = []
        for candidate_id in sorted(candidate_map, key=lambda item: candidate_sort_key(score_map.get(item, {}), item)):
            merged_hints.extend(list(candidate_map[candidate_id].get("merge_hints", [])))
        selected = select_questions(candidate_map, score_map)
        validate_selected_questions(selected)
    except (FileNotFoundError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1

    merged_path = task_root / "question_tree_merged.md"
    report_path = task_root / "question_tree_candidates" / "merge_report.md"
    merged_path.write_text(render_merged_tree(selected, merged_hints), encoding="utf-8")
    report_path.write_text(render_report(selected, candidate_map, score_map), encoding="utf-8")
    print(json.dumps({"status": "ok", "output": str(merged_path), "report": str(report_path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
