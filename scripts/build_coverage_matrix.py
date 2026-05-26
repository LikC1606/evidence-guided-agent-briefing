#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_question_tree(path: Path) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("- question_id:"):
            if current:
                questions.append(current)
            current = {"question_id": stripped.split(":", 1)[1].strip()}
            continue
        if current is None:
            continue
        if ":" in stripped:
            key, value = stripped.split(":", 1)
            current[key.strip()] = value.strip()

    if current:
        questions.append(current)
    return questions


def load_registry(path: Path) -> list[dict[str, object]]:
    return json.loads(path.read_text(encoding="utf-8"))


def classify_closure(question: dict[str, str], matches: list[dict[str, object]]) -> tuple[str, str]:
    if not matches:
        return "open", "run targeted retrieval for this question"

    has_recent = any(entry.get("recency_flag") == "recent" for entry in matches)
    has_direct_benchmark = any(entry.get("benchmark_match_level") == "direct" for entry in matches)
    has_direct_metric = any(entry.get("metric_match_level") == "direct" for entry in matches)
    has_conflict = any(bool(entry.get("contradicts_claims")) for entry in matches)

    if has_recent and has_direct_benchmark and has_direct_metric:
        action = "record contradiction and qualify recommendation" if has_conflict else "none"
        return "sufficient", action

    if has_conflict:
        return "partial", "inspect contradiction and add qualifying evidence"

    if not has_recent:
        return "partial", "run recency sweep for this question"

    return "partial", "add direct benchmark/metric matched evidence"


def render_matrix(rows: list[dict[str, object]]) -> str:
    lines = [
        "# Coverage Matrix",
        "",
        "| question_id | bucket | must_answer_for_downstream | retrieved_papers_count | retained_evidence_count | conflicting_evidence_count | latest_paper_covered | negative_evidence_covered | benchmark_specific_covered | closure_status | repair_action |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| {question_id} | {bucket} | {must_answer_for_downstream} | {retrieved_papers_count} | {retained_evidence_count} | {conflicting_evidence_count} | {latest_paper_covered} | {negative_evidence_covered} | {benchmark_specific_covered} | {closure_status} | {repair_action} |".format(
                **row
            )
        )
    lines.append("")
    return "\n".join(lines)


def build_rows(questions: list[dict[str, str]], registry: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for question in questions:
        question_id = question.get("question_id", "")
        matches = [entry for entry in registry if question_id in entry.get("question_ids", [])]
        closure_status, repair_action = classify_closure(question, matches)
        conflicting_evidence_count = sum(1 for entry in matches if entry.get("contradicts_claims"))
        latest_paper_covered = "yes" if any(entry.get("recency_flag") == "recent" for entry in matches) else "no"
        negative_evidence_covered = "yes" if conflicting_evidence_count > 0 else "no"
        benchmark_specific_covered = (
            "yes" if any(entry.get("benchmark_match_level") == "direct" for entry in matches) else "partial" if matches else "no"
        )
        rows.append(
            {
                "question_id": question_id,
                "bucket": question.get("bucket", ""),
                "must_answer_for_downstream": question.get("must_answer_for_downstream", ""),
                "retrieved_papers_count": len(matches),
                "retained_evidence_count": len(matches),
                "conflicting_evidence_count": conflicting_evidence_count,
                "latest_paper_covered": latest_paper_covered,
                "negative_evidence_covered": negative_evidence_covered,
                "benchmark_specific_covered": benchmark_specific_covered,
                "closure_status": closure_status,
                "repair_action": repair_action,
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Build coverage matrix from question tree and evidence registry.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    question_tree_path = task_root / "question_tree.md"
    registry_path = task_root / "evidence_registry.json"
    if not question_tree_path.is_file():
        raise SystemExit(f"Missing question tree: {question_tree_path}")
    if not registry_path.is_file():
        raise SystemExit(f"Missing evidence registry: {registry_path}")

    questions = parse_question_tree(question_tree_path)
    registry = load_registry(registry_path)
    rows = build_rows(questions, registry)

    matrix_path = task_root / "coverage_matrix.md"
    matrix_path.write_text(render_matrix(rows), encoding="utf-8")

    print(f"Wrote: {matrix_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
