# EGAB Design Influences

This note records the main external workflows and tool ideas that informed Evidence-Guided Agent Briefing. These are design influences, not required runtime dependencies.

## Core Pattern

EGAB extends a paper-search style workflow into an audited experiment-briefing workflow:

- Search is multi-round and bucketed, not a single keyword query.
- Queries are revised based on retrieval quality.
- Candidate sources are triaged into retained, watchlist, and rejected evidence.
- Human-facing review memos and agent-facing execution briefs are separate artifacts.
- Downstream claims are constrained by explicit evidence and claim boundaries.

## DeepScientist-Style Artifact Discipline

EGAB follows an artifact-first workflow:

- Every major step writes durable files.
- Review surfaces are separate from execution surfaces.
- Agent-consumable artifacts are compact and auditable.
- Quest or downstream-agent handoff does not automatically mutate active runtime state.

## STORM-Inspired Topic Exploration

STORM motivates EGAB's topic-framing layer:

- Build perspectives before narrow search.
- Convert perspectives into search questions.
- Use source seeds and outline drafts only as orientation.
- Require retained evidence before a claim enters `reviewed_memo_v2.md` or `agent_brief.md`.

## GeAR-Style Multi-Hop Retrieval

GeAR motivates a lightweight multi-hop planning layer:

- Treat graph edges and hop questions as retrieval hypotheses.
- Verify each hop against retained evidence.
- Do not promote multi-hop speculation into the execution brief without source verification.

## PaperVizAgent-Style Figure Handoff

PaperVizAgent motivates a human-facing figure handoff layer:

- Figure intents and captions can be generated from reviewed evidence.
- Candidate figures must be reviewed before final use.
- Numeric plots require real data paths and plotting code, not image-only generation.

## Beaver / Zotero Local Library Handoff

Beaver and Zotero motivate local-library retrieval support:

- Generate query plans for a user-curated literature library.
- Capture item keys, passages, page references, and support/contradiction status.
- Treat local-library results as retrieval aids until verified against retained sources.

## Academic MCP Source Adapters

Paper-Search MCP, ArXiv MCP Server, and Academic-MCP motivate source-adapter planning:

- Route query buckets to appropriate scholarly APIs or download tools.
- Capture download provenance and source manifests.
- Treat MCP results as untrusted candidates until triage and source verification.

## MinerU / Docling Parsing Layer

MinerU and Docling motivate an explicit document-parsing layer:

- Use MinerU primarily for scientific PDFs, formulas, tables, multi-column layouts, and scanned pages.
- Use Docling for broad-format parsing, structured JSON/Markdown export, and fallback parsing.
- Treat parsed text as a reading aid, not ground truth.
- Keep original source documents available for verification.

## Boundary

These influences improve retrieval, parsing, review, and briefing structure. They do not by themselves prove downstream endpoint improvement. Endpoint claims still require matched downstream evaluation.
