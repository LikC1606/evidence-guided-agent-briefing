#!/usr/bin/env python3
"""Generate MCP source routing artifacts for evidence-guided agent briefing."""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

SERVERS = {
    "paper-search-mcp": {
        "best_for": "broad multi-source discovery, open-access PDF download, fallback retrieval",
        "tools": "search_papers, download_with_fallback, metadata/PDF extraction tools depending on installation",
    },
    "arxiv-mcp-server": {
        "best_for": "arXiv-specific search, PDF download, paper reading, local semantic search",
        "tools": "search_papers, download_paper, read_paper, local semantic search when configured",
    },
    "academic-mcp": {
        "best_for": "PubMed, Semantic Scholar, IEEE, Crossref, and other academic API aggregation",
        "tools": "paper_search, paper_download, paper_read depending on provider configuration",
    },
    "manual-fallback": {
        "best_for": "queries requiring human judgment, unavailable MCP credentials, or privacy constraints",
        "tools": "manual execution and pasted results",
    },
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


def strip_ticks(value: str) -> str:
    value = value.strip()
    if value.startswith("`") and value.endswith("`"):
        return value[1:-1].strip()
    return value


def parse_search_plan(path: Path) -> list[dict[str, str]]:
    rounds: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in read_text(path).splitlines():
        round_match = re.match(r"^###\s+Round\s+(\d+)\b", line.strip(), re.I)
        if round_match:
            if current and current.get("query"):
                rounds.append(current)
            current = {"round": round_match.group(1), "source": str(path)}
            continue
        if current is None:
            continue
        field_match = re.match(r"^-\s+([^:]+):\s*(.*)$", line.strip())
        if field_match:
            key = field_match.group(1).strip().lower()
            current[key] = strip_ticks(field_match.group(2))
    if current and current.get("query"):
        rounds.append(current)
    return rounds


def parse_hop_questions(path: Path) -> list[dict[str, str]]:
    hops: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in read_text(path).splitlines():
        heading = re.match(r"^##\s+(hop\S+)", line.strip(), re.I)
        if heading:
            if current:
                hops.append(current)
            current = {"round": heading.group(1), "goal": "Verify multi-hop relation", "bucket": "multi-hop verification"}
            continue
        if current is None:
            continue
        field_match = re.match(r"^-\s+([^:]+):\s*(.*)$", line.strip())
        if field_match:
            key = field_match.group(1).strip().lower()
            current[key] = strip_ticks(field_match.group(2))
    if current:
        hops.append(current)
    out: list[dict[str, str]] = []
    for hop in hops:
        query = hop.get("query expansion") or f"{hop.get('start anchor', '')} {hop.get('target claim/entity', '')}".strip()
        if query:
            out.append(
                {
                    "round": hop.get("round", "hop"),
                    "goal": hop.get("goal", "Verify multi-hop relation"),
                    "bucket": hop.get("bucket", "multi-hop verification"),
                    "query": query,
                    "success signal": "find source-level support, contradiction, or insufficiency for the hop",
                    "source": str(path),
                }
            )
    return out


def collect_rounds(task_root: Path) -> list[dict[str, str]]:
    rounds = parse_search_plan(task_root / "search_plan.md")
    rounds += parse_search_plan(task_root / "multi_hop" / "search_plan.gear.md")
    rounds += parse_hop_questions(task_root / "multi_hop" / "hop_questions.md")
    return dedupe_rounds(rounds)


def dedupe_rounds(rounds: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for round_item in rounds:
        query = round_item.get("query", "").strip()
        if not query or re.search(r"<.*>", query):
            continue
        key = re.sub(r"\s+", " ", query).casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(round_item)
    return out


def route_query(query: str, bucket: str) -> tuple[str, str, list[str]]:
    lower = f"{query} {bucket}".lower()
    reasons: list[str] = []
    if re.search(r"\barxiv\b|\d{4}\.\d{4,5}|cs\.|stat\.|math\.|hep-|quant-ph|eess\.", lower):
        reasons.append("arXiv-specific terms or identifiers detected")
        return "arxiv-mcp-server", "arxiv", reasons
    if re.search(r"pubmed|pmid|pmc|mesh|clinical|biomed|biomedical|medical|protein|genomic|gene|disease|patient|trial|drug|cancer|cell|rna|dna", lower):
        reasons.append("biomedical/PubMed-style terms detected")
        return "academic-mcp", "pubmed/semantic-scholar/crossref", reasons
    if re.search(r"ieee|circuit|wireless|communication|signal processing|antenna|robotics|embedded|hardware", lower):
        reasons.append("engineering/IEEE-style terms detected")
        return "academic-mcp", "ieee/crossref/semantic-scholar", reasons
    if "download" in lower or "pdf" in lower or "full text" in lower or "source document" in lower:
        reasons.append("download/full-text acquisition requested")
        return "paper-search-mcp", "multi-source/pdf", reasons
    if "multi-hop" in lower or "contradiction" in lower or "negative" in lower or "failure" in lower:
        reasons.append("verification or contradiction query benefits from broad multi-source coverage")
        return "paper-search-mcp", "multi-source", reasons
    reasons.append("default broad scholarly discovery route")
    return "paper-search-mcp", "multi-source", reasons


def render_registry() -> str:
    lines = [
        "# MCP Source Registry",
        "",
        "These source adapters are optional. Use only MCP servers that are installed and approved for the current environment.",
        "",
        "| MCP server | Best for | Expected tools | Status | Notes |",
        "|---|---|---|---|---|",
    ]
    for name, meta in SERVERS.items():
        lines.append(f"| `{name}` | {meta['best_for']} | {meta['tools']} | `available|unavailable|unknown` | <fill> |")
    return "\n".join(lines) + "\n"


def render_source_plan(rounds: list[dict[str, str]]) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    lines = [
        "# MCP Source Plan",
        "",
        f"Generated: `{generated}`",
        "",
        "Routes are suggestions. Execute only configured MCP servers and keep results untriaged until verified.",
        "",
        "| Round | Query | Bucket | Recommended MCP | Provider focus | Reason | Result target |",
        "|---|---|---|---|---|---|---|",
    ]
    if not rounds:
        lines.append("| <round> | <query> | <bucket> | `paper-search-mcp` | multi-source | add reviewed search rounds first | `mcp_results.md` |")
    for round_item in rounds:
        server, provider_focus, reasons = route_query(round_item.get("query", ""), round_item.get("bucket", ""))
        reason = "; ".join(reasons)
        lines.append(
            f"| {round_item.get('round', '?')} | `{round_item.get('query', '')}` | {round_item.get('bucket', '<missing>')} | `{server}` | {provider_focus} | {reason} | `mcp_sources/mcp_results.md` |"
        )
    return "\n".join(lines) + "\n"


def tool_hint(server: str, query: str) -> str:
    if server == "paper-search-mcp":
        return f"Use Paper-Search MCP broad search for `{query}`; download OA PDFs for top retained candidates only after triage."
    if server == "arxiv-mcp-server":
        return f"Use ArXiv MCP `search_papers` for `{query}`, then `download_paper`/`read_paper` only for promising candidates."
    if server == "academic-mcp":
        return f"Use Academic-MCP `paper_search` for `{query}`; prefer PubMed/Semantic Scholar/Crossref/IEEE according to provider focus."
    return f"Run manually and paste results for `{query}`."


def render_handoff(rounds: list[dict[str, str]]) -> str:
    lines = [
        "# MCP Query Handoff",
        "",
        "Use this file with configured MCP clients. Do not treat results as retained evidence until triaged.",
        "",
        "## Global capture requirements",
        "",
        "For every result, capture MCP server, tool, provider, original query, title, authors, year, venue, DOI/arXiv/PMID/PMCID/S2 ID, URL, PDF URL, snippet/abstract, and triage status.",
        "",
        "## Query tasks",
        "",
    ]
    for index, round_item in enumerate(rounds, start=1):
        query = round_item.get("query", "")
        server, provider_focus, reasons = route_query(query, round_item.get("bucket", ""))
        lines.extend(
            [
                f"### Task {index}: {server}",
                "",
                f"- Source round: {round_item.get('round', '?')}",
                f"- Bucket: {round_item.get('bucket', '<missing>')}",
                f"- Query: `{query}`",
                f"- Provider focus: {provider_focus}",
                f"- Why this route: {'; '.join(reasons)}",
                f"- Tool hint: {tool_hint(server, query)}",
                "- Save results to: `mcp_sources/mcp_results.md`",
                "- If downloading a PDF, record it in `mcp_sources/mcp_download_manifest.md` and place/copy retained source files under `source_docs/`.",
                "",
            ]
        )
    if not rounds:
        lines.append("- <No runnable queries found; review `search_plan.md` first.>\n")
    return "\n".join(lines).rstrip() + "\n"


def render_results_template() -> str:
    return """# MCP Results

These results are untriaged candidates until verified.

## Result `<id>`

- MCP server: `paper-search-mcp|arxiv-mcp-server|academic-mcp|manual-fallback`
- MCP tool: <tool name>
- Provider/source database: <arxiv|pubmed|semantic-scholar|crossref|ieee|openalex|...>
- Original query: <query>
- Title: <title>
- Authors / year: <authors>, <year>
- Venue: <venue>
- DOI: <doi or none>
- arXiv ID: <id or none>
- PMID / PMCID: <id or none>
- Semantic Scholar ID: <id or none>
- URL: <url>
- PDF URL: <url or none>
- Local file path: <source_docs/path or none>
- Abstract/snippet: <short snippet>
- Role hint: `direct|benchmark|baseline|method|negative-evidence|multi-hop|recency|unknown`
- Triage status: `untriaged|retain|watchlist|reject`
- Follow-up: <download, parse, inspect, add paper note, update verification matrix>
"""


def render_download_manifest() -> str:
    return """# MCP Download Manifest

| Local path | Source URL | MCP server | Tool | Title | DOI/arXiv/PMID | License/OA status | Parse status | Notes |
|---|---|---|---|---|---|---|---|---|
| `source_docs/<file>` | <url> | `<server>` | <tool> | <title> | <id> | <status> | `not_parsed|mineru|docling|both|skipped` | <note> |
"""


def render_status(rounds: list[dict[str, str]]) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    servers = sorted({route_query(item.get("query", ""), item.get("bucket", ""))[0] for item in rounds})
    server_text = ", ".join(f"`{server}`" for server in servers) if servers else "<none>"
    return f"""# MCP Source Status

- Generated: `{generated}`
- MCP source status: `planned`
- Routed query count: `{len(rounds)}`
- Recommended MCP servers: {server_text}
- Results status: `missing|untriaged|triaged|partially_triaged`
- Download status: `none|planned|downloaded|parsed|partially_parsed`
- Current recommended next action: `execute selected MCP queries and paste results into mcp_sources/mcp_results.md`
- Notes: MCP outputs are retrieval candidates until source-level triage and verification.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    rounds = collect_rounds(task_root)
    mcp_dir = task_root / "mcp_sources"
    writes = {
        mcp_dir / "mcp_registry.md": render_registry(),
        mcp_dir / "mcp_source_plan.md": render_source_plan(rounds),
        mcp_dir / "mcp_query_handoff.md": render_handoff(rounds),
        mcp_dir / "mcp_results.md": render_results_template(),
        mcp_dir / "mcp_download_manifest.md": render_download_manifest(),
        mcp_dir / "mcp_status.md": render_status(rounds),
    }
    for path, content in writes.items():
        wrote = write_text(path, content, args.overwrite)
        print(f"{'Wrote' if wrote else 'Skipped existing file'}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
