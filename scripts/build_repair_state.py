#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_question_tree(path: Path) -> list[dict[str, str]]:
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


def parse_markdown_table(path: Path) -> list[dict[str, str]]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 3:
        return []
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in table_lines[2:]:
        values = [cell.strip() for cell in line.strip("|").split("|")]
        if len(values) == len(headers):
            rows.append(dict(zip(headers, values)))
    return rows


def parse_gap_audit(path: Path) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if stripped.startswith("### "):
            current = stripped[4:].strip()
            sections[current] = []
            continue
        if current and stripped.startswith("- ") and stripped != "- none":
            sections[current].append(stripped[2:].strip())
    return sections


def parse_int(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0


def gap_sections_for_question(question_id: str, sections: dict[str, list[str]]) -> list[str]:
    matched: list[str] = []
    for title, items in sections.items():
        for item in items:
            if item.startswith(f"{question_id}:"):
                matched.append(title)
                break
    return matched


def recommended_repair_types(row: dict[str, str]) -> list[str]:
    bucket = row.get("bucket", "")
    closure = row.get("closure_status", "")
    repair_types: list[str] = []
    if row.get("latest_paper_covered") != "yes":
        repair_types.append("recency_refresh_placeholder")
    if bucket == "metric" and closure != "sufficient":
        repair_types.append("metric_alignment_check")
    elif bucket == "route" and closure != "sufficient":
        repair_types.append("route_support_check")
    elif bucket == "benchmark" and row.get("benchmark_specific_covered") != "yes":
        repair_types.append("benchmark_alignment_check")
    if parse_int(row.get("conflicting_evidence_count", "0")) > 0:
        repair_types.append("contradiction_review")
    if closure == "open" and not repair_types:
        repair_types.append("targeted_retrieval_placeholder")
    return repair_types


def build_question_entries(
    questions: list[dict[str, str]],
    coverage_rows: list[dict[str, str]],
    gap_sections: dict[str, list[str]],
    existing_state: dict[str, object],
) -> list[dict[str, object]]:
    coverage_by_id = {row["question_id"]: row for row in coverage_rows}
    existing_questions = {
        item["question_id"]: item
        for item in existing_state.get("questions", [])
        if isinstance(item, dict) and "question_id" in item
    }
    entries: list[dict[str, object]] = []
    for question in questions:
        question_id = question.get("question_id", "")
        row = coverage_by_id.get(question_id, {})
        previous = existing_questions.get(question_id, {})
        repairs = recommended_repair_types(row)
        status = "needs_repair" if repairs else "sufficient"
        entries.append(
            {
                "question_id": question_id,
                "bucket": question.get("bucket", ""),
                "must_answer_for_downstream": question.get("must_answer_for_downstream", ""),
                "closure_status": row.get("closure_status", "unknown"),
                "repair_action": row.get("repair_action", ""),
                "retained_evidence_count": parse_int(row.get("retained_evidence_count", "0")),
                "conflicting_evidence_count": parse_int(row.get("conflicting_evidence_count", "0")),
                "gap_sections": gap_sections_for_question(question_id, gap_sections),
                "recommended_repair_types": repairs,
                "status": status,
                "last_action_status": previous.get("last_action_status", "not_started"),
                "last_round_index": previous.get("last_round_index", 0),
            }
        )
    return entries


def summarize(entries: list[dict[str, object]], rounds: list[dict[str, object]]) -> dict[str, int]:
    needing_repair = [entry for entry in entries if entry["status"] == "needs_repair"]
    mandatory_repair = [entry for entry in needing_repair if entry["must_answer_for_downstream"] == "yes"]
    simulated_actions = sum(int(round_entry.get("simulated_actions", 0)) for round_entry in rounds)
    return {
        "total_questions": len(entries),
        "questions_needing_repair": len(needing_repair),
        "mandatory_questions_needing_repair": len(mandatory_repair),
        "rounds_completed": len(rounds),
        "simulated_actions": simulated_actions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build repair_state.json from question-tree coverage artifacts.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    question_tree_path = task_root / "question_tree.md"
    coverage_path = task_root / "coverage_matrix.md"
    gap_path = task_root / "gap_audit.md"
    registry_path = task_root / "evidence_registry.json"
    for path in [question_tree_path, coverage_path, gap_path, registry_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    existing_path = task_root / "repair_state.json"
    existing_state = read_json(existing_path) if existing_path.is_file() else {}
    rounds = existing_state.get("rounds", []) if isinstance(existing_state, dict) else []
    if not isinstance(rounds, list):
        rounds = []

    questions = parse_question_tree(question_tree_path)
    coverage_rows = parse_markdown_table(coverage_path)
    gap_sections = parse_gap_audit(gap_path)
    entries = build_question_entries(questions, coverage_rows, gap_sections, existing_state if isinstance(existing_state, dict) else {})

    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "generated_from": {
            "question_tree_md": str(question_tree_path),
            "coverage_matrix_md": str(coverage_path),
            "gap_audit_md": str(gap_path),
            "evidence_registry_json": str(registry_path),
        },
        "questions": entries,
        "rounds": rounds,
    }
    payload["summary"] = summarize(entries, rounds)

    output_path = task_root / "repair_state.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
