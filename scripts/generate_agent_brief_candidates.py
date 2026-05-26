#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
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


def extract_strong_route_plan(text: str) -> list[str]:
    target = "strong route plan"
    plan_lines: list[str] = []
    in_plan = False
    plan_level = 0
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            heading = stripped.lstrip("#").strip().lower()
            if in_plan and level <= plan_level:
                break
            if heading == target:
                in_plan = True
                plan_level = level
                continue
        if in_plan:
            plan_lines.append(raw_line)
    if not plan_lines:
        return []
    plan = "\n".join(plan_lines)
    lines: list[str] = []
    current_heading = ""
    for raw_line in plan.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            current_heading = line.lstrip("#").strip()
            continue
        if line.startswith("1.") or line.startswith("2.") or line.startswith("3."):
            item = re.sub(r"^\d+[.)]\s*", "", line).strip()
            if current_heading:
                lines.append(f"{current_heading}: {item}")
            else:
                lines.append(item)
        elif line.startswith("- "):
            item = line[2:].strip()
            if current_heading in {"Primary route", "Secondary routes", "Round policy"}:
                lines.append(f"{current_heading}: {item}")
    return lines[:12]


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


def render_candidate(
    title: str,
    objective: str,
    preferred_route: list[str],
    alternatives: list[str],
    metric_contract: list[str],
    required_checks: list[str],
    failure_modes: list[str],
    claim_restrictions: list[str],
    escalation_rules: list[str],
) -> str:
    sections = [
        ("Task objective", [objective]),
        ("Preferred route", preferred_route),
        ("Allowed alternatives", alternatives),
        ("Metric contract", metric_contract),
        ("Required checks", required_checks),
        ("Known failure modes", failure_modes),
        ("Claim restrictions", claim_restrictions),
        ("Escalation rules", escalation_rules),
    ]
    lines = [f"# {title}", ""]
    for heading, items in sections:
        lines.extend([f"## {heading}", ""])
        for item in items:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic agent-brief execution candidates.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    memo_path = task_root / "reviewed_memo_v2.md"
    coverage_path = task_root / "coverage_matrix.md"
    gap_path = task_root / "gap_audit.md"
    for path in [memo_path, coverage_path, gap_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    memo = read_text(memo_path)
    existing_agent_brief = read_text(task_root / "agent_brief.md") or read_text(task_root / "balanced_agent_brief.md")
    coverage_rows = parse_markdown_table(coverage_path)
    blocking_rows = [row for row in coverage_rows if row.get("must_answer_for_downstream") == "yes" and row.get("closure_status") != "sufficient"]
    blocking_questions = [row.get("question_id", "") for row in blocking_rows]
    repair_actions = [row.get("repair_action", "") for row in blocking_rows if row.get("repair_action") and row.get("repair_action") != "none"]
    strong_route_plan = extract_strong_route_plan(existing_agent_brief)
    route_evidence = strong_route_plan or bullets(section(memo, "Route evidence")) or ["Use the reviewed route evidence already retained."]
    failure_evidence = bullets(section(memo, "Failure-mode evidence")) or ["Track known workflow failure risks from the reviewed memo."]
    claim_boundary = bullets(section(memo, "Claim-boundary evidence")) or ["Do not make claims beyond the reviewed literature scope."]

    candidates = [
        {
            "candidate_id": "balanced_execution_packet",
            "filename": "balanced_execution_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Balanced Execution Packet",
                "Use the retained route evidence while keeping unresolved questions visible.",
                route_evidence,
                ["Use a focused fallback only if the preferred route fails a required check.", "Do not replace a ranked strong-route plan with an unranked route menu."],
                ["Do not change the metric contract while mandatory questions remain unresolved."],
                ["Verify linkage from each route step to reviewed evidence."] + [f"Recheck {question_id} before execution." for question_id in blocking_questions],
                failure_evidence,
                claim_boundary,
                ["Escalate if any mandatory question remains partial at execution time."],
            ),
        },
        {
            "candidate_id": "strict_evidence_gated_packet",
            "filename": "strict_evidence_gated_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Strict Evidence Gated Packet",
                "Do not advance beyond reviewed constraints until all mandatory questions are evidence-closed.",
                ["Delay route commitment until all mandatory closures are sufficient."] + route_evidence,
                ["Fallbacks are blocked until evidence closure improves."],
                ["Freeze metric changes until benchmark and recency coverage are sufficient."],
                ["Require a sufficient closure status for every mandatory question."],
                failure_evidence,
                claim_boundary + ["Treat unresolved gaps as hard blockers, not soft warnings."],
                ["Escalate immediately when a mandatory question is partial or open."],
            ),
        },
        {
            "candidate_id": "repair_first_packet",
            "filename": "repair_first_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Repair First Packet",
                "Run the documented repair loop before relying on downstream execution guidance.",
                ["Use the preferred route only after the repair loop has been reviewed."] + route_evidence,
                ["Use a local-only planning fallback if no new evidence can be added."],
                ["Preserve the current metric contract and document every simulated no-new-evidence outcome."],
                ["Execute the repair loop and review the audit trail."] + [f"Repair action: {item}" for item in repair_actions],
                failure_evidence + ["Local-only repair rounds cannot fabricate literature refreshes."],
                claim_boundary + ["Explicitly mark simulated repair outcomes as non-evidence updates."],
                ["Escalate if simulated repair rounds leave any mandatory question unresolved."],
            ),
        },
    ]

    candidates_dir = task_root / "agent_brief_candidates"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    manifest_candidates: list[dict[str, str]] = []
    for candidate in candidates:
        path = candidates_dir / candidate["filename"]
        path.write_text(candidate["content"], encoding="utf-8")
        manifest_candidates.append(
            {
                "candidate_id": candidate["candidate_id"],
                "path": str(path.relative_to(task_root)),
            }
        )

    manifest = {
        "schema_version": 1,
        "task_root": str(task_root),
        "candidates": manifest_candidates,
    }
    manifest_path = candidates_dir / "candidate_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
