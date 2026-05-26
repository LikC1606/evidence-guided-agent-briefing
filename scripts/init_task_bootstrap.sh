#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 <task_slug> [base_dir]" >&2
  exit 1
fi

task_slug="$1"
base_dir="${2:-literature/task-bootstrap}"

if [[ ! "$task_slug" =~ ^[a-z0-9-]+$ ]]; then
  echo "Error: task_slug must use lowercase letters, digits, and hyphens only." >&2
  exit 1
fi

task_root="${base_dir%/}/${task_slug}"

mkdir -p \
  "$task_root/source_docs" \
  "$task_root/parsed_docs" \
  "$task_root/paper_notes" \
  "$task_root/evidence_cards" \
  "$task_root/human_figures/candidates" \
  "$task_root/human_figures/final" \
  "$task_root/multi_hop" \
  "$task_root/zotero_library" \
  "$task_root/mcp_sources" \
  "$task_root/deepscientist" \
  "$task_root/frontend" \
  "$task_root/storm"

write_if_missing() {
  local path="$1"
  local content="$2"

  if [[ -e "$path" ]]; then
    return 0
  fi

  printf "%s" "$content" >"$path"
}


write_if_missing "$task_root/storm/topic_framing.md" '# STORM Topic Framing

## Task objective

<one sentence>

## Core terms

- <term>

## Synonyms and adjacent terms

- <term>: <why it matters>

## Exclusion boundaries

- <what not to include>

## Initial uncertainty

- <what is unclear before retrieval>
'

write_if_missing "$task_root/storm/perspectives.md" '# STORM Perspectives

## Benchmark perspective

- <question or viewpoint>

## Baseline-family perspective

- <question or viewpoint>

## Method-family perspective

- <question or viewpoint>

## Application or deployment perspective

- <question or viewpoint>

## Failure / limitation perspective

- <question or viewpoint>

## Recency / frontier perspective

- <question or viewpoint>
'

write_if_missing "$task_root/storm/question_bank.md" '# STORM Question Bank

## Direct task questions

- <question>

## Benchmark and dataset questions

- <question>

## Baseline questions

- <question>

## Method questions

- <question>

## Contradiction and failure questions

- <question>

## Recency questions

- <question>
'

write_if_missing "$task_root/storm/question_tree.md" '# STORM Question Tree

Use this to turn broad topic framing into concrete v2 retrieval buckets.
These are planning hypotheses, not evidence claims.

## route

- Decision question: <which route or workflow family is worth pursuing?>
- Branches:
  - <route candidate>
  - <route candidate>

## benchmark

- Decision question: <which benchmark, dataset, or task setting dominates the literature?>
- Branches:
  - <benchmark family>
  - <benchmark family>

## metric

- Decision question: <which metrics matter for downstream decisions?>
- Branches:
  - <headline metric>
  - <decision-critical metric>

## baseline

- Decision question: <which baselines are the required comparison set?>
- Branches:
  - <baseline family>
  - <baseline family>

## failure_mode

- Decision question: <what breaks, contradicts, or transfers poorly?>
- Branches:
  - <failure mode>
  - <failure mode>

## claim_boundary

- Decision question: <what claims are supported, and where must they stop?>
- Branches:
  - <supported claim>
  - <restriction>
'

write_if_missing "$task_root/storm/source_seeds.md" '# STORM Source Seeds

These are unverified seeds, not retained papers. Promote only after triage.

| Source or term | Type | Why surfaced | Follow-up action |
|---|---|---|---|
| <url / paper / term> | `paper|dataset|benchmark|method|web|term` | <reason> | <query or check> |
'

write_if_missing "$task_root/storm/outline_draft.md" '# STORM Outline Draft

This is an orientation scaffold, not the final literature brief.

## Proposed sections

1. <section>
2. <section>

## Mapping to paper clusters

- <section> -> <expected paper cluster>

## Missing evidence

- <claim or section needing papers>
'

write_if_missing "$task_root/storm/storm_report_draft.md" '# STORM Report Draft

Optional topic overview for human orientation only.
Do not compile agent context directly from this file.

## Overview

<draft overview>

## Claims needing verification

- <claim>

## Candidate citations

- <citation or URL>
'

write_if_missing "$task_root/storm/storm_limitations.md" '# STORM Limitations

## Source bias risks

- <risk>

## Missing viewpoints

- <viewpoint>

## Unverified claims

- <claim>

## Required follow-up searches

- <query or bucket>
'

write_if_missing "$task_root/search_plan.md" '# Search Plan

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
'

write_if_missing "$task_root/project_context.md" '# Project Context

This file must be reviewed before retrieval. Generate a draft with:

```bash
scripts/extract_project_context.py <task_root> --project-root <project_root> --overwrite
```

## Task objective

- <what the downstream agent is trying to improve or decide>

## Local artifacts inspected

- `<path>`: <what it revealed>

## Benchmark and metric

- Benchmark/protocol:
- Metric and direction:
- Non-comparable outputs:

## Budget and resources

- Time/token/GPU/API budget:
- Memory or dependency limits:
- Data availability:

## Allowed and forbidden edits

- Allowed:
- Forbidden:

## Baseline and prior results

- Baseline:
- Prior successful directions:
- Prior failed directions:

## Observed failure modes

- <failure>: <evidence path or log>

## Search implications

- Methods to search for:
- Negative evidence to search for:
- Implementation or documentation sources to search for:
- Exclusion boundaries:
'

write_if_missing "$task_root/task_context.json" '{
  "schema_version": 1,
  "task_objective": "<fill after reviewing project_context.md>",
  "benchmark": "<fill>",
  "metric": "<fill metric and direction>",
  "budget": "<fill time/token/GPU/API budget>",
  "task_regime": "<fill>",
  "allowed_edits": [],
  "forbidden_edits": [],
  "known_baseline": "<fill>",
  "prior_results": "<fill>",
  "failure_modes": [],
  "risk_policy": "<fill>",
  "method_preferences": "<fill if any>",
  "resource_limits": "<fill>",
  "desired_brief_style": "compact executable route policy grounded in reviewed memo",
  "success_rule": "<fill comparable success criterion>",
  "search_implications": {
    "methods_to_search": [],
    "negative_evidence_to_search": [],
    "implementation_sources_to_search": [],
    "exclusion_boundaries": []
  }
}
'

write_if_missing "$task_root/search_log.md" '# Search Log

## Round 1

- Bucket: <bucket>
- Query: `<query>`
- Quality: `good|broad-noisy|wrong-field|too-thin|too-generic|over-constrained`
- Result summary: <2-4 lines>
- Change for next round: <what changed>
- Why changed: <reason>
- Relevance improved: `yes|no|mixed`
'

write_if_missing "$task_root/paper_map.md" '# Paper Map

## Task-match cluster

- <paper>

## Benchmark or dataset cluster

- <paper>

## Baseline cluster

- <paper>

## Method cluster

- <paper>

## Negative-evidence cluster

- <paper>
'

write_if_missing "$task_root/shortlist.md" '# Shortlist

## Retained papers

1. <paper title> (`<paper_id>`)
   - Why retained: <reason>
   - Role: `baseline|comparison|inspiration|negative-evidence|low-priority`

## Watchlist

- <paper>: <reason>

## Rejected

- <paper>: <reason>
'

write_if_missing "$task_root/question_tree.md" '# Question Tree

Use this file to define the decision-question structure before targeted retrieval.
Questions here are the authoritative v2.1 control surface for downstream literature work.

## Questions

- question_id: q_route_1
  bucket: route
  decision_target: <downstream route decision>
  question_text: <exact question to answer>
  must_answer_for_downstream: yes
  evidence_sufficiency_rule: <what counts as enough evidence>
  notes: <optional scope note>
'

write_if_missing "$task_root/coverage_matrix.md" '# Coverage Matrix

Track evidence closure per question, not per paper.

| question_id | bucket | must_answer_for_downstream | retrieved_papers_count | retained_evidence_count | conflicting_evidence_count | latest_paper_covered | negative_evidence_covered | benchmark_specific_covered | closure_status | repair_action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| q_route_1 | route | yes | 0 | 0 | 0 | no | no | unknown | open | run initial targeted retrieval |
'

write_if_missing "$task_root/gap_audit.md" '# Gap Audit

Run this audit after building the evidence registry and coverage matrix, before final memo synthesis.

## unanswered critical questions

- <question_id>: <why still open>

## single-source support

- <claim>: <single supporting source>

## stale evidence

- <question_id>: <missing recency sweep>

## no negative-evidence coverage

- <bucket>: <missing contradiction or limitation search>

## benchmark mismatch

- <question_id>: <mismatch detail>

## metric mismatch

- <question_id>: <mismatch detail>

## unsupported route recommendations

- <route>: <why support is insufficient>

## unresolved contradiction clusters

- <question_id>: <conflicting evidence summary>
'

write_if_missing "$task_root/bootstrap_rubric.md" '# Bootstrap Rubric

Use this rubric to judge bootstrap artifact quality before downstream execution or comparison.

| dimension | score | justification | revision_action |
| --- | --- | --- | --- |
| `coverage` | <1-5> | <why> | <repair action or none> |
| `decision_usefulness` | <1-5> | <why> | <repair action or none> |
| `claim_discipline` | <1-5> | <why> | <repair action or none> |
| `conflict_awareness` | <1-5> | <why> | <repair action or none> |
| `execution_readiness` | <1-5> | <why> | <repair action or none> |
'

write_if_missing "$task_root/memo_for_review.md" '# Memo For Review

This is the canonical human-editable review surface.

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
'

write_if_missing "$task_root/literature_review_brief.md" '# Literature Review Brief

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
'

write_if_missing "$task_root/reviewed_memo_v2.md" '# Reviewed Memo v2

Ground every section in retained evidence cards, not raw retrieval output.

## Topic map

- <topic split>

## Key research questions

- <question>

## Route evidence

- <evidence-card id>: <implication>

## Benchmark evidence

- <evidence-card id>: <implication>

## Metric evidence

- <evidence-card id>: <implication>

## Baseline evidence

- <evidence-card id>: <implication>

## Failure-mode evidence

- <evidence-card id>: <implication>

## Claim-boundary evidence

- <evidence-card id>: <implication>

## Recommended route candidates

- <route>: <why it remains plausible>

## Open risks and uncertainties

- <risk>
'

write_if_missing "$task_root/agent_brief_v2.md" '# Agent Brief v2

Compile this from `reviewed_memo_v2.md`. Keep it executable without rereading the full memo.

## Task objective

- <1-2 sentence objective>

## Preferred route

- <default route>

## Allowed alternatives

- <fallback route>

## Metric contract

- <metric rule>

## Required checks

- <required validation>

## Known failure modes

- <failure mode>

## Claim restrictions

- <restriction>

## Escalation rules

- <when to stop or reopen literature work>
'

write_if_missing "$task_root/retrieval_log_v2.md" '# Retrieval Log v2

Track broad retrieval first, then targeted bucket retrieval, with explicit retained and dropped counts.

## Stage 1: Broad retrieval

- query text:
- objective:
- candidate count before filtering:
- retained count after filtering:
- dropped count after filtering:
- source ids / citations retained:
- notes on vocabulary, topic structure, or screening decisions:

## Stage 2: Bucket retrieval

- bucket name:
- query text:
- candidate count before filtering:
- retained count after filtering:
- dropped count after filtering:
- source ids / citations retained:
- reason retained papers belong in this bucket:
- overlap with prior retained papers:
'

write_if_missing "$task_root/evidence_cards/README.md" '# Evidence Cards

Create one normalized card per retained paper.
Use stable local ids so memo and brief files can cite them directly.

Suggested fields:

- `paper_id`
- `citation`
- `primary_bucket`
- `secondary_buckets`
- `question`
- `core_finding`
- `benchmark`
- `metric`
- `route_implication`
- `failure_implication`
- `claim_implication`
- `transfer_risk`
- `confidence`
'

write_if_missing "$task_root/human_review_decisions.md" '# Human Review Decisions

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
'

write_if_missing "$task_root/deepscientist/ds_handoff.md" '# DeepScientist Evidence-Guided Agent Briefing Handoff

Generate with:

```bash
scripts/export_deepscientist_bundle.py <task_root> --overwrite
```

Register with a quest only when ready:

```bash
scripts/export_deepscientist_bundle.py <task_root> --quest-root <quest_root> --register --overwrite
```
'

write_if_missing "$task_root/deepscientist/ds_next_actions.md" '# DeepScientist Next Actions

- Recommended skill: `<scout|baseline|idea|experiment|write|review|figure-polish|finalize>`
- Action: <action>
- Reason: <reason>
'

write_if_missing "$task_root/deepscientist/ds_evidence_ledger_patch.json" '{
  "schema_version": 1,
  "kind": "literature_evidence_ledger_patch",
  "status": "proposal_unmerged",
  "items": [],
  "notes": "Generated by export_deepscientist_bundle.py. Do not auto-merge."
}
'

write_if_missing "$task_root/deepscientist/ds_export_manifest.json" '{
  "schema_version": 1,
  "generated_at": null,
  "registered": false,
  "files": {}
}
'

write_if_missing "$task_root/frontend/literature_ui_state.json" '{
  "schema_version": 1,
  "kind": "evidence_guided_agent_briefing_frontend_state",
  "generated_at": null,
  "status": "not_started",
  "notes": "Refresh with scripts/generate_frontend_state.py <task_root> --overwrite."
}
'

write_if_missing "$task_root/mcp_sources/mcp_registry.md" '# MCP Source Registry

| MCP server | Best for | Expected tools | Status | Notes |
|---|---|---|---|---|
| `paper-search-mcp` | broad multi-source discovery and PDF download | search/download tools | `available|unavailable|unknown` | <fill> |
| `arxiv-mcp-server` | arXiv search, download, reading | search/download/read tools | `available|unavailable|unknown` | <fill> |
| `academic-mcp` | PubMed, Semantic Scholar, IEEE, Crossref | paper search/download/read tools | `available|unavailable|unknown` | <fill> |
'

write_if_missing "$task_root/mcp_sources/mcp_source_plan.md" '# MCP Source Plan

Generate with:

```bash
scripts/generate_mcp_source_plan.py <task_root> --overwrite
```

Routes are suggestions. Execute only configured MCP servers and keep results untriaged until verified.
'

write_if_missing "$task_root/mcp_sources/mcp_query_handoff.md" '# MCP Query Handoff

Use this file with configured MCP clients. Do not treat results as retained evidence until triaged.
'

write_if_missing "$task_root/mcp_sources/mcp_results.md" '# MCP Results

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
- URL: <url>
- PDF URL: <url or none>
- Local file path: <source_docs/path or none>
- Role hint: `direct|benchmark|baseline|method|negative-evidence|multi-hop|recency|unknown`
- Triage status: `untriaged|retain|watchlist|reject`
- Follow-up: <download, parse, inspect, add paper note, update verification matrix>
'

write_if_missing "$task_root/mcp_sources/mcp_download_manifest.md" '# MCP Download Manifest

| Local path | Source URL | MCP server | Tool | Title | DOI/arXiv/PMID | License/OA status | Parse status | Notes |
|---|---|---|---|---|---|---|---|---|
| `source_docs/<file>` | <url> | `<server>` | <tool> | <title> | <id> | <status> | `not_parsed|mineru|docling|both|skipped` | <note> |
'

write_if_missing "$task_root/mcp_sources/mcp_status.md" '# MCP Source Status

- MCP source status: `not_started|planned|running|results_ready|triaged`
- Routed query count: `<n>`
- Recommended MCP servers: `<servers>`
- Results status: `missing|untriaged|triaged|partially_triaged`
- Download status: `none|planned|downloaded|parsed|partially_parsed`
- Current recommended next action: `<action>`
- Notes: MCP outputs are retrieval candidates until source-level triage and verification.
'

write_if_missing "$task_root/zotero_library/beaver_query_plan.md" '# Beaver / Zotero Query Plan

Generate with:

```bash
scripts/generate_beaver_query_plan.py <task_root> --overwrite
```

These queries target a user curated Zotero library through Beaver or Beaver MCP. Results are untriaged until verified.
'

write_if_missing "$task_root/zotero_library/beaver_mcp_handoff.md" '# Beaver MCP Handoff

Use Beaver MCP, if configured, as a read-only Zotero library source adapter. Record outputs in `beaver_results.md` before triage.
'

write_if_missing "$task_root/zotero_library/beaver_results.md" '# Beaver / Zotero Results

These results are untriaged until verified against source documents or parsed text.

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
'

write_if_missing "$task_root/zotero_library/zotero_source_manifest.md" '# Zotero Source Manifest

| Zotero key | Title | Year | Role | Source evidence | Triage status | Notes |
|---|---|---:|---|---|---|---|
| <key> | <title> | <year> | `baseline|benchmark|method|negative-evidence|multi-hop|unknown` | <page/passage/result id> | `untriaged|retain|watchlist|reject` | <note> |
'

write_if_missing "$task_root/zotero_library/beaver_status.md" '# Beaver / Zotero Status

- Beaver query status: `not_started|planned|manual_running|mcp_running|results_ready|triaged`
- MCP status: `not_configured|configured|manual_only|unknown`
- Results status: `missing|untriaged|triaged|partially_triaged`
- Current recommended next action: `<action>`
- Notes: Beaver results are retrieval aids until checked against retained papers and source documents.
'

write_if_missing "$task_root/multi_hop/gear_retrieval_plan.md" '# GeAR-Style Multi-Hop Retrieval Plan

Generate with:

```bash
scripts/generate_gear_retrieval_plan.py <task_root> --overwrite
```

This plan is for graph-style retrieval expansion only. Generated hops are unverified until checked against retained papers and source documents.
'

write_if_missing "$task_root/multi_hop/graph_seed_triples.md" '# Graph Seed Triples

These are retrieval hypotheses, not verified evidence.

| Subject | Relation | Object | Status | Notes |
|---|---|---|---|---|
| <anchor> | <relation> | <target> | `unverified` | <note> |
'

write_if_missing "$task_root/multi_hop/gist_memory.md" '# GeAR-Style Gist Memory

## Task objective

<one sentence>

## Anchor memory

- <paper/method/dataset/benchmark/limitation>

## Retrieval stance

Use anchors to propose graph expansion queries. Treat links as unverified until paper-level triage confirms them.
'

write_if_missing "$task_root/multi_hop/hop_questions.md" '# Multi-Hop Questions

## hop1

- Start anchor: <anchor paper or method>
- Target claim/entity: <target>
- Required hop type: `method->benchmark|benchmark->metric|method->limitation|baseline->dataset|claim->evidence|contradiction`
- Query expansion: `<query>`
- Success evidence: <what verifies the hop>
- Failure signal: <what makes the hop weak>
- Verification requirement: cite retained paper notes or source documents before promotion.
'

write_if_missing "$task_root/multi_hop/verification_matrix.md" '# Multi-Hop Verification Matrix

| Claim or hop | Required evidence | Candidate sources | Status | Notes |
|---|---|---|---|---|
| <claim> | <paper/data/source> | <candidate> | `unverified|supported|contradicted|insufficient` | <note> |
'

write_if_missing "$task_root/multi_hop/search_plan.gear.md" '# Search Plan

Generated from GeAR-style multi-hop retrieval planning.

## Planned rounds

### Round 1

- Goal: <verify multi-hop relation>
- Bucket: <bucket>
- Query: `<query>`
- Success signal: <signal>
'

write_if_missing "$task_root/multi_hop/gear_status.md" '# GeAR Retrieval Status

- Multi-hop status: `not_started|planned|retrieval_running|triage_needed|verified|insufficient`
- Hops generated: `<n>`
- Main search plan updated: `false`
- Verification status: `unverified|partially_supported|supported|contradicted|insufficient`
- Current recommended next action: `<action>`
- Notes: <short note>
'

write_if_missing "$task_root/human_figures/figure_intents.md" '# Human-Facing Figure Intents

These are proposed figures for human-readable documents. They are not evidence.

## Figure `fig1`

- Figure class: `diagram|plot`
- Target surface: `brief|paper|report|whitepaper|slides|docs`
- Audience: <who will read this>
- Main message: <one sentence>
- Evidence anchors: `literature_review_brief.md`; add specific `paper_notes/<paper_id>.md` paths
- Candidate caption: <caption draft>
- Data source path: <required for plot, otherwise none>
- Plot code path: <required before final plot acceptance, otherwise none>
- Risks of misinterpretation: <what the figure must avoid>
'

write_if_missing "$task_root/human_figures/papervizagent_handoff.md" '# PaperVizAgent Handoff

Generate with:

```bash
scripts/generate_papervizagent_handoff.py <task_root> --figure-id fig1 --task-type diagram --overwrite
```

This handoff is for candidate figure generation only. Generated figures must be reviewed against retained evidence before use in human-facing documents.
'

write_if_missing "$task_root/human_figures/figure_review_checklist.md" '# Figure Review Checklist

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
'

write_if_missing "$task_root/human_figures/figure_status.md" '# Human Figure Status

- Figure workflow status: `not_started|handoff_ready|candidates_generated|in_review|accepted|rejected`
- PaperVizAgent run status: `not_run|external_run_complete|skipped`
- Current figure ID: `<figure_id>`
- Candidate directory: `human_figures/candidates/<figure_id>`
- Final directory: `human_figures/final/<figure_id>`
- Verification status: `unreviewed|needs_revision|accepted|rejected`
- Notes: <short note>
'

write_if_missing "$task_root/agent_context.md" '# Agent Context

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
'

write_if_missing "$task_root/literature_status.md" '# Literature Status

- Status: `not_started`
- Review status: `unreviewed`
- Agent context freshness: `stale`
- Notes: <optional>
'

write_if_missing "$task_root/paper_notes/TEMPLATE.md" '# <paper title>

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
'

echo "Initialized evidence-guided agent briefing task at: $task_root"
