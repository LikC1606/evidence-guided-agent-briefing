#!/usr/bin/env python3
"""Compile reviewed evidence-guided-agent-briefing artifacts into agent_context.md."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from literature_status_utils import review_status as parse_review_status


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise SystemExit(f"Refusing to overwrite existing file: {path} (use --overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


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
        if not match:
            continue
        item = match.group(1).strip()
        if item and not is_placeholder_line(item):
            items.append(item)
    return items


def clean_scalar(text: str, fallback: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if not is_placeholder_line(line) and not line.startswith("This is the human-editable"):
            return line.strip("` ")
    return fallback


def is_placeholder_line(line: str) -> bool:
    stripped = line.strip().lower()
    return bool(re.search(r"<[^>]+>", stripped)) or stripped in {"`low`", "low", "<pending>"}


def source_has_placeholders(*texts: str) -> bool:
    joined = "\n".join(texts)
    return bool(re.search(r"<[^>]+>", joined))


def populated_v2_artifacts(task_root: Path) -> tuple[str, str] | None:
    memo = read_text(task_root / "reviewed_memo_v2.md")
    brief_path = task_root / "agent_brief_v2.md"
    if not brief_path.is_file():
        brief_path = task_root / "agent_brief.md"
    brief = read_text(brief_path)
    if not memo.strip() or not brief.strip():
        return None
    if source_has_placeholders(memo, brief):
        return None
    return memo, brief


def populated_v2_1_artifacts(task_root: Path) -> tuple[str, str, str, str] | None:
    memo_for_review = read_text(task_root / "memo_for_review.md")
    coverage_matrix = read_text(task_root / "coverage_matrix.md")
    gap_audit = read_text(task_root / "gap_audit.md")
    v2 = populated_v2_artifacts(task_root)
    if not memo_for_review.strip() or not coverage_matrix.strip() or not gap_audit.strip() or not v2:
        return None
    reviewed_memo, agent_brief = v2
    if source_has_placeholders(memo_for_review, coverage_matrix, gap_audit, reviewed_memo, agent_brief):
        return None
    return memo_for_review, coverage_matrix, gap_audit, reviewed_memo, agent_brief


def review_status(task_root: Path) -> str:
    text = read_text(task_root / "literature_status.md")
    parsed = parse_review_status(text)
    if parsed != "unknown":
        return parsed
    decisions = read_text(task_root / "human_review_decisions.md").lower()
    if "review status: reviewed" in decisions or "status: reviewed" in decisions:
        return "reviewed"
    return "unknown"


def paper_note_summaries(task_root: Path, limit: int) -> list[str]:
    summaries: list[str] = []
    for path in sorted((task_root / "paper_notes").glob("*.md")):
        if path.name == "TEMPLATE.md":
            continue
        text = read_text(path)
        title = text.splitlines()[0].lstrip("# ").strip() if text.splitlines() else path.stem
        role = ""
        relevance = ""
        for line in text.splitlines():
            if line.lower().startswith("- role:"):
                role = line.split(":", 1)[1].strip()
            if line.lower().startswith("- task relevance:"):
                relevance = line.split(":", 1)[1].strip()
        detail = "; ".join(part for part in [role, relevance] if part and not is_placeholder_line(part))
        summaries.append(f"{title}: {detail}" if detail else title)
        if len(summaries) >= limit:
            break
    return summaries


def first_nonempty(*groups: list[str], default: str) -> list[str]:
    for group in groups:
        cleaned = [item for item in group if item and not is_placeholder_line(item)]
        if cleaned:
            return cleaned
    return [default]


def collect_v1_context(task_root: Path) -> dict:
    brief = read_text(task_root / "literature_review_brief.md")
    decisions = read_text(task_root / "human_review_decisions.md")
    recommended_route = bullets(section(brief, "Recommended route"))
    retained = bullets(section(brief, "Retained papers"))
    limitations = bullets(section(brief, "Contradictions and limitations"))
    open_questions = bullets(section(brief, "Open questions for human review"))
    changed = bullets(section(decisions, "Changed recommendations"))
    disagreements = bullets(section(decisions, "Unresolved disagreements"))
    return {
        "source_mode": "v1",
        "brief": brief,
        "decisions": decisions,
        "objective": clean_scalar(section(brief, "Task objective"), "Not specified in reviewed brief."),
        "decision": clean_scalar(section(brief, "Decision to support"), "Not specified in reviewed brief."),
        "task_edits": bullets(section(decisions, "Task framing edits")),
        "must_read": bullets(section(decisions, "Known must-read papers or sources")),
        "constraints": bullets(section(decisions, "Added constraints")),
        "baseline_items": [item for item in recommended_route + changed if re.search(r"baseline|基线", item, re.I)],
        "method_items": [item for item in recommended_route + changed if re.search(r"method|route|direction|方法|路线", item, re.I)],
        "avoid_items": [item for item in recommended_route + limitations + disagreements if re.search(r"avoid|low-priority|limitation|contradict|risk|不要|限制|矛盾", item, re.I)],
        "exp_items": first_nonempty(
            [item for item in recommended_route + changed if re.search(r"method|route|direction|方法|路线", item, re.I)],
            changed,
            default="Do not start experiments until reviewed literature decisions are marked ready.",
        ),
        "checks": open_questions + disagreements,
        "key_papers": bullets(section(decisions, "Known must-read papers or sources")) + retained + paper_note_summaries(task_root, limit=12),
        "sources": {
            "literature_review_brief": str(task_root / "literature_review_brief.md"),
            "human_review_decisions": str(task_root / "human_review_decisions.md"),
            "paper_notes": str(task_root / "paper_notes"),
        },
        "placeholders": source_has_placeholders(brief, decisions),
    }


def collect_v2_context(task_root: Path, memo: str, brief: str) -> dict:
    brief_path = task_root / "agent_brief_v2.md"
    if not brief_path.is_file():
        brief_path = task_root / "agent_brief.md"
    route_evidence = bullets(section(memo, "Route evidence"))
    baseline_evidence = bullets(section(memo, "Baseline evidence"))
    benchmark_evidence = bullets(section(memo, "Benchmark evidence"))
    metric_evidence = bullets(section(memo, "Metric evidence"))
    failure_evidence = bullets(section(memo, "Failure-mode evidence"))
    claim_boundary_evidence = bullets(section(memo, "Claim-boundary evidence"))
    open_risks = bullets(section(memo, "Open risks and uncertainties"))
    allowed_alternatives = bullets(section(brief, "Allowed alternatives"))
    known_failure_modes = bullets(section(brief, "Known failure modes"))
    claim_restrictions = bullets(section(brief, "Claim restrictions"))
    escalation_rules = bullets(section(brief, "Escalation rules"))
    required_checks = bullets(section(brief, "Required checks"))
    metric_contract = bullets(section(brief, "Metric contract"))
    preferred_route = bullets(section(brief, "Preferred route"))
    return {
        "source_mode": "v2",
        "brief": brief,
        "decisions": memo,
        "objective": clean_scalar(section(brief, "Task objective"), "Not specified in reviewed brief."),
        "decision": clean_scalar(section(memo, "Key research questions"), "Not specified in reviewed brief."),
        "task_edits": [],
        "must_read": [],
        "constraints": metric_contract + claim_restrictions,
        "baseline_items": baseline_evidence,
        "method_items": preferred_route + route_evidence,
        "avoid_items": known_failure_modes + claim_restrictions + open_risks,
        "exp_items": first_nonempty(preferred_route, allowed_alternatives, route_evidence, default="Do not start experiments until reviewed literature decisions are marked ready."),
        "checks": required_checks + escalation_rules,
        "key_papers": benchmark_evidence + baseline_evidence + metric_evidence + route_evidence + failure_evidence + claim_boundary_evidence,
        "sources": {
            "reviewed_memo_v2": str(task_root / "reviewed_memo_v2.md"),
            "agent_brief": str(brief_path),
            "paper_notes": str(task_root / "paper_notes"),
        },
        "placeholders": False,
    }


def collect_v2_1_context(task_root: Path, memo_for_review: str, coverage_matrix: str, gap_audit: str, memo: str, brief: str) -> dict:
    context = collect_v2_context(task_root, memo, brief)
    checks = bullets(section(brief, "Required checks")) + bullets(section(brief, "Escalation rules"))
    gap_items = bullets(gap_audit)
    coverage_items = bullets(coverage_matrix)
    context.update(
        {
            "source_mode": "v2.1",
            "checks": checks + gap_items + coverage_items,
            "sources": {
                "memo_for_review": str(task_root / "memo_for_review.md"),
                "reviewed_memo_v2": str(task_root / "reviewed_memo_v2.md"),
                "agent_brief_v2": str(task_root / "agent_brief_v2.md"),
                "coverage_matrix": str(task_root / "coverage_matrix.md"),
                "gap_audit": str(task_root / "gap_audit.md"),
                "paper_notes": str(task_root / "paper_notes"),
            },
            "placeholders": False,
        }
    )
    return context


def update_status(task_root: Path, downstream_use: str) -> None:
    path = task_root / "literature_status.md"
    text = read_text(path)
    if not text:
        text = "# Literature Status\n"
    replacements = {
        r"^-\s*Agent context status:\s*`[^`]+`": "- Agent context status: `ready`" if downstream_use == "ready" else "- Agent context status: `blocked_draft`",
        r"^-\s*Agent context freshness:\s*`[^`]+`": "- Agent context freshness: `fresh`" if downstream_use == "ready" else "- Agent context freshness: `blocked_draft`",
        r"^-\s*Last updated artifact:\s*`[^`]+`": "- Last updated artifact: `agent_context.md`",
    }
    for pattern, replacement in replacements.items():
        if re.search(pattern, text, flags=re.M | re.I):
            text = re.sub(pattern, replacement, text, flags=re.M | re.I)
        else:
            text += f"\n{replacement}\n"
    marker = f"- Agent context compiled at: `{now()}`"
    if re.search(r"^-\s*Agent context compiled at:\s*`[^`]+`", text, flags=re.M | re.I):
        text = re.sub(r"^-\s*Agent context compiled at:\s*`[^`]+`", marker, text, flags=re.M | re.I)
    else:
        text += f"\n{marker}\n"
    path.write_text(text, encoding="utf-8")


def render_context(task_root: Path, allow_unreviewed: bool) -> tuple[str, dict]:
    status = review_status(task_root)
    reviewed = status == "reviewed"
    v2_1 = populated_v2_1_artifacts(task_root)
    v2 = populated_v2_artifacts(task_root)
    if v2_1:
        context = collect_v2_1_context(task_root, *v2_1)
    elif v2:
        context = collect_v2_context(task_root, *v2)
    else:
        context = collect_v1_context(task_root)
    placeholders = context["placeholders"]
    downstream_use = "ready" if reviewed and not placeholders else "blocked_until_reviewed"
    if allow_unreviewed and not placeholders:
        downstream_use = "ready_with_unreviewed_override"

    lines = [
        "# Agent Context",
        "",
        "## Compilation metadata",
        "",
        f"- Compiled at: `{now()}`",
        f"- Source review status: `{status}`",
        f"- Source placeholders detected: `{str(placeholders).lower()}`",
        f"- Downstream use: `{downstream_use}`",
        "- Compiler: `scripts/compile_agent_context.py`",
        "",
        "## Confirmed task framing",
        "",
        f"- Objective: {context['objective']}",
        f"- Decision target: {context['decision']}",
    ]
    if context["task_edits"]:
        lines.extend(["- Human framing edits:"] + [f"  - {item}" for item in context["task_edits"]])
    lines.extend(["", "## Approved baseline ranking", ""])
    lines.extend(f"{idx}. {item}" for idx, item in enumerate(first_nonempty(context["baseline_items"], default="No approved baseline ranking yet; run scout/baseline after review."), 1))
    lines.extend(["", "## Reusable method components", ""])
    lines.extend(f"- {item}" for item in first_nonempty(context["method_items"], default="No reusable method component approved yet."))
    lines.extend(["", "## Evidence-backed constraints", ""])
    lines.extend(f"- {item}" for item in first_nonempty(context["constraints"], default="No reviewed constraints recorded yet."))
    lines.extend(["", "## Avoid or low-priority routes", ""])
    lines.extend(f"- {item}" for item in first_nonempty(context["avoid_items"], default="No reviewed avoid route recorded yet."))
    lines.extend(["", "## Recommended experiment order", ""])
    lines.extend(f"{idx}. {item}" for idx, item in enumerate(context["exp_items"], 1))
    lines.extend(["", "## Required checks", ""])
    checks = list(context["checks"])
    if downstream_use.startswith("blocked"):
        checks.insert(0, "Mark review status as reviewed and remove placeholders before downstream routing.")
    lines.extend(f"- {item}" for item in first_nonempty(checks, default="Confirm agent_context.md freshness before downstream routing."))
    lines.extend(["", "## Key papers to consult during implementation", ""])
    lines.extend(f"- {item}" for item in first_nonempty(context["key_papers"], default="No retained paper list available yet."))
    lines.extend([
        "",
        "## Provenance guardrails",
        "",
        "- This file is compiled from the human review brief, human decisions, and retained paper notes only.",
        "- Do not treat retrieval-only MCP, Beaver, GeAR, STORM, or figure artifacts as claim support unless promoted into reviewed notes.",
        "- If `Downstream use` is blocked, use this only as a review checklist, not as execution guidance.",
    ])
    meta = {
        "schema_version": 1,
        "compiled_at": now(),
        "review_status": status,
        "placeholders_detected": placeholders,
        "downstream_use": downstream_use,
        "source_mode": context["source_mode"],
        "sources": context["sources"],
    }
    return "\n".join(lines) + "\n", meta


def refresh_frontend(task_root: Path, quest_root: Path | None) -> None:
    script_dir = Path(__file__).resolve().parent
    cmd = [sys.executable, str(script_dir / "generate_frontend_state.py"), str(task_root), "--overwrite"]
    if quest_root:
        cmd.extend(["--quest-root", str(quest_root)])
    subprocess.run(cmd, check=True)
    if quest_root:
        subprocess.run([sys.executable, str(script_dir / "generate_frontend_index.py"), str(quest_root), "--overwrite"], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--quest-root", type=Path, default=None)
    parser.add_argument("--allow-unreviewed", action="store_true", help="Allow ready output when review is not marked reviewed, if no placeholders remain.")
    parser.add_argument("--no-status-update", action="store_true")
    parser.add_argument("--no-frontend-refresh", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if not args.task_root.is_dir():
        raise SystemExit(f"task_root not found: {args.task_root}")
    if args.quest_root and not args.quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {args.quest_root}")

    content, meta = render_context(args.task_root, args.allow_unreviewed)
    write_text(args.task_root / "agent_context.md", content, args.overwrite)
    write_text(args.task_root / "agent_context.compile_manifest.json", json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n", True)
    if not args.no_status_update:
        update_status(args.task_root, meta["downstream_use"])
    if not args.no_frontend_refresh:
        refresh_frontend(args.task_root, args.quest_root)
    print(f"Wrote: {args.task_root / 'agent_context.md'}")
    print(f"Wrote: {args.task_root / 'agent_context.compile_manifest.json'}")
    print(f"Downstream use: {meta['downstream_use']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
