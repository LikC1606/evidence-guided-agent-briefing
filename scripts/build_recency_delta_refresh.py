#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from collections import defaultdict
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


def load_json_list(path: Path) -> list[dict[str, object]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise SystemExit(f"Expected list JSON: {path}")
    return [item for item in payload if isinstance(item, dict)]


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


def render_report(
    question_rows: list[dict[str, object]],
    summary: dict[str, object],
) -> str:
    lines = [
        "# Recent Delta Report",
        "",
        "This report summarizes recency freshness from current local retained evidence only.",
        "It does not fabricate new retrieval. It only marks where a fresh external refresh should be considered before downstream compile or publish.",
        "",
        "## Summary",
        "",
        f"- total_questions: `{summary['total_questions']}`",
        f"- questions_with_recent_evidence: `{summary['questions_with_recent_evidence']}`",
        f"- questions_needing_recency_refresh: `{summary['questions_needing_recency_refresh']}`",
        f"- mandatory_questions_needing_recency_refresh: `{summary['mandatory_questions_needing_recency_refresh']}`",
        "",
        "## Question-level status",
        "",
        "| question_id | bucket | mandatory | retained_evidence | recent_evidence | stale_evidence | recency_status | suggested_action |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in question_rows:
        lines.append(
            f"| {row['question_id']} | {row['bucket']} | {row['must_answer_for_downstream']} | "
            f"{row['retained_evidence_count']} | {row['recent_evidence_count']} | {row['stale_evidence_count']} | "
            f"{row['recency_status']} | {row['suggested_action']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build recency delta refresh artifacts from local question/evidence state.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    question_tree_path = task_root / "question_tree.md"
    registry_path = task_root / "evidence_registry.json"
    coverage_path = task_root / "coverage_matrix.md"
    for path in [question_tree_path, registry_path, coverage_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    questions = parse_question_tree(question_tree_path)
    registry = load_json_list(registry_path)
    coverage_rows = parse_markdown_table(coverage_path)
    coverage_by_qid = {row.get("question_id", ""): row for row in coverage_rows}

    evidence_by_question: dict[str, list[dict[str, object]]] = defaultdict(list)
    for entry in registry:
        for question_id in entry.get("question_ids", []):
            evidence_by_question[str(question_id)].append(entry)

    question_rows: list[dict[str, object]] = []
    for question in questions:
        question_id = str(question.get("question_id", ""))
        evidence = evidence_by_question.get(question_id, [])
        recent_count = sum(1 for item in evidence if str(item.get("recency_flag", "")) == "recent")
        stale_count = sum(1 for item in evidence if str(item.get("recency_flag", "")) == "stale")
        retained_count = len(evidence)
        mandatory = str(question.get("must_answer_for_downstream", ""))
        coverage = coverage_by_qid.get(question_id, {})
        if retained_count == 0:
            recency_status = "no_evidence"
            suggested_action = "retrieve evidence before any recency conclusion"
        elif recent_count > 0:
            recency_status = "fresh"
            suggested_action = "none"
        else:
            recency_status = "needs_refresh"
            suggested_action = "run recency delta refresh before downstream compile"
        question_rows.append(
            {
                "question_id": question_id,
                "bucket": question.get("bucket", ""),
                "must_answer_for_downstream": mandatory,
                "retained_evidence_count": retained_count,
                "recent_evidence_count": recent_count,
                "stale_evidence_count": stale_count,
                "closure_status": coverage.get("closure_status", "unknown"),
                "recency_status": recency_status,
                "suggested_action": suggested_action,
            }
        )

    summary = {
        "total_questions": len(question_rows),
        "questions_with_recent_evidence": sum(1 for row in question_rows if row["recency_status"] == "fresh"),
        "questions_needing_recency_refresh": sum(1 for row in question_rows if row["recency_status"] == "needs_refresh"),
        "mandatory_questions_needing_recency_refresh": sum(
            1
            for row in question_rows
            if row["recency_status"] == "needs_refresh" and row["must_answer_for_downstream"] == "yes"
        ),
    }

    refresh_payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "questions": question_rows,
        "summary": summary,
    }
    staleness_payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "status": "fresh" if summary["questions_needing_recency_refresh"] == 0 else "stale_questions_present",
        "mandatory_refresh_needed": summary["mandatory_questions_needing_recency_refresh"] > 0,
        "summary": summary,
    }

    (task_root / "recent_delta_refresh.json").write_text(
        json.dumps(refresh_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (task_root / "staleness_status.json").write_text(
        json.dumps(staleness_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (task_root / "recent_delta_report.md").write_text(
        render_report(question_rows, summary),
        encoding="utf-8",
    )
    print(f"Wrote: {task_root / 'recent_delta_refresh.json'}")
    print(f"Wrote: {task_root / 'recent_delta_report.md'}")
    print(f"Wrote: {task_root / 'staleness_status.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
