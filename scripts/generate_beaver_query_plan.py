#!/usr/bin/env python3
"""Generate Beaver/Zotero local-library query artifacts for evidence-guided agent briefing."""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

BUCKETS = [
    "direct task match",
    "benchmark or dataset",
    "baseline family",
    "method family",
    "contradiction or negative evidence",
    "recency frontier",
    "multi-hop verification",
]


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


def clean_item(line: str) -> str | None:
    match = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(?:\[[ xX]\]\s+)?(.+)$", line.strip())
    if not match:
        return None
    item = match.group(1).strip()
    if not item or re.fullmatch(r"<.*>", item):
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
    return unique([item for line in body.splitlines() if (item := clean_item(line))])


def unique(items: list[str], limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        normalized = re.sub(r"\s+", " ", item).strip()
        if not normalized or re.fullmatch(r"<.*>", normalized):
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(normalized)
        if limit is not None and len(out) >= limit:
            break
    return out


def strip_query(value: str) -> str:
    value = value.strip()
    if value.startswith("`") and value.endswith("`"):
        value = value[1:-1].strip()
    return value


def parse_search_plan_queries(text: str) -> list[dict[str, str]]:
    rounds: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in text.splitlines():
        round_match = re.match(r"^###\s+Round\s+(\d+)\b", line.strip(), re.I)
        if round_match:
            if current and current.get("query"):
                rounds.append(current)
            current = {"round": round_match.group(1)}
            continue
        if current is None:
            continue
        field_match = re.match(r"^-\s+([^:]+):\s*(.*)$", line.strip())
        if field_match:
            key = field_match.group(1).strip().lower()
            current[key] = strip_query(field_match.group(2))
    if current and current.get("query"):
        rounds.append(current)
    return rounds


def collect_context(task_root: Path) -> dict[str, object]:
    brief = read_text(task_root / "literature_review_brief.md")
    search_plan = read_text(task_root / "search_plan.md")
    gear_hops = read_text(task_root / "multi_hop" / "hop_questions.md")
    shortlist = read_text(task_root / "shortlist.md")
    human_decisions = read_text(task_root / "human_review_decisions.md")
    return {
        "brief": brief,
        "task_objective": section(brief, r"task objective|confirmed task framing") or "<one sentence task objective>",
        "decision": section(brief, r"decision to support|decision target") or "<one sentence decision target>",
        "topic_clusters": section_items(brief, r"topic clusters|clusters"),
        "retained": section_items(brief, r"retained papers|key papers") or section_items(shortlist, r"retained papers"),
        "limitations": section_items(brief, r"contradictions|limitations|negative evidence|failure"),
        "recommended": section_items(brief, r"recommended route|recommendation"),
        "open_questions": section_items(brief, r"open questions") + section_items(human_decisions, r"unresolved|constraints"),
        "search_rounds": parse_search_plan_queries(search_plan),
        "gear_hops": parse_gear_hops(gear_hops),
    }


def parse_gear_hops(text: str) -> list[dict[str, str]]:
    hops: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in text.splitlines():
        heading = re.match(r"^##\s+(hop\S+)", line.strip(), re.I)
        if heading:
            if current:
                hops.append(current)
            current = {"id": heading.group(1)}
            continue
        if current is None:
            continue
        field = re.match(r"^-\s+([^:]+):\s*(.*)$", line.strip())
        if field:
            current[field.group(1).strip().lower()] = strip_query(field.group(2))
    if current:
        hops.append(current)
    return hops


def beaver_prompt(query: str, bucket: str) -> str:
    bucket_label = bucket.strip() or "task-relevant"
    if not re.search(r"evidence|claim|verification", bucket_label, re.I):
        bucket_label = f"{bucket_label} evidence"
    return (
        f"Search my Zotero library for {bucket_label} related to: {query}. "
        "Return Zotero item metadata, collection/tag context, the most relevant PDF passages with page numbers when available, "
        "and note whether each result supports, contradicts, or only loosely relates to the claim."
    )


def render_query_plan(ctx: dict[str, object]) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    lines = [
        "# Beaver / Zotero Query Plan",
        "",
        f"Generated: `{generated}`",
        "",
        "These queries target a user's curated Zotero library through Beaver or Beaver MCP. Results are untriaged until verified.",
        "",
        "## Task objective",
        "",
        str(ctx["task_objective"]),
        "",
        "## Decision to support",
        "",
        str(ctx["decision"]),
        "",
    ]
    rounds = ctx["search_rounds"]
    if isinstance(rounds, list) and rounds:
        lines.extend(["## Search-plan-derived Beaver queries", ""])
        for round_item in rounds[:12]:
            bucket = round_item.get("bucket", "direct task match")
            query = round_item.get("query", "")
            if query:
                lines.extend([f"### Round {round_item.get('round', '?')}: {bucket}", "", f"- Query: `{query}`", f"- Beaver prompt: {beaver_prompt(query, bucket)}", ""])
    for key, title, bucket in [
        ("retained", "Retained-paper source checks", "claim-to-evidence"),
        ("limitations", "Contradiction and limitation checks", "contradiction or negative evidence"),
        ("open_questions", "Open human-review questions", "direct task match"),
    ]:
        items = ctx[key]
        if isinstance(items, list) and items:
            lines.extend([f"## {title}", ""])
            for item in unique([str(x) for x in items], limit=10):
                lines.extend([f"- Item: {item}", f"  - Beaver prompt: {beaver_prompt(item, bucket)}", ""])
    hops = ctx["gear_hops"]
    if isinstance(hops, list) and hops:
        lines.extend(["## GeAR multi-hop verification queries", ""])
        for hop in hops[:10]:
            query = hop.get("query expansion") or f"{hop.get('start anchor', '')} {hop.get('target claim/entity', '')}".strip()
            lines.extend([f"### {hop.get('id', 'hop')}", "", f"- Required hop type: `{hop.get('required hop type', '<unknown>')}`", f"- Query: `{query}`", f"- Beaver prompt: {beaver_prompt(query, 'multi-hop verification')}", ""])
    lines.extend([
        "## Triage rule",
        "",
        "Keep results in `zotero_library/beaver_results.md` until title, source, page/passage evidence, and task relevance are checked. Promote only through normal `retain|watchlist|reject` triage.",
    ])
    return "\n".join(lines).rstrip() + "\n"


def render_mcp_handoff(ctx: dict[str, object]) -> str:
    return f"""# Beaver MCP Handoff

## Purpose

Use Beaver MCP, if configured, as a read-only Zotero library source adapter for evidence-guided agent briefing. Do not mutate Zotero items unless the user explicitly asks outside this workflow.

## Task objective

{ctx['task_objective']}

## MCP execution checklist

- [ ] Confirm the user allows querying their Zotero library and sending relevant metadata/excerpts to configured AI services.
- [ ] Search metadata and collections for direct task matches.
- [ ] Search related references for retained-paper anchors.
- [ ] For important claims, request page-level or passage-level evidence from PDFs.
- [ ] Record item keys, titles, authors, years, collections/tags, page numbers, excerpts, and support/contradiction status in `beaver_results.md`.
- [ ] Do not write conclusions directly into `agent_context.md` before triage.

## High-priority prompts

See `beaver_query_plan.md`. Start with retained-paper source checks, contradictions/limitations, and GeAR multi-hop verification queries when present.
"""


def render_results_template() -> str:
    return """# Beaver / Zotero Results

These results are untriaged until verified against source documents or parsed text.

## Result `<id>`

- Query: <query>
- Zotero item key: <key>
- Title: <title>
- Authors / year: <authors>, <year>
- Collection / tags: <collection or tags>
- Source type: `metadata|semantic-related|full-document|within-document|pdf-passage|manual`
- Page or location: <page / sentence / section>
- Excerpt: <short excerpt; keep copyright limits in mind>
- Relation to task: `direct|benchmark|baseline|method|negative-evidence|multi-hop|low-priority`
- Support status: `supports|contradicts|mixed|insufficient|unreviewed`
- Recommended triage: `retain|watchlist|reject|unreviewed`
- Follow-up: <parse PDF, inspect page, add paper note, update verification matrix, etc.>
"""


def render_manifest() -> str:
    return """# Zotero Source Manifest

| Zotero key | Title | Year | Role | Source evidence | Triage status | Notes |
|---|---|---:|---|---|---|---|
| <key> | <title> | <year> | `baseline|benchmark|method|negative-evidence|multi-hop|unknown` | <page/passage/result id> | `untriaged|retain|watchlist|reject` | <note> |
"""


def render_status() -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return f"""# Beaver / Zotero Status

- Generated: `{generated}`
- Beaver query status: `planned`
- MCP status: `not_configured|configured|manual_only|unknown`
- Results status: `missing|untriaged|triaged|partially_triaged`
- Current recommended next action: `run Beaver/Zotero queries and paste results into zotero_library/beaver_results.md`
- Notes: Beaver results are retrieval aids until checked against retained papers and source documents.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    ctx = collect_context(task_root)
    zotero_dir = task_root / "zotero_library"
    writes = {
        zotero_dir / "beaver_query_plan.md": render_query_plan(ctx),
        zotero_dir / "beaver_mcp_handoff.md": render_mcp_handoff(ctx),
        zotero_dir / "beaver_results.md": render_results_template(),
        zotero_dir / "zotero_source_manifest.md": render_manifest(),
        zotero_dir / "beaver_status.md": render_status(),
    }
    for path, content in writes.items():
        wrote = write_text(path, content, args.overwrite)
        print(f"{'Wrote' if wrote else 'Skipped existing file'}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
