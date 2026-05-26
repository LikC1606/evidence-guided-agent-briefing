#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def section(text: str, heading: str) -> str:
    lines: list[str] = []
    in_section = False
    target = heading.lower().strip()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            current = stripped.lstrip("#").strip().lower()
            if in_section and current != target:
                break
            in_section = current == target
            continue
        if in_section:
            lines.append(line)
    return "\n".join(lines).strip()


def bullets(text: str) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+?)\s*$", line)
        if match:
            items.append(match.group(1).strip())
    return items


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


def score_from_fraction(fraction: float) -> int:
    return max(1, min(5, int(math.ceil(1 + 4 * fraction - 1e-9))))


def dimension(score: int, evidence: list[str]) -> dict[str, object]:
    if score >= 5:
        status = "strong"
    elif score == 4:
        status = "good"
    elif score == 3:
        status = "mixed"
    else:
        status = "needs_work"
    return {"score": score, "status": status, "evidence": evidence}


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate bootstrap artifacts deterministically from local files only.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    required = [
        task_root / "question_tree.md",
        task_root / "coverage_matrix.md",
        task_root / "gap_audit.md",
        task_root / "reviewed_memo_v2.md",
        task_root / "agent_brief_v2.md",
    ]
    for path in required:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    questions = parse_question_tree(task_root / "question_tree.md")
    coverage_rows = parse_markdown_table(task_root / "coverage_matrix.md")
    gap_sections = parse_gap_audit(task_root / "gap_audit.md")
    memo = read_text(task_root / "reviewed_memo_v2.md")
    brief = read_text(task_root / "agent_brief_v2.md")

    mandatory_rows = [row for row in coverage_rows if row.get("must_answer_for_downstream") == "yes"]
    sufficient_count = sum(1 for row in mandatory_rows if row.get("closure_status") == "sufficient")
    partial_count = sum(1 for row in mandatory_rows if row.get("closure_status") == "partial")
    mandatory_fraction = (sufficient_count + 0.5 * partial_count) / max(len(mandatory_rows), 1)
    coverage = dimension(
        score_from_fraction(mandatory_fraction),
        [
            f"mandatory_questions={len(mandatory_rows)}",
            f"sufficient={sufficient_count}",
            f"partial={partial_count}",
        ],
    )

    preferred_route_items = bullets(section(brief, "Preferred route"))
    required_checks = bullets(section(brief, "Required checks"))
    blocking_questions = [row["question_id"] for row in mandatory_rows if row.get("closure_status") != "sufficient"]
    decision_fraction = min(
        1.0,
        (
            (1 if preferred_route_items else 0)
            + (1 if required_checks else 0)
            + max(0, len(mandatory_rows) - len(blocking_questions)) / max(len(mandatory_rows), 1)
        )
        / 3.0,
    )
    decision_usefulness = dimension(
        score_from_fraction(decision_fraction),
        [
            f"preferred_route_items={len(preferred_route_items)}",
            f"required_checks={len(required_checks)}",
            f"blocking_questions={len(blocking_questions)}",
        ],
    )

    claim_boundary_items = bullets(section(memo, "Claim-boundary evidence"))
    claim_restrictions = bullets(section(brief, "Claim restrictions"))
    claim_fraction = min(1.0, ((1 if claim_boundary_items else 0) + (1 if claim_restrictions else 0)) / 2.0)
    claim_discipline = dimension(
        score_from_fraction(claim_fraction),
        [
            f"claim_boundary_items={len(claim_boundary_items)}",
            f"claim_restrictions={len(claim_restrictions)}",
        ],
    )

    conflict_count = sum(int(row.get("conflicting_evidence_count", "0") or 0) for row in coverage_rows)
    failure_items = bullets(section(memo, "Failure-mode evidence"))
    open_risks = bullets(section(memo, "Open risks and uncertainties"))
    escalation_rules = bullets(section(brief, "Escalation rules"))
    conflict_fraction = min(
        1.0,
        (
            (1 if conflict_count > 0 else 0)
            + (1 if failure_items or open_risks else 0)
            + (1 if escalation_rules else 0)
        )
        / 3.0,
    )
    conflict_awareness = dimension(
        score_from_fraction(conflict_fraction),
        [
            f"conflicting_evidence_count={conflict_count}",
            f"failure_or_open_risk_items={len(failure_items) + len(open_risks)}",
            f"escalation_rules={len(escalation_rules)}",
        ],
    )

    repair_state_path = task_root / "repair_state.json"
    rounds_completed = 0
    questions_needing_repair = len(blocking_questions)
    if repair_state_path.is_file():
        repair_state = json.loads(repair_state_path.read_text(encoding="utf-8"))
        summary = repair_state.get("summary", {})
        if isinstance(summary, dict):
            rounds_completed = int(summary.get("rounds_completed", 0))
            questions_needing_repair = int(summary.get("questions_needing_repair", questions_needing_repair))
    execution_fraction = max(
        0.0,
        min(1.0, (len(mandatory_rows) - questions_needing_repair + min(rounds_completed, 1)) / max(len(mandatory_rows) + 1, 1)),
    )
    execution_readiness = dimension(
        score_from_fraction(execution_fraction),
        [
            f"questions_needing_repair={questions_needing_repair}",
            f"repair_rounds_completed={rounds_completed}",
        ],
    )

    memo_questions = bullets(section(memo, "Key research questions"))
    consistency_hits = 0
    if len(questions) == len(coverage_rows):
        consistency_hits += 1
    if memo_questions:
        consistency_hits += 1
    if preferred_route_items and claim_restrictions:
        consistency_hits += 1
    consistency = dimension(
        score_from_fraction(consistency_hits / 3.0),
        [
            f"question_count={len(questions)}",
            f"coverage_rows={len(coverage_rows)}",
            f"memo_question_items={len(memo_questions)}",
        ],
    )

    dimensions = {
        "coverage": coverage,
        "decision_usefulness": decision_usefulness,
        "claim_discipline": claim_discipline,
        "conflict_awareness": conflict_awareness,
        "execution_readiness": execution_readiness,
        "consistency": consistency,
    }
    scores = [item["score"] for item in dimensions.values()]
    overall_score = round(sum(scores) / len(scores), 2)
    if min(scores) <= 2:
        overall_status = "needs_work"
    elif min(scores) >= 4:
        overall_status = "ready"
    else:
        overall_status = "conditionally_ready"

    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "artifacts_used": {
            "question_tree_md": str(task_root / "question_tree.md"),
            "coverage_matrix_md": str(task_root / "coverage_matrix.md"),
            "gap_audit_md": str(task_root / "gap_audit.md"),
            "reviewed_memo_v2_md": str(task_root / "reviewed_memo_v2.md"),
            "agent_brief_v2_md": str(task_root / "agent_brief_v2.md"),
        },
        "dimensions": dimensions,
        "overall": {
            "score": overall_score,
            "status": overall_status,
            "blocking_dimensions": sorted([name for name, item in dimensions.items() if item["score"] <= 2]),
        },
        "gap_section_counts": {title: len(items) for title, items in gap_sections.items()},
    }

    output_path = task_root / "bootstrap_artifact_evaluation.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
