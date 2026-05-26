#!/usr/bin/env python3
"""Generate GeAR-style multi-hop retrieval artifacts for evidence-guided agent briefing."""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_HOP_TYPES = [
    "method->benchmark",
    "benchmark->metric",
    "method->limitation",
    "baseline->dataset",
    "claim->evidence",
    "contradiction",
]

SECTION_PATTERNS = {
    "task_objective": r"task objective|confirmed task framing",
    "decision": r"decision to support|decision target",
    "clusters": r"topic clusters|paper map|clusters",
    "retained": r"retained papers|shortlist|key papers",
    "limitations": r"contradictions|limitations|negative evidence|failure",
    "recommended": r"recommended route|recommendation|baseline recommendation",
    "open_questions": r"open questions",
}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def is_placeholder(value: str) -> bool:
    value = value.strip()
    return not value or bool(re.fullmatch(r"<.*>", value))


def clean_item(line: str) -> str | None:
    match = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(?:\[[ xX]\]\s+)?(.+)$", line.strip())
    if not match:
        return None
    item = match.group(1).strip()
    if is_placeholder(item):
        return None
    return item


def section(text: str, heading_pattern: str) -> str:
    lines: list[str] = []
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if in_section and lines:
                break
            in_section = bool(re.search(heading_pattern, heading, re.I))
            continue
        if in_section:
            lines.append(line)
    return "\n".join(lines).strip()


def section_items(text: str, heading_pattern: str) -> list[str]:
    body = section(text, heading_pattern)
    items = [item for line in body.splitlines() if (item := clean_item(line))]
    return unique(items)


def unique(items: list[str], limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        normalized = re.sub(r"\s+", " ", item).strip()
        if is_placeholder(normalized):
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(normalized)
        if limit is not None and len(out) >= limit:
            break
    return out


def extract_named_seed(item: str) -> str:
    item = re.sub(r"`([^`]+)`", r"\1", item).strip()
    markdown_link = re.match(r"\[([^\]]+)\]\(([^)]+)\)", item)
    if markdown_link:
        return markdown_link.group(1).strip()
    if ":" in item and not re.match(r"https?://", item, re.I):
        return item.split(":", 1)[0].strip()
    if "(" in item:
        item = item.split("(", 1)[0].strip()
    return item.strip(" .;-—")


def collect_artifacts(task_root: Path) -> dict[str, str]:
    brief = read_text(task_root / "reviewed_memo_v2.md") or read_text(task_root / "memo_for_review.md") or read_text(task_root / "literature_review_brief.md")
    return {
        "brief": brief,
        "shortlist": read_text(task_root / "shortlist.md"),
        "paper_map": read_text(task_root / "paper_map.md"),
        "search_plan": read_text(task_root / "search_plan.md"),
        "human_decisions": read_text(task_root / "human_review_decisions.md"),
        "agent_context": read_text(task_root / "agent_context.md"),
    }


def collect_anchor_items(artifacts: dict[str, str]) -> list[str]:
    anchors: list[str] = []
    brief = artifacts["brief"]
    for key in ["retained", "clusters", "recommended", "limitations"]:
        anchors.extend(section_items(brief, SECTION_PATTERNS[key]))
    anchors.extend(section_items(artifacts["shortlist"], r"retained papers|watchlist"))
    anchors.extend(section_items(artifacts["paper_map"], r"cluster|paper map|benchmark|baseline|method|negative"))
    return unique([extract_named_seed(item) for item in anchors], limit=18)


def collect_open_questions(artifacts: dict[str, str]) -> list[str]:
    questions: list[str] = []
    brief = artifacts["brief"]
    questions.extend(section_items(brief, SECTION_PATTERNS["open_questions"]))
    questions.extend(section_items(artifacts["human_decisions"], r"unresolved|constraints|changed recommendations"))
    questions.extend(section_items(artifacts["search_plan"], r"planned rounds"))
    return unique(questions, limit=12)


def task_objective(artifacts: dict[str, str]) -> str:
    value = section(artifacts["brief"], SECTION_PATTERNS["task_objective"])
    if value:
        return value
    return "<one sentence task objective>"


def decision_to_support(artifacts: dict[str, str]) -> str:
    value = section(artifacts["brief"], SECTION_PATTERNS["decision"])
    if value:
        return value
    return "<one sentence decision target>"


def infer_hop_type(question: str) -> str:
    lower = question.lower()
    if any(term in lower for term in ["contradict", "failure", "fail", "limitation", "risk", "negative"]):
        return "contradiction"
    if any(term in lower for term in ["metric", "measure", "evaluation"]):
        return "benchmark->metric"
    if any(term in lower for term in ["dataset", "benchmark"]):
        return "baseline->dataset"
    if any(term in lower for term in ["method", "approach", "model"]):
        return "method->benchmark"
    return "claim->evidence"


def build_hop_questions(anchors: list[str], open_questions: list[str]) -> list[dict[str, str]]:
    hops: list[dict[str, str]] = []
    if open_questions:
        for idx, question in enumerate(open_questions[:8], start=1):
            start = anchors[(idx - 1) % len(anchors)] if anchors else "<anchor paper or method>"
            hops.append(
                {
                    "id": f"hop{idx}",
                    "start": start,
                    "target": question.rstrip("?"),
                    "type": infer_hop_type(question),
                    "query": build_query(start, question),
                    "success": "find at least one triage-worthy paper or source that verifies or refutes the relation",
                    "failure": "retrieval returns unrelated papers, only tutorials, or no source with explicit evidence",
                }
            )
    else:
        for idx, hop_type in enumerate(DEFAULT_HOP_TYPES[:6], start=1):
            start = anchors[(idx - 1) % len(anchors)] if anchors else "<anchor paper or method>"
            target = hop_type.replace("->", " to ")
            hops.append(
                {
                    "id": f"hop{idx}",
                    "start": start,
                    "target": target,
                    "type": hop_type,
                    "query": build_query(start, target),
                    "success": "find a paper-level source that supports the hop",
                    "failure": "no explicit source connects the entities",
                }
            )
    return hops


def build_query(start: str, target: str) -> str:
    query = f"{start} {target} evidence benchmark limitation".strip()
    query = re.sub(r"[^\w\s_.:/+\-]+", " ", query)
    query = re.sub(r"\s+", " ", query).strip()
    return query[:220]


def render_triples(anchors: list[str], hops: list[dict[str, str]]) -> str:
    lines = [
        "# Graph Seed Triples",
        "",
        "These are retrieval hypotheses, not verified evidence.",
        "",
        "| Subject | Relation | Object | Status | Notes |",
        "|---|---|---|---|---|",
    ]
    if not anchors and not hops:
        lines.append("| <anchor> | <relation> | <target> | `unverified` | fill after triage |")
    for hop in hops:
        lines.append(f"| {hop['start']} | {hop['type']} | {hop['target']} | `unverified` | generated for retrieval expansion |")
    return "\n".join(lines) + "\n"


def render_gist_memory(artifacts: dict[str, str], anchors: list[str], questions: list[str]) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    anchor_lines = "\n".join(f"- {anchor}" for anchor in anchors) if anchors else "- <no anchors captured>"
    question_lines = "\n".join(f"- {question}" for question in questions) if questions else "- <no open questions captured>"
    return f"""# GeAR-Style Gist Memory

Generated: `{generated}`

## Task objective

{task_objective(artifacts)}

## Decision to support

{decision_to_support(artifacts)}

## Anchor memory

{anchor_lines}

## Open or unresolved questions

{question_lines}

## Retrieval stance

Use anchors to propose graph expansion queries. Treat all generated links as unverified until paper-level triage and source checks confirm them.
"""


def render_hop_questions(hops: list[dict[str, str]]) -> str:
    lines = ["# Multi-Hop Questions", ""]
    for hop in hops:
        lines.extend(
            [
                f"## {hop['id']}",
                "",
                f"- Start anchor: {hop['start']}",
                f"- Target claim/entity: {hop['target']}",
                f"- Required hop type: `{hop['type']}`",
                f"- Query expansion: `{hop['query']}`",
                f"- Success evidence: {hop['success']}",
                f"- Failure signal: {hop['failure']}",
                "- Verification requirement: cite retained paper notes or source documents before promotion.",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_verification_matrix(hops: list[dict[str, str]]) -> str:
    lines = [
        "# Multi-Hop Verification Matrix",
        "",
        "| Claim or hop | Required evidence | Candidate sources | Status | Notes |",
        "|---|---|---|---|---|",
    ]
    for hop in hops:
        lines.append(
            f"| {hop['start']} -> {hop['target']} | Paper-level support or contradiction for `{hop['type']}` | <candidate papers> | `unverified` | fill after retrieval and triage |"
        )
    return "\n".join(lines) + "\n"


def render_retrieval_plan(artifacts: dict[str, str], anchors: list[str], hops: list[dict[str, str]]) -> str:
    anchor_lines = "\n".join(f"- {anchor}" for anchor in anchors) if anchors else "- <no anchors captured>"
    hop_lines = "\n".join(f"- {hop['id']}: `{hop['query']}` ({hop['type']})" for hop in hops)
    return f"""# GeAR-Style Multi-Hop Retrieval Plan

## Objective

{task_objective(artifacts)}

## Decision to support

{decision_to_support(artifacts)}

## Anchor memory

{anchor_lines}

## Graph expansion strategy

- Expand from retained papers, benchmark names, baseline families, method families, and limitations.
- Generate one query per unresolved hop.
- Use results as candidates only; retain papers through normal triage.
- Record support or contradiction in `multi_hop/verification_matrix.md`.

## Retrieval rounds to run

{hop_lines if hop_lines else '- <fill after anchors exist>'}

## Stop criteria

- Missing hops are supported, contradicted, or marked insufficient.
- New retrieval returns duplicates or weak variants.
- The baseline, benchmark, or method decision no longer depends on an unverified graph edge.
"""


def render_search_plan(artifacts: dict[str, str], hops: list[dict[str, str]]) -> str:
    rounds: list[str] = []
    for idx, hop in enumerate(hops, start=1):
        bucket = "contradiction or negative evidence" if hop["type"] == "contradiction" else "direct task match"
        rounds.append(
            f"### Round {idx}\n\n"
            f"- Goal: Verify GeAR-style hop `{hop['id']}` ({hop['type']}).\n"
            f"- Bucket: {bucket}\n"
            f"- Query: `{hop['query']}`\n"
            f"- Source question: {hop['start']} -> {hop['target']}\n"
            f"- Success signal: {hop['success']}.\n"
        )
    if not rounds:
        rounds.append(
            "### Round 1\n\n"
            "- Goal: Add anchors before running GeAR-style retrieval.\n"
            "- Bucket: direct task match\n"
            "- Query: `<add anchor-based query>`\n"
            "- Success signal: enough anchors to form multi-hop questions.\n"
        )
    return f"""# Search Plan

Generated from GeAR-style multi-hop retrieval planning.

## Task objective

{task_objective(artifacts)}

## Decision to support

{decision_to_support(artifacts)}

## Search buckets

- direct task match
- benchmark or dataset
- baseline family
- method family
- contradiction or negative evidence
- recency frontier

## Planned rounds

{chr(10).join(rounds)}
"""


def render_status(hops: list[dict[str, str]], wrote_main_plan: bool) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return f"""# GeAR Retrieval Status

- Generated: `{generated}`
- Multi-hop status: `planned`
- Hops generated: `{len(hops)}`
- Main search plan updated: `{str(wrote_main_plan).lower()}`
- Verification status: `unverified`
- Current recommended next action: `review multi_hop/search_plan.gear.md, then run retrieval or refine hop questions`
- Notes: GeAR-style paths are retrieval hypotheses until verified through retained papers and source documents.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--write-search-plan", action="store_true", help="Also write expanded GeAR-style rounds to search_plan.md.")
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    artifacts = collect_artifacts(task_root)
    anchors = collect_anchor_items(artifacts)
    questions = collect_open_questions(artifacts)
    hops = build_hop_questions(anchors, questions)
    multi_hop = task_root / "multi_hop"
    search_plan_text = render_search_plan(artifacts, hops)

    writes = {
        multi_hop / "gear_retrieval_plan.md": render_retrieval_plan(artifacts, anchors, hops),
        multi_hop / "graph_seed_triples.md": render_triples(anchors, hops),
        multi_hop / "gist_memory.md": render_gist_memory(artifacts, anchors, questions),
        multi_hop / "hop_questions.md": render_hop_questions(hops),
        multi_hop / "verification_matrix.md": render_verification_matrix(hops),
        multi_hop / "search_plan.gear.md": search_plan_text,
        multi_hop / "search_plan.md": search_plan_text,
        multi_hop / "gear_status.md": render_status(hops, args.write_search_plan),
    }
    if args.write_search_plan:
        writes[task_root / "search_plan.md"] = search_plan_text

    for path, content in writes.items():
        wrote = write_text(path, content, args.overwrite)
        print(f"{'Wrote' if wrote else 'Skipped existing file'}: {path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
