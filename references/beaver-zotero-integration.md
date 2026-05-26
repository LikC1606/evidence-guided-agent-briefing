# Beaver / Zotero Integration

Use this reference when `evidence-guided-agent-briefing` should search or verify against a user's curated Zotero library through Beaver or a Beaver MCP bridge.

Beaver is treated as an optional local-library retrieval and evidence-discovery layer. It can help discover papers, source passages, metadata, collection context, related references, and PDF-local evidence from a user's Zotero library.

This integration does not assume Beaver is installed, does not call Beaver's backend directly, and does not treat Beaver answers as final evidence. It creates durable handoff files that can be run manually in Beaver/Zotero or connected to Beaver MCP when available.

## Purpose

Use Beaver/Zotero to answer questions such as:

- Do I already have papers in my Zotero library for this task?
- Which saved papers are likely anchor papers for this benchmark, method, or failure mode?
- Which pages or passages in my local PDFs support or contradict a claim?
- Which related references in my library should be checked before broad web search?
- Which Zotero collections/tags already map to the task buckets?

## When to use

Use this layer when:

- the user has an existing Zotero library relevant to the task
- broad web retrieval should be grounded in the user's curated collection first
- retained papers need page-level or sentence-level source checks
- GeAR-style multi-hop questions need local-library evidence hops
- the user asks for Beaver, Zotero, local library search, or MCP-backed literature lookup

Do not use when:

- the user has no Zotero library or does not want local library access
- the task only needs public metadata discovery
- privacy constraints prohibit sending document excerpts or page images to an AI service
- the user expects Beaver to replace triage, parsing, or source verification

## Workflow placement

Recommended order:

1. Initialize the task with `scripts/init_task_bootstrap.sh`.
2. Generate `zotero_library/` query artifacts with `scripts/generate_beaver_query_plan.py <task_root>`.
3. Run the queries manually in Beaver/Zotero or through Beaver MCP if configured.
4. Paste or export results into `zotero_library/beaver_results.md`.
5. Convert useful sources into normal `retrieval/` candidates, `shortlist.md`, and `paper_notes/` only after triage.
6. Use page/passage evidence to strengthen `multi_hop/verification_matrix.md` and `literature_review_brief.md`.

Use:

```bash
scripts/generate_beaver_query_plan.py literature/task-bootstrap/<task_slug> --overwrite
```

The script does not execute Beaver queries. It creates the query plan, MCP handoff, results template, source manifest, and status file.

## Durable artifacts

For task slug `<task_slug>`, optional Beaver/Zotero artifacts live under:

```text
literature/task-bootstrap/<task_slug>/zotero_library/
  beaver_query_plan.md
  beaver_mcp_handoff.md
  beaver_results.md
  zotero_source_manifest.md
  beaver_status.md
```

## Artifact roles

- `beaver_query_plan.md`: human-readable query plan organized by literature buckets and open questions.
- `beaver_mcp_handoff.md`: MCP-oriented prompts and tool-use checklist for external Beaver MCP execution.
- `beaver_results.md`: paste/export target for Beaver answers, citations, page references, and unresolved checks.
- `zotero_source_manifest.md`: source ledger for Zotero items discovered through Beaver.
- `beaver_status.md`: machine-friendly status and next action.

## Query buckets

Unless clearly inapplicable, query the local library for:

- direct task-match papers
- benchmark or dataset papers
- baseline-family papers
- method-family papers
- limitation, failure, or contradiction evidence
- recent papers in the user's library
- multi-hop open questions from `multi_hop/hop_questions.md`

## Evidence discipline

Beaver outputs are retrieval aids, not final evidence.

Do not:

- copy Beaver answers directly into `agent_context.md` as verified facts
- mark a paper retained only because Beaver surfaced it
- trust page references without checking the PDF or parsed text when the claim matters
- expose confidential PDF content to external AI services without user approval

Do:

- keep Beaver results under `zotero_library/` until triaged
- record Zotero item keys, titles, authors, years, collection/tag context, page references, and excerpts
- move only verified papers into `shortlist.md`
- add page-backed evidence to `paper_notes/<paper_id>.md`
- use Beaver results to fill `multi_hop/verification_matrix.md` when a hop is supported, contradicted, or insufficient

## MCP bridge contract

If Beaver MCP is available, use it as a read-only source adapter. A safe MCP handoff should request:

- metadata search over the Zotero library
- semantic related-reference search
- PDF/document lookup for specific Zotero items
- page or sentence-level evidence for a specific claim
- collection/tag context

Record the MCP run manually or automatically in `beaver_results.md`. If MCP does not support a Beaver UI capability, fall back to manual Beaver/Zotero execution.

## Privacy and security

Before using Beaver or Beaver MCP on private libraries, check whether the user is comfortable sending the query, metadata, document excerpts, page images, or PDF-derived text to any external AI service. If not, restrict the plan to local metadata and manual source inspection.

## Relationship to other integrations

- OpenAlex/Crossref/arXiv provide public metadata discovery.
- Beaver/Zotero provides curated local-library discovery and passage checks.
- MinerU/Docling provide controlled local parsing for retained source documents.
- GeAR turns cross-paper evidence gaps into multi-hop queries.
- PaperVizAgent uses reviewed evidence to make human-facing figure candidates.
