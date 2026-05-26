# Workflow Reference

Use this file when the task needs a fuller scholar-style workflow than the concise rules in `SKILL.md`.

## Stage 0: Choose an execution profile

Before running all integrations, choose the smallest profile that can answer the task decision. Use `references/internal-routing.md` as the authority for layer responsibilities and conflict resolution.

Common profiles:

- `minimal-public-search`: reviewed search plan plus built-in metadata retrieval.
- `local-library-first`: Beaver/Zotero before public search.
- `public-mcp-rich`: MCP source routing when public API coverage or PDF download matters.
- `multi-hop-verification`: GeAR-style hop generation after anchors exist.
- `human-document-figures`: PaperVizAgent handoff after a reviewed brief exists.

Do not run every source adapter by default.


## Stage 1: Lock the task objective

Write:

- one-sentence task objective
- the concrete decision this search must support
- known constraints
- likely downstream stage that will consume the result

Examples of decisions:

- choose the first baseline family
- choose whether an external dataset is worth using
- decide whether prompting or fine-tuning should be the starting route

## Stage 2: Define search buckets before retrieval

Before searching, define the expected paper buckets:

- direct task match
- benchmark or dataset
- baseline family
- method family
- negative or contradictory evidence
- recency frontier

Do not let the first retrieval round decide the whole structure of the search.

## Stage 3: Plan retrieval rounds

Plan rounds by intent, not just by query strings.
Typical round intents:

- broad framing round
- baseline search round
- method-family round
- benchmark or dataset round
- anchor-paper citation round
- contradiction round
- recency sweep

For each round, record:

- round goal
- query or subqueries
- target bucket
- success signal
- failure signal

## Stage 4: Run broad retrieval

Start broad enough to discover the neighborhood, but still tied to the task.
Avoid:

- ultra-narrow first queries that miss the field
- broad philosophical or social framing queries that swamp the task

## Stage 5: Judge and repair

After each round, assign one quality label:

- `good`
- `broad-noisy`
- `wrong-field`
- `too-thin`
- `too-generic`
- `over-constrained`

Then log:

- previous query
- new query
- what changed
- why it changed
- whether relevance improved

## Stage 6: Cluster and triage

Build a paper map that groups candidates by:

- task fit
- dataset or benchmark role
- baseline family
- method family
- negative evidence
- recency

Then classify each paper as:

- `retain`
- `watchlist`
- `reject`

Retention should be conservative.

## Stage 7: Citation chasing

When a strong anchor paper appears:

- inspect its references for foundational or benchmark-defining papers
- inspect newer papers that cite it when possible
- keep only those that materially change the decision space

Do not citation-chase endlessly.
Use it to fill obvious holes around anchor papers.

## Stage 7.5: Optional GeAR-style multi-hop retrieval

When initial anchors exist but the decision depends on cross-paper evidence chains, generate GeAR-style retrieval artifacts under `multi_hop/`.

Use this stage to:

- turn anchor papers, methods, benchmarks, and limitations into graph seed triples
- write hop questions that require multiple papers to answer
- generate expanded search rounds for missing links
- create a verification matrix before claims enter the brief

Do not treat graph paths as evidence until the papers are triaged and verified.

## Stage 8: Contradiction and failure sweep

Run at least one deliberate search for:

- limitations
- failures
- negative results
- mismatch between settings
- papers arguing against a tempting but weak route

This stage prevents overconfident literature summaries.

## Stage 9: Recency sweep

Run a last pass focused on recent work, usually the last `1-2` years.
Use this to check whether older baseline instincts are already outdated.

## Stage 10: Human-facing synthesis

Write `literature_review_brief.md` for a researcher, not for an agent.
It should be editable prose with explicit recommendations and open questions.

It should help a human reviewer answer:

- which papers actually matter?
- which route looks strongest?
- what is still uncertain?
- what should the agent do next?

## Stage 10.5: Optional full-text parsing

If retained papers are available as local PDFs or Office documents, parse them into structured text before detailed note-taking.

Recommended use cases:

- long appendices
- benchmark setup extraction
- table-heavy papers
- formula-heavy papers where text extraction quality matters

Use the parsed output to accelerate reading, but verify important claims against the source document.

For a suggested integration path, read `references/mineru-integration.md`.

## Stage 10.75: Optional human-facing figure handoff

If the reviewed literature brief will support a human-facing document, create figure intents before compiling the final agent context.

Recommended outputs:

- `human_figures/figure_intents.md` for proposed diagrams or plots
- `human_figures/papervizagent_handoff.md` for a PaperVizAgent-ready prompt bundle
- `human_figures/figure_review_checklist.md` for evidence and readability checks
- `human_figures/figure_status.md` for candidate review state

Use this stage for candidate generation only. Keep evidence claims traceable to retained papers and the literature brief. For quantitative plots, require real data/code verification before final acceptance.

## Stage 11: Human review bridge

If a human edits the review brief, record the changes in `human_review_decisions.md`.
At minimum, capture:

- papers promoted or demoted
- changed baseline recommendations
- newly added constraints
- unresolved disagreements

## Stage 12: Compile agent context

Compile `agent_context.md` from:

- reviewed human brief
- human review decisions
- retained paper notes

The compiled document should favor:

- structured decisions
- constraints
- prioritized actions
- clear prohibitions

over long narrative prose.
