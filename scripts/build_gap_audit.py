#!/usr/bin/env python3

from __future__ import annotations

import argparse
from pathlib import Path


def parse_markdown_table(path: Path) -> list[dict[str, str]]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 2:
        return []

    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in table_lines[2:]:
        values = [cell.strip() for cell in line.strip("|").split("|")]
        if len(values) != len(headers):
            continue
        rows.append(dict(zip(headers, values)))
    return rows


def collect_sections(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    sections = {
        "unanswered critical questions": [],
        "single-source support": [],
        "stale evidence": [],
        "no negative-evidence coverage": [],
        "benchmark mismatch": [],
        "metric mismatch": [],
        "unsupported route recommendations": [],
        "unresolved contradiction clusters": [],
    }

    for row in rows:
        qid = row.get("question_id", "<unknown>")
        bucket = row.get("bucket", "")
        mandatory = row.get("must_answer_for_downstream", "")
        retained = int(row.get("retained_evidence_count", "0") or 0)
        conflicts = int(row.get("conflicting_evidence_count", "0") or 0)
        latest = row.get("latest_paper_covered", "")
        negative = row.get("negative_evidence_covered", "")
        benchmark = row.get("benchmark_specific_covered", "")
        closure = row.get("closure_status", "")
        repair = row.get("repair_action", "")

        if mandatory == "yes" and closure == "open":
            sections["unanswered critical questions"].append(f"- {qid}: {repair or 'still unresolved'}")
        if retained == 1:
            sections["single-source support"].append(f"- {qid}: only one retained evidence item")
        if latest != "yes" and retained > 0:
            sections["stale evidence"].append(f"- {qid}: no recent retained evidence")
        if negative != "yes" and retained > 0:
            sections["no negative-evidence coverage"].append(f"- {qid}: no contradiction or limitation evidence recorded")
        if benchmark in {"no", "partial"} and bucket in {"route", "metric"} and retained > 0:
            sections["benchmark mismatch"].append(f"- {qid}: benchmark support is {benchmark}")
        if bucket == "metric" and closure != "sufficient" and retained > 0:
            sections["metric mismatch"].append(f"- {qid}: metric evidence remains non-comparable or incomplete")
        if bucket == "route" and closure != "sufficient":
            sections["unsupported route recommendations"].append(f"- {qid}: route evidence is {closure}")
        if conflicts > 0 and closure != "sufficient":
            sections["unresolved contradiction clusters"].append(f"- {qid}: {conflicts} conflicting evidence item(s)")

    return sections


def render_gap_audit(sections: dict[str, list[str]]) -> str:
    lines = [
        "# Gap Audit",
        "",
        "Run this audit after the evidence registry and coverage matrix exist, but before final memo synthesis.",
        "",
        "## Required checks",
        "",
    ]
    for title, items in sections.items():
        lines.append(f"### {title}")
        lines.append("")
        if items:
            lines.extend(items)
        else:
            lines.append("- none")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build gap audit from coverage matrix.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    matrix_path = args.task_root / "coverage_matrix.md"
    if not matrix_path.is_file():
        raise SystemExit(f"Missing coverage matrix: {matrix_path}")

    rows = parse_markdown_table(matrix_path)
    sections = collect_sections(rows)
    output_path = args.task_root / "gap_audit.md"
    output_path.write_text(render_gap_audit(sections), encoding="utf-8")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
