#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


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
        stripped = raw_line.strip()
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


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_optional_json(path: Path) -> dict[str, object] | None:
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize evidence-guided-agent-briefing task state into bootstrap_state.json.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    question_tree_path = task_root / "question_tree.md"
    coverage_path = task_root / "coverage_matrix.md"
    gap_path = task_root / "gap_audit.md"
    for path in [question_tree_path, coverage_path, gap_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    questions = parse_question_tree(question_tree_path)
    coverage_rows = parse_markdown_table(coverage_path)
    gap_sections = parse_gap_audit(gap_path)
    compile_manifest_path = task_root / "agent_context.compile_manifest.json"
    compile_manifest = load_json(compile_manifest_path) if compile_manifest_path.is_file() else {}
    repair_state_path = task_root / "repair_state.json"
    repair_state = load_json(repair_state_path) if repair_state_path.is_file() else None
    topic_candidate_pool = load_optional_json(task_root / "topic_candidate_pool.json")
    section_candidate_pool = load_optional_json(task_root / "section_candidate_pool.json")
    question_candidate_pool = load_optional_json(task_root / "question_candidate_pool.json")

    closure_counts: dict[str, int] = {}
    blocking_question_ids: list[str] = []
    recommended_actions: list[str] = []
    for row in coverage_rows:
        closure = row.get("closure_status", "unknown")
        closure_counts[closure] = closure_counts.get(closure, 0) + 1
        if row.get("must_answer_for_downstream") == "yes" and closure != "sufficient":
            blocking_question_ids.append(row.get("question_id", ""))
            if row.get("repair_action") and row.get("repair_action") != "none":
                recommended_actions.append(f"{row.get('question_id')}: {row.get('repair_action')}")

    gap_counts = {title: len(items) for title, items in gap_sections.items()}
    repair_summary = {
        "present": repair_state is not None,
        "rounds_completed": 0,
        "questions_needing_repair": 0,
        "simulated_actions": 0,
    }
    if repair_state is not None:
        summary = repair_state.get("summary", {})
        if isinstance(summary, dict):
            repair_summary.update(
                {
                    "rounds_completed": int(summary.get("rounds_completed", 0)),
                    "questions_needing_repair": int(summary.get("questions_needing_repair", 0)),
                    "simulated_actions": int(summary.get("simulated_actions", 0)),
                }
            )

    downstream_use = str(compile_manifest.get("downstream_use", "unknown"))
    ready_for_execution = (
        downstream_use in {"ready", "ready_with_unreviewed_override"}
        and not blocking_question_ids
        and repair_summary["questions_needing_repair"] == 0
    )
    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "source_mode": compile_manifest.get("source_mode", "v2.1"),
        "question_summary": {
            "total_questions": len(questions),
            "mandatory_questions": sum(1 for question in questions if question.get("must_answer_for_downstream") == "yes"),
            "bucket_counts": {
                bucket: sum(1 for question in questions if question.get("bucket") == bucket)
                for bucket in sorted({question.get("bucket", "") for question in questions})
            },
        },
        "coverage_summary": {
            "total_rows": len(coverage_rows),
            "closure_counts": closure_counts,
            "blocking_question_ids": blocking_question_ids,
        },
        "gap_summary": {
            "section_counts": gap_counts,
            "nonempty_sections": sorted([title for title, items in gap_sections.items() if items]),
        },
        "repair_summary": repair_summary,
        "downstream_readiness_hints": {
            "downstream_use": downstream_use,
            "ready_for_execution": ready_for_execution,
            "blocking_question_ids": blocking_question_ids,
            "recommended_actions": recommended_actions,
        },
    }
    if topic_candidate_pool or section_candidate_pool or question_candidate_pool:
        topic_summary = topic_candidate_pool.get("summary", {}) if isinstance(topic_candidate_pool, dict) else {}
        section_entries = section_candidate_pool.get("sections", []) if isinstance(section_candidate_pool, dict) else []
        question_entries = question_candidate_pool.get("questions", []) if isinstance(question_candidate_pool, dict) else []
        question_summary = question_candidate_pool.get("summary", {}) if isinstance(question_candidate_pool, dict) else {}
        payload["candidate_pool_summary"] = {
            "topic_candidate_count": int(topic_summary.get("candidate_count", 0)),
            "sections_with_candidates": sum(
                1
                for item in section_entries
                if isinstance(item, dict) and int(item.get("candidate_count", 0)) > 0
            ),
            "questions_with_candidates": sum(
                1
                for item in question_entries
                if isinstance(item, dict) and int(item.get("candidate_count", 0)) > 0
            ),
            "zero_candidate_question_ids": list(question_summary.get("zero_candidate_question_ids", [])),
        }

    output_path = task_root / "bootstrap_state.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
