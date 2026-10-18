# EGAB Contribution Upgrade Plan

This document defines how to present EGAB as a stronger research contribution than a standalone Codex skill.

For the venue-facing execution roadmap, see `docs/venue-readiness-roadmap.md`.

## Core Thesis

EGAB should be framed as an **insight-prior and evidence-to-policy compiler for autonomous research agents**.

The paper thesis is that autonomous research agents should not be evaluated only by the quality of their internal search loop. Their starting prior is also an experimental variable. EGAB operationalizes researcher insight and systematic literature priors as an auditable pre-run intervention, then compiles that intervention into a verified policy artifact for downstream search.

The contribution is therefore not that the downstream agent receives more text. The contribution is the isolation, compilation, and evaluation of a human/literature-derived prior while holding the downstream agent, task, budget, and evaluator fixed.

## What EGAB Is Not

- Not a generic paper summarizer.
- Not a prompt-only literature context wrapper.
- Not a fixed route library for one benchmark.
- Not a claim that retrieved literature proves endpoint improvement.
- Not human-in-the-loop validation unless a real human edits, approves, or scores the memo.

## Stronger Contribution Units

### 1. Controlled Insight-Prior Interface

EGAB isolates a missing pre-run channel in AI-scientist systems. The channel can contain:

- researcher insight about promising or risky routes;
- systematic literature priors about which mechanisms are likely to matter;
- prior failures and task-boundary judgments;
- a reviewed starting point before autonomous downstream optimization begins.

This turns human/literature insight from an informal prompt-writing practice into a controlled variable. The corresponding research question is whether such a prior improves early search directionality, reduces wasted attempts, or changes route-adoption behavior under limited budgets.

### 2. Evidence-to-Policy Compilation

EGAB maps heterogeneous inputs into a compact route policy. In paper terms, this is the methodological bridge between unstructured evidence synthesis and measurable downstream agent behavior:

- local project context and benchmark constraints;
- researcher and literature insight priors;
- scholarly, documentation, GitHub, and local-artifact evidence;
- human or proxy review actions;
- route-family priorities, avoid lists, pivot rules, and claim boundaries.

The policy is represented by `policy_ir.json`, not only by `agent_brief.md`.

### 3. Machine-Checkable Policy IR

`policy_ir.json` is the primary audit object. It records:

- contract version;
- evidence cards and evidence IDs;
- route clusters and supporting evidence;
- review actions;
- pivot rules;
- avoid list;
- abstention state;
- claim boundaries;
- generated artifact pointers.

This makes the intervention inspectable and testable rather than hidden inside a free-form prompt.

### 4. Verified Brief Generation

`agent_brief.md` is compiled from the reviewed decision surface and should remain consistent with `policy_ir.json`.

The verifier should catch:

- missing evidence IDs;
- unsupported route clusters;
- missing claim boundaries;
- missing or inconsistent generated artifact references;
- strong-route claims when evidence is insufficient.

### 5. Task-Adaptive Route Taxonomy

EGAB must not hard-code one benchmark's route families into all tasks.

The route taxonomy should be chosen as follows:

- use a domain route pack only when task context or local artifacts explicitly match that domain;
- otherwise derive route-family labels, keywords, priorities, and risks from retained evidence plus task-context anchors;
- treat mismatched route families as retrieval or compilation failure, not valid guidance.
- record the decision in `policy_ir.json` as `route_taxonomy.mode` and `route_taxonomy.lm_domain_pack_used`, so verifiers can reject LM-specific route packs on explicit non-LM tasks.

This distinguishes EGAB from a benchmark-specific prompt engineering trick.

### 6. Review Boundary

The reviewed memo is a quality-control surface before downstream execution.

The review boundary can support:

- correction of project misunderstanding;
- demotion of weak evidence;
- promotion of actionable routes;
- addition of constraints;
- explicit uncertainty and abstention.

When review is done by another model, call it **proxy review**. Do not call it independent human validation.

### 7. Mechanism-Level Post-Run Audit

Endpoint score is not the only evaluation surface.

EGAB should also measure whether the policy changed downstream search behavior:

- frontier adoption rate;
- invalid proposal rate;
- repeated failed-route rate;
- pivot latency;
- route entropy;
- time-to-best;
- valid-run curation and exclusion reasons.

This supports a process-control contribution even when endpoint improvements are mixed.

## Positioning Against Related Work

| Related line | Typical goal | EGAB distinction |
|---|---|---|
| Survey generation systems | collect, organize, and write literature surveys | EGAB compiles evidence into an executable route policy for downstream agents |
| Knowledge curation systems | discover perspectives and source seeds | EGAB treats curation outputs as scaffolding, not final policy evidence |
| Autonomous scientist agents | run end-to-end research loops | EGAB is a pre-execution control layer that can attach to such agents |
| ML-agent benchmarks | evaluate agent task performance | EGAB evaluates and audits how evidence-guided policy changes route behavior |
| Prompt/context baselines | give the agent more prose context | EGAB provides verified policy IR, claim boundaries, and route auditability |
| Warm-start / prior-aware optimization | improve sample efficiency with prior information | EGAB transfers the "better starting prior" question from formal BO/HPO to textual autonomous research-agent trajectories |

## Paper-Facing Claim Ladder

### Conservative Claim

EGAB produces auditable insight-prior and evidence-to-policy artifacts for autonomous research agents and enables route-mechanism analysis under matched budgets.

### Medium Claim

EGAB improves route discipline, auditability, and early search-efficiency indicators relative to no-brief or free-text brief baselines.

### Strong Claim

EGAB improves endpoint performance under matched seeds and equal budgets on selected downstream tasks.

### Unsupported Without More Evidence

- EGAB universally improves endpoint performance.
- Proxy review is equivalent to human expert review.
- Literature retrieval alone causally improves task score.
- Unmatched exploratory comparisons prove causal superiority.

## Recommended High-Impact Experiment

The next experiment should isolate the effect of structure:

1. `NO_BRIEF`: downstream agent receives no EGAB artifact.
2. `FREE_TEXT_BRIEF`: downstream agent receives an unverified prose summary with similar evidence content.
3. `VERIFIED_POLICY_BRIEF`: downstream agent receives `agent_brief.md` backed by verified `policy_ir.json`.

Use `references/structure-vs-prose-protocol-template.md` and validate the machine-readable protocol with:

```bash
scripts/validate_egab_contracts.py --experiment-protocol <task_root>/experiment_protocol.json
```

All arms should keep:

- same downstream agent;
- same model/backend;
- same task;
- same seed set;
- same budget;
- same evaluator;
- same allowed edit surface.

Primary process metrics:

- verifier pass rate;
- frontier adoption rate;
- invalid proposal rate;
- repeated failed-route rate;
- pivot latency;
- route entropy;
- time-to-best.

Endpoint metrics:

- best score by budget horizon;
- AUC-over-rounds;
- best@10/20/50/100 when available.

This experiment directly tests whether EGAB's value comes from structured policy control rather than simply adding more text.
Use `docs/structure-vs-prose-theoretical-analysis.md` as the pre-run causal and claim-boundary analysis before launching this experiment.

## Minimal Acceptance Criteria

Before claiming the upgraded contribution, the repository should support:

- dynamic route-family scoring on at least one non-LM task;
- policy IR schema validation;
- brief-policy consistency verification;
- a route-trajectory audit for downstream runs;
- valid-run curation with explicit exclusions;
- a no-brief vs free-text brief vs verified-policy brief comparison, even if initially small.

## Reviewer-Risk Checklist

- If endpoint results are mixed, lead with process-control and auditability claims.
- If only proxy review is used, say proxy review.
- If route-family scoring uses a domain pack, show why the task matched that domain.
- If a run lacks `policy_ir.json`, do not report frontier adoption.
- If seeds or budgets are unmatched, label the table exploratory.
- If retrieval is noisy, report rejected-source analysis and abstention behavior.
