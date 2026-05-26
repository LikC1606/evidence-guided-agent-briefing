# STORM Integration

Use this reference when `evidence-guided-agent-briefing` needs early topic exploration, perspective discovery, question generation, or a Wikipedia-style overview draft before scholar-style paper triage.

## Purpose

STORM is a topic-level knowledge curation pattern, not a replacement for literature evidence review.

Use STORM-inspired work to:

- identify multiple stakeholder or methodological perspectives
- generate a question bank before retrieval
- draft a topic outline before paper clustering
- collect an initial source pool for later scholarly filtering
- surface controversies, missing viewpoints, and terminology variants

Do not use STORM output as final evidence.
Every claim that affects baseline, benchmark, or method decisions must be traced to retained papers and verified source documents.

## Recommended placement

STORM belongs before or alongside the first search rounds:

1. lock the task objective
2. run STORM-inspired topic exploration
3. convert perspectives and questions into `search_plan.md`
4. run scholar-style retrieval and citation chasing
5. retain / watchlist / reject papers
6. parse local full text with MinerU / Docling
7. write verified `paper_notes/`
8. compile the human-reviewed brief into `agent_context.md`

## Artifact layout

For task slug `<task_slug>`:

```text
literature/task-bootstrap/<task_slug>/storm/
  topic_framing.md
  perspectives.md
  question_bank.md
  source_seeds.md
  outline_draft.md
  storm_report_draft.md
  storm_limitations.md
```

## Artifact roles

- `topic_framing.md`: task framing, terms, synonyms, adjacent fields, exclusion boundaries.
- `perspectives.md`: viewpoints such as benchmark, baseline family, method family, application, failure, and deployment perspectives.
- `question_bank.md`: questions to drive search rounds, contradiction sweeps, and recency sweeps.
- `source_seeds.md`: URLs, papers, datasets, and terms surfaced by STORM-style exploration.
- `outline_draft.md`: draft structure for `paper_map.md` or `literature_review_brief.md`.
- `storm_report_draft.md`: optional overview draft for human orientation only.
- `storm_limitations.md`: suspected source bias, missing viewpoints, unverified claims, and follow-up checks.

## Conversion rules

Convert STORM artifacts into durable literature workflow artifacts:

- perspectives -> search buckets
- question bank -> planned search rounds
- source seeds -> candidate retrieval list, not retained papers
- outline draft -> `paper_map.md` draft structure
- report draft -> human orientation only
- limitations -> contradiction / failure sweep queries

## Evidence discipline

Treat STORM outputs as unverified scaffolding.

Required guardrails:

- Do not compile `agent_context.md` directly from STORM reports.
- Do not mark a paper as retained only because STORM mentioned it.
- Do not treat web citations as equivalent to scholarly evidence.
- Promote a STORM source only after paper-level triage and, when possible, source-document parsing.
- Record where STORM changed the search plan, but keep verified claims in `paper_notes/` and `literature_review_brief.md`.

## Future full integration

A later implementation may add a wrapper around Stanford OVAL STORM / knowledge-storm.
Until then, this skill uses a lightweight STORM-inspired contract: perspective discovery, question asking, source seeding, outline drafting, and limitation tracking.

## Compile to search plan

After extracting local project context, first compile it into STORM-style retrieval artifacts:

```bash
scripts/compile_project_context_to_storm.py literature/task-bootstrap/<task_slug> --overwrite
```

This writes context-derived `storm/topic_framing.md`, `storm/question_bank.md`, `storm/question_tree.md`, `storm/source_seeds.md`, and `storm/storm_limitations.md`. The generated questions are retrieval hypotheses, not route recommendations or endpoint evidence.

After reviewing `storm/question_bank.md`, `storm/source_seeds.md`, and `storm/storm_limitations.md`, compile them into retrieval artifacts:

```bash
scripts/compile_storm_to_search_plan.py literature/task-bootstrap/<task_slug> --overwrite
```

The compiler writes:

- `search_plan.md`
- `search_log.md`
- `paper_map.md`

Review the generated queries before retrieval. Seeds remain unverified until normal triage promotes them.

If the STORM files still contain only placeholders, `compile_storm_to_search_plan.py` uses `project_context.md` and `task_context.json` as a fallback to avoid placeholder search plans.

The compiler accepts the template table format for `storm/source_seeds.md` and common Markdown list variants such as `- seed`, `* seed`, `+ seed`, numbered items, task-list items, Markdown links, and `seed: note` entries. Table format remains recommended because it preserves type, rationale, and follow-up action for human review.

## Execute reviewed search plan

After query review, run metadata retrieval:

```bash
scripts/run_search_plan.py literature/task-bootstrap/<task_slug> --provider full --rounds 6 --per-query 8
```

Optional provider modes:

- `openalex`: default broad scholarly metadata retrieval.
- `crossref`: DOI-centered publisher metadata retrieval.
- `arxiv`: arXiv Atom API retrieval with PDF links when available.
- `semantic-scholar`: Semantic Scholar paper metadata retrieval when rate limits allow.
- `github`: GitHub repository search for implementation evidence; not scholarly evidence.
- `both`: merge and deduplicate OpenAlex and Crossref candidates.
- `all`: merge OpenAlex, Crossref, and arXiv candidates.
- `full`: merge OpenAlex, Crossref, arXiv, Semantic Scholar, and GitHub candidates with `evidence_type`/`source_type` labels.
- `dry-run`: validate planned query extraction without network retrieval.

Outputs:

- `retrieval/candidates.md`: human triage surface.
- `retrieval/raw_results.jsonl`: machine-readable candidate records.
- `retrieval/retrieval_summary.json`: includes evidence/source-type counts for coverage auditing.

For non-paper source seeds, run:

```bash
scripts/collect_nonpaper_sources.py literature/task-bootstrap/<task_slug> --overwrite
```

This collects typed technical/project/local sources from `storm/source_seeds.md`, `nonpaper_sources.md`, `technical_sources.md`, `mcp_sources/mcp_results.md`, and default task-local files. Outputs go to `retrieval/nonpaper_sources/`.
- `retrieval/retrieval_summary.json`: run summary and top candidates.
- `retrieval/search_log.generated.md`: generated retrieval log; pass `--overwrite-log` only after accepting it.

These outputs are candidate metadata only. They do not replace source-document parsing, paper notes, or retained-paper evidence checks.

If the search plan still contains only placeholder queries, `--provider dry-run` writes empty retrieval artifacts and exits successfully so initialization and UI plumbing can be tested before real queries are ready. Non-dry-run providers still stop and ask for reviewed runnable queries.
