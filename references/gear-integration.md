# GeAR Integration

Use this reference when `evidence-guided-agent-briefing` needs stronger cross-paper, multi-hop retrieval and verification than a flat search plan can provide.

GeAR is treated as an optional multi-hop retrieval and verification layer inspired by graph-enhanced agentic retrieval. In this skill, GeAR-style artifacts help agents move from isolated papers to connected evidence paths across papers, datasets, methods, claims, and limitations.

This integration does not assume a local GeAR runtime is installed. It creates durable plans and handoff files that can be used with an external GeAR implementation or with the existing `run_search_plan.py` metadata retrieval loop.

## Purpose

Use GeAR-style retrieval to answer questions such as:

- Which benchmark paper supports the evaluation claim used by a method paper?
- Which baseline family is connected to which dataset and failure mode?
- Which recent paper contradicts an older route?
- Which chain of evidence justifies choosing one baseline over another?
- Which missing hop prevents a claim from being trusted?

## When to use

Use this layer when:

- the task requires reasoning across multiple papers
- a route depends on paper A introducing a method, paper B defining a dataset, and paper C reporting a limitation
- citation chasing is returning fragments but not a connected evidence path
- the literature brief has unresolved open questions that require multi-hop verification
- the user asks to strengthen retrieval, cross-paper verification, or graph memory

Do not use when:

- only one paper needs summarization
- a flat search plan already resolves the decision
- the task lacks enough anchors to form graph seeds
- the user only needs implementation after the literature route is settled

## Workflow placement

Recommended order:

1. Run the normal broad retrieval and shortlist pass.
2. Identify retained or high-value anchor papers.
3. Generate GeAR-style artifacts under `multi_hop/`.
4. Convert unresolved hops into additional search rounds.
5. Run retrieval over those rounds with `run_search_plan.py`.
6. Triage candidates normally; do not retain a paper only because it appears in a graph path.
7. Update `paper_notes/`, `literature_review_brief.md`, and `agent_context.md` only after verification.

Use:

```bash
scripts/generate_gear_retrieval_plan.py literature/task-bootstrap/<task_slug> --overwrite
```

Optionally write a runnable expanded plan:

```bash
scripts/generate_gear_retrieval_plan.py literature/task-bootstrap/<task_slug> --write-search-plan --overwrite
scripts/run_search_plan.py literature/task-bootstrap/<task_slug> --provider openalex --rounds 12 --per-query 8
```

By default, the script writes `multi_hop/search_plan.gear.md` plus a `multi_hop/search_plan.md` runner-compatible alias and leaves the main `search_plan.md` unchanged. `--write-search-plan` writes the expanded plan to `search_plan.md` only when you intentionally want the next retrieval pass to use the GeAR-style rounds.

## Durable artifacts

For task slug `<task_slug>`, optional GeAR-style artifacts live under:

```text
literature/task-bootstrap/<task_slug>/multi_hop/
  gear_retrieval_plan.md
  graph_seed_triples.md
  gist_memory.md
  hop_questions.md
  verification_matrix.md
  search_plan.gear.md
  search_plan.md
  gear_status.md
```

## Artifact roles

- `graph_seed_triples.md`: entity-relation-entity seeds extracted from task framing, retained papers, benchmark names, methods, and limitations.
- `gist_memory.md`: compact memory of what is known, what is unresolved, and which anchors matter.
- `hop_questions.md`: multi-hop questions requiring at least two evidence pieces.
- `verification_matrix.md`: claim-to-evidence ledger for checking whether each hop is supported.
- `gear_retrieval_plan.md`: human-readable strategy for graph expansion and retrieval repair.
- `search_plan.gear.md`: named GeAR-style expanded search rounds.
- `search_plan.md`: runner-compatible alias for `run_search_plan.py` when using `multi_hop/` as the task root.
- `gear_status.md`: machine-friendly status and next action.

## GeAR-style retrieval contract

Each multi-hop question should record:

- start entity or anchor paper
- target entity, benchmark, method, limitation, or claim
- required hop type: `method->benchmark`, `benchmark->metric`, `method->limitation`, `baseline->dataset`, `claim->evidence`, or `contradiction`
- query expansion terms
- success evidence
- failure signal
- verification requirement

A hop is verified only when:

- at least one retained or newly triaged paper supports the link
- the source document or paper note confirms the relation
- contradictions are logged rather than hidden
- the relation affects a downstream decision, baseline, method, benchmark, or limitation

## Evidence discipline

GeAR-style graph paths are hypotheses until verified.

Do not:

- compile graph paths directly into `agent_context.md` as facts
- accept generated triples without checking the paper notes or source documents
- let a graph path override human review decisions
- treat semantic proximity as evidence

Do:

- use graph paths to propose better search rounds
- use missing hops to drive contradiction and citation-chasing rounds
- record support and contradiction in `verification_matrix.md`
- promote papers only through normal `retain|watchlist|reject` triage

## Relationship to STORM and PaperVizAgent

- STORM broadens topic framing and question discovery before retrieval.
- GeAR strengthens cross-paper retrieval after initial anchors exist.
- PaperVizAgent turns reviewed evidence into human-facing figure candidates.

A strong workflow is: STORM for perspectives, normal retrieval for candidates, GeAR for multi-hop verification, literature brief for human review, PaperVizAgent for optional figures.
