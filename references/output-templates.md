# Output Templates

Use these as minimum templates. Adapt them to the task instead of copying blindly.

## Task slug rule

- lowercase letters, digits, and hyphens only
- derive the slug from the task objective, not from a temporary query
- keep it short and stable

## `search_plan.md`

```md
# Search Plan

## Task objective

<one sentence>

## Decision to support

<one sentence>

## Search buckets

- direct task match
- benchmark or dataset
- baseline family
- method family
- contradiction or negative evidence
- recency frontier

## Planned rounds

### Round 1
- Goal: <goal>
- Bucket: <bucket>
- Query: `<query>`
- Success signal: <signal>
```

## `search_log.md`

```md
# Search Log

## Round 1
- Bucket: <bucket>
- Query: `<query>`
- Quality: `good|broad-noisy|wrong-field|too-thin|too-generic|over-constrained`
- Result summary: <2-4 lines>
- Change for next round: <what changed>
- Why changed: <reason>
- Relevance improved: `yes|no|mixed`
```

## `paper_map.md`

```md
# Paper Map

## Task-match cluster

- <paper>
- <paper>

## Benchmark or dataset cluster

- <paper>

## Baseline cluster

- <paper>

## Method cluster

- <paper>

## Negative-evidence cluster

- <paper>
```

## `shortlist.md`

```md
# Shortlist

## Retained papers

1. <paper title> (`<paper_id>`)
   - Why retained: <reason>
   - Role: `baseline|comparison|inspiration|negative-evidence|low-priority`

## Watchlist

- <paper>: <reason>

## Rejected

- <paper>: <reason>
```

## `paper_notes/<paper_id>.md`

```md
# <paper title>

- Citation: <citation or URL>
- Role: `baseline|comparison|inspiration|negative-evidence|low-priority`
- Task relevance: <1-3 lines>

## Method summary

<brief factual summary>

## Evidence of effectiveness

<verified evidence>

## Strengths

- <point>

## Weaknesses

- <point>

## Assumptions

- <point>

## Transfer risk

- <point>

## Notes for current task

<how this should affect decisions>
```

## `literature_review_brief.md`

```md
# Literature Review Brief

## Task objective

<one sentence>

## Decision to support

<one sentence>

## Search coverage

- Buckets searched: <summary>
- Anchor papers used: <summary>
- Citation chasing: <summary>
- Recency coverage: <summary>

## Topic clusters

- <cluster>: <what it contributes>

## Retained papers

- <paper>: <why it matters>

## Contradictions and limitations

- <point>

## Recommended route

- Baseline recommendation: <summary>
- Method direction: <summary>
- Avoid for now: <summary>

## Open questions for human review

- <question>

## Confidence

`high|medium|low`
```

## `human_review_decisions.md`

```md
# Human Review Decisions

## Promotions

- <paper or direction>: <reason>

## Demotions

- <paper or direction>: <reason>

## Added constraints

- <constraint>

## Changed recommendations

- <old> -> <new>

## Unresolved disagreements

- <point>
```

## `agent_context.md`

```md
# Agent Context

## Confirmed task framing

- Objective: <one sentence>
- Decision target: <one sentence>

## Approved baseline ranking

1. <baseline>
2. <baseline>

## Reusable method components

- <component>

## Evidence-backed constraints

- <constraint>

## Avoid or low-priority routes

- <route>

## Recommended experiment order

1. <step>
2. <step>

## Required checks

- <ablation or analysis>

## Key papers to consult during implementation

- <paper>
```


## `human_figures/figure_intents.md`

```md
# Human-Facing Figure Intents

These are proposed figures for human-readable documents. They are not evidence.

## Figure `fig1`

- Figure class: `diagram|plot`
- Target surface: `brief|paper|report|whitepaper|slides|docs`
- Audience: <who will read this>
- Main message: <one sentence>
- Evidence anchors: <brief sections or paper_notes paths>
- Candidate caption: <caption draft>
- Data source path: <required for plot, otherwise none>
- Plot code path: <required before final plot acceptance, otherwise none>
- Risks of misinterpretation: <what the figure must avoid>
```

## `human_figures/papervizagent_handoff.md`

```md
# PaperVizAgent Handoff

## Purpose

Generate candidate figures for human review. Do not invent evidence or final quantitative values.

## Task objective

<from literature_review_brief.md>

## Figure request

- Figure ID: `<figure_id>`
- Figure class: `diagram|plot`
- Target surface: `<surface>`
- Main message: <one sentence>

## Method and context text

<selected literature brief excerpts or synthesis>

## Caption draft

<caption>

## Evidence anchors

- <retained paper or brief section>

## Constraints

- Academic, restrained style.
- Labels must be readable after document downscaling.
- Do not add unsupported claims.
- Prefer editable/vector output when available.

## Plot-only requirements

- Data source: <path>
- Variable definitions: <definitions>
- Final chart must be regenerated or verified from data/code.
```

## `human_figures/figure_review_checklist.md`

```md
# Figure Review Checklist

## Evidence checks

- [ ] Figure matches `literature_review_brief.md`.
- [ ] Figure matches cited `paper_notes/`.
- [ ] Caption adds no unsupported claims.
- [ ] Speculative links are marked as speculative.

## Plot checks

- [ ] Data source path exists or placeholder status is explicit.
- [ ] Plotting code path exists before final acceptance.
- [ ] Plotted values match source data.
- [ ] Units, baselines, and uncertainty are explicit.

## Readability checks

- [ ] Main message is clear in a few seconds.
- [ ] Labels are readable after downscaling.
- [ ] Layout avoids decorative clutter.
- [ ] Color choices remain understandable in grayscale or color-vision-deficient viewing.
```

## `human_figures/figure_status.md`

```md
# Human Figure Status

- Figure workflow status: `not_started|handoff_ready|candidates_generated|in_review|accepted|rejected`
- PaperVizAgent run status: `not_run|external_run_complete|skipped`
- Current figure ID: `<figure_id>`
- Candidate directory: `human_figures/candidates/<figure_id>`
- Final directory: `human_figures/final/<figure_id>`
- Verification status: `unreviewed|needs_revision|accepted|rejected`
- Notes: <short note>
```


## `multi_hop/gear_retrieval_plan.md`

```md
# GeAR-Style Multi-Hop Retrieval Plan

## Objective

<what cross-paper decision this plan should verify>

## Anchor memory

- <paper/method/dataset/benchmark/limitation>

## Graph expansion strategy

- Start entity: <anchor>
- Target entity or claim: <target>
- Required hop type: `method->benchmark|benchmark->metric|method->limitation|baseline->dataset|claim->evidence|contradiction`
- Query expansion: <terms>
- Success evidence: <what would verify the hop>
- Failure signal: <what would make the hop weak>

## Retrieval rounds to run

- <round summary>
```

## `multi_hop/verification_matrix.md`

```md
# Multi-Hop Verification Matrix

| Claim or hop | Required evidence | Candidate sources | Status | Notes |
|---|---|---|---|---|
| <claim> | <paper/data/source> | <candidate> | `unverified|supported|contradicted|insufficient` | <note> |
```


## `zotero_library/beaver_query_plan.md`

```md
# Beaver / Zotero Query Plan

## Search-plan-derived Beaver queries

### Round 1: <bucket>

- Query: `<query>`
- Beaver prompt: Search my Zotero library for <bucket> evidence related to <query>. Return Zotero item metadata, collection/tag context, relevant PDF passages with page numbers, and support/contradiction status.
```

## `zotero_library/beaver_results.md`

```md
# Beaver / Zotero Results

## Result `<id>`

- Query: <query>
- Zotero item key: <key>
- Title: <title>
- Authors / year: <authors>, <year>
- Collection / tags: <collection or tags>
- Source type: `metadata|semantic-related|full-document|within-document|pdf-passage|manual`
- Page or location: <page / sentence / section>
- Excerpt: <short excerpt>
- Relation to task: `direct|benchmark|baseline|method|negative-evidence|multi-hop|low-priority`
- Support status: `supports|contradicts|mixed|insufficient|unreviewed`
- Recommended triage: `retain|watchlist|reject|unreviewed`
- Follow-up: <parse PDF, inspect page, add paper note, update verification matrix, etc.>
```


## `mcp_sources/mcp_source_plan.md`

```md
# MCP Source Plan

| Round | Query | Bucket | Recommended MCP | Provider focus | Reason | Result target |
|---|---|---|---|---|---|---|
| 1 | `<query>` | <bucket> | `paper-search-mcp|arxiv-mcp-server|academic-mcp|manual-fallback` | <provider focus> | <reason> | `mcp_sources/mcp_results.md` |
```

## `mcp_sources/mcp_results.md`

```md
# MCP Results

## Result `<id>`

- MCP server: `paper-search-mcp|arxiv-mcp-server|academic-mcp|manual-fallback`
- MCP tool: <tool name>
- Provider/source database: <arxiv|pubmed|semantic-scholar|crossref|ieee|openalex|...>
- Original query: <query>
- Title: <title>
- Authors / year: <authors>, <year>
- DOI: <doi or none>
- arXiv ID: <id or none>
- PMID / PMCID: <id or none>
- URL: <url>
- PDF URL: <url or none>
- Local file path: <source_docs/path or none>
- Role hint: `direct|benchmark|baseline|method|negative-evidence|multi-hop|recency|unknown`
- Triage status: `untriaged|retain|watchlist|reject`
```
