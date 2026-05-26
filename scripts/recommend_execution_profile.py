#!/usr/bin/env python3
"""Recommend a minimal evidence-guided-agent-briefing execution profile from task artifacts."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

PROFILES = {
    "minimal-public-search": "Use reviewed search_plan.md plus built-in run_search_plan.py metadata retrieval.",
    "local-library-first": "Use Beaver/Zotero query planning before public search.",
    "public-mcp-rich": "Use MCP source routing for public APIs or PDF acquisition.",
    "multi-hop-verification": "Use GeAR-style hop generation after anchors exist.",
    "human-document-figures": "Use PaperVizAgent handoff after the reviewed brief is strong enough.",
}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def collect_text(task_root: Path) -> str:
    paths = [
        task_root / "brief.md",
        task_root / "search_plan.md",
        task_root / "memo_for_review.md",
        task_root / "reviewed_memo_v2.md",
        task_root / "literature_review_brief.md",
        task_root / "human_review_decisions.md",
        task_root / "shortlist.md",
        task_root / "multi_hop" / "hop_questions.md",
    ]
    return "\n".join(read_text(path) for path in paths)


def recommend(text: str, flags: argparse.Namespace) -> tuple[str, list[str], list[str]]:
    lower = text.lower()
    reasons: list[str] = []
    next_steps: list[str] = []

    forced = [
        (flags.minimal, "minimal-public-search", "explicit --minimal flag supplied", "Review search_plan.md and run built-in metadata retrieval if needed."),
        (flags.figure, "human-document-figures", "explicit --figure flag supplied", "Generate figure handoff only after reviewed literature brief exists."),
        (flags.multi_hop, "multi-hop-verification", "explicit --multi-hop flag supplied", "Create anchors first, then run generate_gear_retrieval_plan.py."),
        (flags.zotero, "local-library-first", "explicit --zotero flag supplied", "Run generate_beaver_query_plan.py and keep results under zotero_library/ until triaged."),
        (flags.mcp, "public-mcp-rich", "explicit --mcp flag supplied", "Run generate_mcp_source_plan.py and execute only configured MCP routes."),
    ]
    for enabled, profile, reason, step in forced:
        if enabled:
            reasons.append(reason)
            next_steps.append(step)
            return profile, reasons, next_steps

    if re.search(r"figure|diagram|plot|chart|visual|paper-facing|human-facing|图|图表|插图", lower):
        reasons.append("human-facing figure or chart language detected")
        next_steps.append("Generate figure handoff only after reviewed literature brief exists.")
        return "human-document-figures", reasons, next_steps

    if re.search(r"multi-hop|multihop|cross-paper|evidence chain|verification matrix|contradict|contradiction|conflicting|across papers|多跳|跨论文|证据链", lower):
        reasons.append("cross-paper verification or contradiction language detected")
        next_steps.append("Create anchors first, then run generate_gear_retrieval_plan.py.")
        return "multi-hop-verification", reasons, next_steps

    if re.search(r"zotero|beaver|local library|curated library|my library|本地文献库|我的文献库", lower):
        reasons.append("Zotero/Beaver/local library language detected")
        next_steps.append("Run generate_beaver_query_plan.py and keep results under zotero_library/ until triaged.")
        return "local-library-first", reasons, next_steps

    if re.search(r"mcp|paper-search|arxiv mcp|academic-mcp|pubmed|pmc|ieee|semantic scholar|crossref|pdf download|full text download|公共学术|下载pdf", lower):
        reasons.append("public MCP source or PDF acquisition language detected")
        next_steps.append("Run generate_mcp_source_plan.py and execute only configured MCP routes.")
        return "public-mcp-rich", reasons, next_steps

    reasons.append("no specialized source or figure requirement detected")
    next_steps.append("Review search_plan.md and run built-in metadata retrieval if needed.")
    return "minimal-public-search", reasons, next_steps


def render(profile: str, reasons: list[str], next_steps: list[str]) -> str:
    lines = [
        "# Evidence-Guided Agent Briefing Execution Profile Recommendation",
        "",
        f"- Recommended profile: `{profile}`",
        f"- Rationale: {PROFILES[profile]}",
        "",
        "## Reasons",
        "",
    ]
    lines.extend(f"- {reason}" for reason in reasons)
    lines.extend(["", "## Next steps", ""])
    lines.extend(f"- {step}" for step in next_steps)
    lines.extend([
        "",
        "## Guardrail",
        "",
        "Use the smallest source set that can resolve the decision. Do not run every adapter by default.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--zotero", action="store_true", help="Prefer Beaver/Zotero local-library-first profile.")
    parser.add_argument("--mcp", action="store_true", help="Prefer public-MCP-rich profile.")
    parser.add_argument("--multi-hop", action="store_true", help="Prefer GeAR multi-hop verification profile.")
    parser.add_argument("--figure", action="store_true", help="Prefer human-document-figures profile.")
    parser.add_argument("--minimal", action="store_true", help="Prefer minimal-public-search profile even if task text contains specialized keywords.")
    parser.add_argument("--write", action="store_true", help="Write recommendation to literature_status_profile.md.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if not args.task_root.is_dir():
        raise SystemExit(f"task_root not found: {args.task_root}")

    profile, reasons, next_steps = recommend(collect_text(args.task_root), args)
    output = render(profile, reasons, next_steps)
    if args.write:
        path = args.task_root / "literature_status_profile.md"
        if path.exists() and not args.overwrite:
            print(f"Skipped existing file: {path}")
        else:
            path.write_text(output, encoding="utf-8")
            print(f"Wrote: {path}")
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
