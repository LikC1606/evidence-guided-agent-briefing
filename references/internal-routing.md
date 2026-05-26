# Internal Routing and Responsibility Matrix

This file defines the internal division of labor for `evidence-guided-agent-briefing`. Use it when multiple integrations could plausibly handle the same work.

The core rule is: every layer has exactly one primary responsibility, one durable artifact surface, and one promotion path into evidence.

## Layer responsibilities

| Layer | Primary responsibility | Owns artifacts | Does not own | Promotion path |
|---|---|---|---|---|
| Task framing | Lock objective, decision, constraints | `search_plan.md` framing sections, `literature_status.md` | retrieval, triage, parsing | informs all downstream artifacts |
| STORM | Discover perspectives, vocabulary, questions, source seeds | `storm/`, generated `search_plan.md`, `paper_map.md` scaffolds | evidence claims, retained papers, agent context | reviewed search rounds only |
| Beaver/Zotero | Search curated user library and local PDF evidence | `zotero_library/` | public discovery, final evidence, parsing pipeline | `beaver_results.md` -> triage -> `shortlist.md` / `paper_notes/` |
| MCP sources | Route public scholarly API / PDF acquisition queries | `mcp_sources/` | private Zotero library, final evidence, parsing pipeline | `mcp_results.md` -> triage -> `shortlist.md` / `source_docs/` |
| Built-in search runner | Lightweight metadata retrieval from reviewed search plan | `retrieval/` | full source verification, PDF parsing | `retrieval/candidates.md` -> triage -> `shortlist.md` |
| Triage | Decide retain / watchlist / reject | `shortlist.md` | raw discovery, parsing, figure generation | retained papers trigger notes and parsing |
| Full-text parsing | Convert retained local source docs into structured text | `source_docs/`, `parsed_docs/` | deciding relevance, writing final claims | parsed output -> checked `paper_notes/` |
| Paper notes | Capture paper-level evidence and task relevance | `paper_notes/` | broad search, generated figures | paper notes -> brief / verification matrix / agent context |
| GeAR-style multi-hop | Generate cross-paper hop questions and verification matrix | `multi_hop/` | discovering broad topics, retaining papers, final evidence | hop queries -> MCP/search/Beaver -> triage -> verification matrix |
| Human brief | Human-editable synthesis and recommendations | `literature_review_brief.md` | raw retrieval logs, unverified graph paths | reviewed brief -> agent context / figure handoff |
| Human review | Record human changes and disagreements | `human_review_decisions.md` | raw evidence mutation | decisions override first-pass synthesis unless contradicted by verified evidence |
| PaperVizAgent handoff | Prepare human-facing figure candidates | `human_figures/` | evidence discovery, quantitative validation | reviewed candidates -> final figure assets; evidence remains in paper notes/brief |
| Agent context compile | Structured execution context for downstream agents | `agent_context.md` | raw search, source parsing, figure generation | compile from reviewed brief + decisions + retained evidence only |
| DeepScientist export | Create quest-consumable handoff and pointer artifact | `deepscientist/`, optional quest `artifacts/evidence_guided_agent_briefing/` | route mutation, evidence ledger auto-merge | handoff -> downstream DeepScientist skill reads `agent_context.md` / brief / paper notes |

## Retrieval source priority

Use this order when sources overlap:

1. `zotero_library/` Beaver/Zotero if the user wants local curated library coverage.
2. `mcp_sources/` for public scholarly APIs, richer sources, or PDF acquisition.
3. Built-in `run_search_plan.py` for lightweight OpenAlex/Crossref/arXiv metadata candidates.
4. Manual web or browser search only when the above cannot answer a necessary source question.

Do not run all sources by default. Choose the smallest source set that resolves the decision.

## Routing rules

### Topic framing

- Use STORM when terms, perspectives, buckets, or vocabulary are unclear.
- Do not use STORM to claim evidence.
- Compile STORM into `search_plan.md`, then review queries before retrieval.

### Local library vs public sources

- Use Beaver/Zotero for the user's private curated library.
- Use MCP sources for public APIs and public/OA PDFs.
- Do not mix Zotero item evidence into `mcp_results.md`; keep it in `zotero_library/`.
- Do not put public MCP candidates into `beaver_results.md`.

### Metadata vs full text

- Use retrieval layers to find candidate papers.
- Use `source_docs/` + `parsed_docs/` for retained full-text parsing.
- MCP read outputs and Beaver passages may accelerate source checking, but retained papers with local source files should still be parsed when parsing materially helps.

### GeAR-style multi-hop

- Use GeAR after anchors or open questions exist.
- GeAR generates missing-hop retrieval tasks, not final claims.
- Route GeAR hop queries to Beaver/Zotero, MCP sources, or built-in search based on source need.
- Update `verification_matrix.md` only after source-level support or contradiction is checked.

### PaperVizAgent figures

- Use PaperVizAgent only after the literature brief is strong enough to support a human-facing figure.
- Do not use figures to introduce new claims.
- Quantitative plots require real data/code verification before acceptance.
- If a figure becomes paper-facing, hand it to `figure-polish` for render-inspect-revise discipline.

## Promotion gates

Nothing becomes evidence until it passes the appropriate gate:

| Input | Gate | Output |
|---|---|---|
| STORM source seed | query review | `search_plan.md` round |
| Retrieval/MCP/Beaver result | title/source/task triage | `shortlist.md` retained/watchlist/reject entry |
| Downloaded source | manifest + parse decision | `source_docs/` and optional `parsed_docs/` |
| Parsed passage | source check | `paper_notes/<paper_id>.md` evidence |
| GeAR hop | support/contradiction check | `multi_hop/verification_matrix.md` status |
| Paper notes + reviewed brief | compile rules | `agent_context.md` |
| Literature bundle | export script | `deepscientist/ds_artifact_record.json` and optional DeepScientist artifact index entry |
| PaperVizAgent candidate | evidence + readability review | `human_figures/final/<figure_id>/` |

## Conflict resolution

When artifacts disagree:

1. Verified source document evidence beats retrieval summaries.
2. Human review decisions beat first-pass synthesis unless they contradict verified evidence.
3. Paper notes beat raw Beaver/MCP/retrieval outputs.
4. Reviewed `literature_review_brief.md` beats generated STORM or GeAR scaffolds.
5. `agent_context.md` must be regenerated if brief or human decisions change.

## Default execution profiles

### Minimal public search

Use when the task is simple or source uncertainty is low:

1. `search_plan.md`
2. `run_search_plan.py`
3. `shortlist.md`
4. `paper_notes/`
5. `literature_review_brief.md`
6. `agent_context.md`

### Local-library-first

Use when the user has a relevant Zotero library:

1. `generate_beaver_query_plan.py`
2. `zotero_library/beaver_results.md`
3. triage into `shortlist.md`
4. public search only for gaps

### Public-MCP-rich

Use when broad public coverage or PDF download matters:

1. `generate_mcp_source_plan.py`
2. execute selected MCP routes
3. `mcp_results.md` + `mcp_download_manifest.md`
4. triage + parse retained sources

### Multi-hop verification

Use when the decision depends on cross-paper chains:

1. normal anchors in `shortlist.md` or brief
2. `generate_gear_retrieval_plan.py`
3. route hops to Beaver/MCP/search
4. fill `verification_matrix.md`
5. update brief and agent context

### DeepScientist handoff profile

Use when a evidence-guided agent briefing must feed an active DeepScientist quest:

1. reviewed `literature_review_brief.md` and preferably `agent_context.md`
2. `export_deepscientist_bundle.py <task_root>`
3. inspect `deepscientist/ds_handoff.md`
4. optionally `--quest-root <quest_root> --register` to create a compact pointer artifact
5. let downstream skills consume `agent_context.md`, brief, and paper notes

### Human-document figures

Use when the output needs human-facing diagrams/plots:

1. reviewed `literature_review_brief.md`
2. `generate_papervizagent_handoff.py`
3. candidate generation outside this skill
4. review checklist
5. final figure assets, optionally via `figure-polish`

## Profile helper

Use `scripts/recommend_execution_profile.py <task_root>` when unsure which integrations to activate. It reads local task artifacts and recommends one minimal execution profile. Flags such as `--zotero`, `--mcp`, `--multi-hop`, and `--figure` can force a profile when the user explicitly asks for one.

## Anti-patterns

Avoid these:

- running every retrieval backend for every task
- treating generated graph triples as facts
- treating Beaver or MCP answers as retained evidence without triage
- parsing every downloaded PDF before deciding if it matters
- compiling `agent_context.md` from raw search artifacts
- using PaperVizAgent to invent unverified claims or quantitative values
- overwriting a reviewed human brief with regenerated synthesis
