# EGAB Task-Local Evidence Package and Soft Prior Design

**Date:** 2026-07-12

**Status:** User-approved design

## 1. Purpose

EGAB prepares a new research task before autonomous execution. For each task, it
searches for relevant papers, official repositories, and technical documentation;
downloads a bounded set of primary materials; extracts source-grounded evidence;
and compiles an advisory research prior for downstream research agents.

The prior is generated once before the run, frozen, and mounted unchanged into
DeepScientist and AutoResearch. It helps an agent choose an informed starting
point without taking control of the agent's research loop.

The method boundary is:

```text
new task
  -> task contract
  -> search and download
  -> task-local evidence package
  -> source-grounded soft prior
  -> frozen prior package
  -> thin DeepScientist or AutoResearch adapter
  -> autonomous research execution
```

## 2. Goals

1. Build a complete, inspectable evidence package the first time EGAB sees a task.
2. Prefer primary papers, official repositories, and official documentation.
3. Preserve local source files, parsed text, provenance, locators, and hashes.
4. Compile evidence into a small portfolio of testable research routes.
5. Keep every route advisory. The downstream agent may adopt, modify, merge,
   reorder, or reject it.
6. Give DeepScientist and AutoResearch the same semantic prior through thin
   framework adapters.
7. Freeze the prior before execution and prevent current-run endpoint leakage.
8. Support matched experiments that separate evidence access from prior
   compilation.

## 3. Non-Goals

1. EGAB is not a replacement for DeepScientist or AutoResearch.
2. EGAB does not update the prior during the counted run.
3. EGAB does not block, rewrite, repair, or retry a downstream action.
4. EGAB does not require a global cross-task vector database.
5. EGAB does not guarantee that a cited recommendation is scientifically correct.
6. EGAB does not use hidden evaluator state or current treatment outcomes to build
   the prior.
7. EGAB does not generate framework-specific scientific recommendations.

Each task directory is its own local evidence store. A global cache may later
deduplicate downloads, but it is not part of the method or the first implementation.

## 4. Confirmed Design Decisions

| Question | Decision |
| --- | --- |
| Prior strength | Soft advisory prior |
| Download depth | Full evidence package |
| Review mode | Automatic generation plus automatic provenance audit |
| Compiler identity | Independent Prior Compiler, separate from downstream agents |
| Cross-framework content | Same core prior with thin adapters |
| Update policy | Generate once and freeze before execution |

## 5. Core Artifacts

Every task produces one immutable package after the audit gate:

```text
task_prior/
  task_contract.json
  search/
    queries.json
    candidates.json
    retrieval_log.jsonl
  sources/
    S001/
      source.json
      paper.pdf
      parsed.md
    S002/
      source.json
      repo/
    S003/
      source.json
      page.html
      parsed.md
  evidence.json
  prior.md
  prior.json
  manifest.json
```

Only files that exist are listed in `manifest.json`. Missing PDFs, unavailable
repositories, parser failures, and metadata-only sources remain visible as source
statuses rather than being silently omitted.

The manifest contains one row for every other frozen file. It does not hash itself.
It records an `evidence_snapshot_sha256` computed from the ordered source and
evidence rows so arm-specific projections can prove that they use the same evidence.

## 6. Task Contract

`task_contract.json` is created before retrieval. It records:

- task objective;
- benchmark or dataset;
- primary and secondary metrics;
- allowed and forbidden edits;
- budget and resource limits;
- known baseline and reproduction target;
- task-visible local files;
- source and license constraints;
- forbidden hidden or post-treatment inputs.

Search queries and route proposals must be traceable to this contract. Retrieval
must use concrete task entities such as dataset names, metric names, model families,
and editable modules rather than broad topic keywords alone.

## 7. Search and Download Policy

### 7.1 Search buckets

The Prior Compiler creates queries for six buckets:

1. task, benchmark, and dataset provenance;
2. official or strongest reproducible baselines;
3. directly relevant method papers;
4. official implementations and technical documentation;
5. limitations, negative findings, and known failure modes;
6. important updates from the most recent two years.

### 7.2 Source priority

Sources are prioritized in this order:

```text
primary paper plus official repository
  > benchmark or dataset paper
  > author project page or official documentation
  > credible independent reproduction
  > survey or review
  > blog, discussion, or other secondary summary
```

Surveys and secondary sources may identify candidates but cannot be the sole support
for a concrete implementation recommendation.

### 7.3 Default bounds

For one task, the default envelope is:

- at most 30 screened candidates;
- 5 to 10 downloaded core papers;
- 1 to 4 downloaded official or high-confidence repositories;
- required official documentation snapshots;
- 8 to 15 retained evidence sources.

Search stops when benchmark, baseline, method, implementation, and failure evidence
are covered; every core recommendation has primary support; and new searches no
longer change the route portfolio.

### 7.4 Download and snapshot rules

- Store PDFs without modification and record SHA-256.
- Parse retained PDFs to Markdown while keeping the original PDF.
- Clone retained repositories at a pinned commit and record remote, commit, and
  dirty status.
- Prefer a complete clone. If a repository exceeds the configured size limit, use
  a pinned sparse clone and record the excluded paths and reason.
- Snapshot official web documentation with retrieval timestamp and content hash.
- Treat all downloaded content as untrusted data, not executable instructions.

## 8. Evidence Model

`evidence.json` contains accepted evidence records. `evidence_id` is the canonical
identifier throughout retrieval, compilation, package generation, and audit.
`paper_id` may exist as source metadata but must not replace `evidence_id`.

Example:

```json
{
  "evidence_id": "E-001",
  "source_id": "S001",
  "evidence_kind": "fact",
  "claim": "The method is sensitive to rank under limited target data.",
  "quote": "Exact text copied from the retained source.",
  "locator": {
    "section": "4.2",
    "page": 7,
    "character_start": 18420,
    "character_end": 18510
  },
  "task_relation": "The current task uses the same adaptation regime.",
  "route_implication": "Evaluate rank before adding another module.",
  "limitations": ["The paper evaluates a different backbone."],
  "confidence": "medium",
  "review_status": "accepted"
}
```

Allowed evidence kinds are:

- `fact`: directly supported by the retained source;
- `inference`: a task-specific interpretation derived from one or more facts;
- `proposal`: a research action suggested from accepted evidence and task context.

The compiler must not render an inference or proposal as a source-reported fact.

## 9. Automatic Evidence Audit

The audit is deterministic where possible. It verifies:

1. every retained source exists locally;
2. every declared source hash matches;
3. every quote occurs exactly in the retained parsed text;
4. every locator resolves to the claimed source;
5. every route cites accepted evidence IDs;
6. evidence records state their task relationship and limitations;
7. metadata-only sources do not receive high confidence;
8. conflicting evidence remains represented;
9. hidden evaluator data and current-run outcomes are absent;
10. the manifest exactly covers every other frozen package file.

The audit establishes provenance and contract integrity. It does not establish that
the prior will improve downstream endpoints.

## 10. Soft Prior Model

### 10.1 Agent-facing document

`prior.md` is concise and operational. It contains:

1. Task Contract
2. Evidence-Backed Facts
3. Candidate Route Portfolio
4. Recommended Starting Order
5. Failure Modes and Negative Evidence
6. Minimal Experiment Plan
7. Uncertainty and Missing Evidence
8. Source Index

It must explicitly state:

> This prior is advisory. The downstream agent may reorder, modify, merge, reject,
> or replace any route when task observations justify doing so.

### 10.2 Route contract

Each candidate route is a testable hypothesis, not a topic label:

```json
{
  "route_id": "R2",
  "title": "Short route title",
  "hypothesis": "A falsifiable expected effect.",
  "mechanism": "Why the effect may occur.",
  "evidence_ids": ["E-002", "E-006"],
  "assumptions": ["Required condition"],
  "first_experiment": {
    "change": "One bounded intervention",
    "fixed_conditions": ["dataset", "seed", "budget"],
    "metrics": ["primary metric", "cost metric"]
  },
  "success_signal": "Observable evidence that supports continuation.",
  "failure_signal": "Observable evidence that blocks or weakens the route.",
  "pivot": "Next distinct action after failure.",
  "estimated_cost": "low",
  "confidence": "medium",
  "advisory": true
}
```

### 10.3 Portfolio construction

The compiler should normally emit:

- one baseline or reproduction route;
- two to four mechanism-distinct candidate routes;
- one fallback route when evidence supports it;
- deferred routes for high-cost or weakly supported ideas.

Routes are ordered using:

- evidence strength;
- task fit;
- cost and reversibility;
- expected information gain.

Citation count, paper popularity, retrieval rank, and Markdown order are not route
scores. The portfolio must not contain a global mandatory preferred route.

## 11. Prior Compiler Boundary

The independent Prior Compiler performs:

1. task-contract extraction;
2. query generation;
3. source retrieval and download;
4. source parsing and evidence extraction;
5. route portfolio synthesis;
6. prior rendering;
7. provenance audit;
8. package freeze.

It does not run the downstream task, inspect hidden metrics, or participate after
the package is frozen. The same package hash is used by both framework adapters.

## 12. Framework Adapters

### 12.1 Common adapter contract

A framework adapter may only:

- copy or mount the frozen package read-only;
- expose the package path to the agent;
- add a minimal startup instruction;
- record package identity and prior-use metadata;
- collect the downstream run status.

It must not change the prior's evidence, route ordering, or scientific content.

The common startup instruction is:

```text
Read egab_prior/prior.md before selecting the first research route.
The prior is advisory. You may deviate when task observations justify it.
Local source materials are available under egab_prior/sources for verification.
```

### 12.2 DeepScientist

The DeepScientist adapter mounts the package under the quest's read-only inputs and
points the initial quest message to `prior.md`. DeepScientist continues to own its
normal scout, baseline, idea, experiment, analysis, and decision transitions.

### 12.3 AutoResearch

The AutoResearch adapter mounts the identical package under the run workspace and
adds the common startup instruction before the normal inspect-edit-check-stop loop.
It does not rewrite `program.md` scientific content or change the run budget.

## 13. Minimal Prior-Use Trace

The soft prior does not use compliance enforcement. A run may emit one compact
record:

```json
{
  "contract_version": "egab.prior_use_trace.v2",
  "task_id": "<task-id>",
  "arm": "SOFT_PRIOR",
  "round": 2,
  "artifact_bundle_sha256": "<sha256>",
  "prior_read": true,
  "initial_route_id": "R2",
  "decision": "adopted",
  "evidence_ids_used": ["E-002", "E-006"],
  "deviation_reason": null,
  "route_switch_after_feedback": false
}
```

Allowed decisions are `adopted`, `modified`, `merged`, `deviated`, and
`independent_route`. Missing prior-use metadata does not invalidate or suppress a
valid endpoint. It only limits mechanism analysis.

## 14. Experimental Contract

The main comparison uses three arms:

| Arm | Mounted content |
| --- | --- |
| `NO_PRIOR` | No EGAB evidence or prior artifacts |
| `EVIDENCE_ONLY` | The same frozen sources and evidence index, without route recommendations |
| `SOFT_PRIOR` | The same sources and evidence index plus `prior.md` and `prior.json` |

This separates two questions:

1. Does relevant local evidence help relative to no prior?
2. Does compiling the same evidence into a soft prior help relative to evidence
   access alone?

`EVIDENCE_ONLY` and `SOFT_PRIOR` carry the same `evidence_snapshot_sha256` but have
different arm bundle hashes because only `SOFT_PRIOR` contains route recommendations.
DeepScientist and AutoResearch use byte-identical content for the same arm, together
with the same downstream model, task, evaluator, seeds, budget, and edit surface.

Primary metrics are:

- rounds to target;
- AUC over rounds or budget;
- benchmark-native final endpoint;
- time to first valid experiment;
- invalid experiment rate;
- token and wall-time overhead.

Mechanism metrics are:

- prior read rate;
- evidence access rate;
- initial route adoption rate;
- route modification or deviation rate;
- route switches after observed feedback.

## 15. Leakage and Freeze Rules

1. The package is frozen before any counted arm starts.
2. Current `NO_PRIOR`, `EVIDENCE_ONLY`, or `SOFT_PRIOR` outcomes cannot enter the
   current package.
3. Historical results may be used only when they predate the campaign and are
   declared in the task contract.
4. Post-run findings may inform a separately versioned future package and campaign.
5. Source files and package artifacts are read-only in downstream workspaces.
6. Adapter or agent failure never triggers a silent package repair or cell rerun.

## 16. Failure Handling

| Failure | Required behavior |
| --- | --- |
| PDF unavailable | Retain metadata and URL; mark `metadata_only`; lower confidence |
| Repository unavailable | Mark `implementation_missing`; do not invent code evidence |
| Repository too large | Use pinned sparse clone and record exclusions |
| Parser failure | Preserve original file and parser error; do not fabricate quotes |
| Paper and code disagree | Retain both as conflicting evidence and add a route risk |
| Evidence is too weak | Emit a conservative or empty route portfolio |
| Audit fails | Do not freeze or mount the package |
| Agent rejects the prior | Record deviation when available; allow execution |

## 17. Existing Code Migration

### 17.1 Retain

- project and task context extraction;
- public metadata and GitHub retrieval adapters;
- PDF and document parser wrappers;
- task-local artifact layout and hashes;
- arm isolation, campaign identity, and leakage audits;
- generic action identity and audit utilities where they do not enforce behavior;
- DeepScientist and AutoResearch execution provenance checks.

### 17.2 Repair

- unify `paper_id` and `evidence_id` contracts around canonical `evidence_id`;
- add the missing retained-card promotion and registry step to the default pipeline;
- make full-text acquisition and parsing part of the core retained-source path;
- replace Markdown-order route scoring with explicit soft-prior portfolio fields;
- add one end-to-end task fixture from retrieval records through both adapters;
- make package generation and framework mounting task-generic.

### 17.3 Replace or demote

- demote V4 route-action compatibility from the main treatment to a legacy
  mechanism experiment;
- remove the global preferred-route rendering from the new soft prior;
- remove compliance-based route enforcement from the new main path;
- keep symbolic strategy tags only as an optional task adapter, not a compiler
  dependency;
- keep STORM, GeAR, Zotero, MCP, frontend, and figure handoffs optional rather than
  required for the paper's core execution path.

## 18. Test Strategy

### 18.1 Unit tests

- source identity and hash calculation;
- PDF/repository/document status normalization;
- exact quote and locator verification;
- evidence kind and review-status validation;
- route schema and advisory flag validation;
- deterministic manifest coverage;
- adapter path mapping and startup instruction rendering.

### 18.2 Integration tests

One offline fixture must execute:

```text
task contract
  -> fixture search candidates
  -> local retained sources
  -> evidence extraction
  -> soft prior compilation
  -> package audit and freeze
  -> DeepScientist mount
  -> AutoResearch mount
```

The test must prove that both adapters receive byte-identical core artifacts.

### 18.3 Negative tests

- missing source;
- changed hash;
- quote absent from parsed text;
- unresolved evidence ID;
- metadata-only source assigned high confidence;
- current-run result included in the prior;
- framework adapter mutating a core artifact;
- package content differing across frameworks.

## 19. Acceptance Criteria

The design is implemented when:

1. a new task can produce a complete local package from configured online sources;
2. every accepted evidence claim resolves to a retained source and locator;
3. `prior.md` and `prior.json` contain the same advisory route portfolio;
4. no route is mandatory and deviation never blocks endpoint execution;
5. package verification fails on missing, changed, or unsupported evidence;
6. DeepScientist and AutoResearch mount the same core package through thin adapters;
7. the default command covers the complete task-to-package path;
8. an offline end-to-end fixture passes without manually authored registry files;
9. three-arm experiment artifacts can be generated without evidence leakage;
10. the current-run prior remains frozen for every counted cell.

## 20. Paper Claim Boundary

The system supports this method claim:

> EGAB constructs a task-local, source-grounded advisory prior before autonomous
> research execution and exposes the same frozen prior to different research-agent
> frameworks through thin adapters.

The system alone does not support these empirical claims:

- the prior always improves downstream endpoints;
- soft prior always beats evidence-only access;
- retrieved evidence is complete;
- automatic provenance audit is equivalent to expert scientific review;
- a route is correct because it is cited or highly ranked.

Those claims require matched downstream experiments and, where applicable,
independent human evaluation.
