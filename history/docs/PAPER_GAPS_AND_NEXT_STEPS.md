# EGAB Paper Gaps and Next Steps

## Scope

The paper is now framed around one claim:

> Under the same agent, task, public feedback, evaluator, seed, retry policy,
> and finite budget, EGAB improves autonomous-agent search efficiency by
> reducing wasted search and unsupported terminal choices.

This document records what the repository currently establishes, what it does
not establish, and the work required before that claim is paper-ready. It is a
planning and claim-boundary document, not a result table.

## Current evidence status

| Claim surface | Status now | Interpretation |
|---|---|---|
| EGAB interface and legal-action boundary | `SUPPORTED` | Evidence cards, public-feedback state, reversible influence, candidate routing, and verifier separation are specified and implemented. |
| Artifact and leakage control | `SUPPORTED_AS_PROTOCOL` | Hashes, manifests, workspace audits, ledgers, exclusions, and delayed endpoint access are available as protocol properties. |
| Static card/prose behavior differences | `DEVELOPMENT` | Existing Chem and Yelp pilots show task-specific process or endpoint differences, but they are not adaptive multi-task efficacy evidence. |
| Adaptive EGAB improves agent efficiency | `NOT_ESTABLISHED` | The required model-backed, multi-task, matched `ADAPTIVE_PRIOR` versus `STATIC_CARDS` study is not complete. |
| EGAB improves final endpoint quality | `NOT_ESTABLISHED` | Current effects are heterogeneous, small, or development-only; no universal endpoint claim is justified. |
| Cross-task generalization | `NOT_ESTABLISHED` | A second task surface is useful for mechanics, but independent multi-task confirmation is still missing. |
| Independent human validation | `NOT_ESTABLISHED` | Model-assisted review and automated screening must be called proxy review unless real human edits or scores are recorded. |

The vectorization endpoint null and the static Yelp/Chem results are valuable
boundary evidence. They show why the final paper must separate workflow
efficiency from endpoint superiority and must not present development artifacts
as proof that the adaptive method works.

## What is still missing

### 1. A frozen primary estimand

The paper names several useful metrics, but the confirmatory study still needs
one primary contrast and one primary budget horizon. Freeze:

- primary contrast: `ADAPTIVE_PRIOR - STATIC_CARDS`;
- primary efficiency metric: cost-to-success or fixed-budget utility;
- secondary mechanism metrics: search waste, pivot latency, invalid actions,
  post-contradiction repetition, and candidate retention;
- endpoint metrics: benchmark-native score, best-at-budget, and AUC-over-budget;
- practical-effect and harm thresholds, missing-data rules, and the task-level
  inferential unit.

Do not make DRIY a mediation claim until its construct validity and annotation
reliability are established. It can remain a secondary diagnostic.

### 2. A genuine matched multi-task cohort

The current repository contains development probes, pilots, and mechanics
smokes. It does not yet contain the confirmatory cohort required by the story.
The cohort must be selected without treatment outcomes and should satisfy the
frozen design target of at least six independent tasks, at least three task
families, multiple execution or domain profiles, and roughly 48--64 matched
task-level pairs. Keep every eligible candidate and exclusion reason.

The task set must be frozen before treatment runs. Do not choose tasks because a
pilot effect looked promising, and do not use the Chem or Yelp result tables to
rewrite the prior cards.

### 3. Model-backed four-arm execution

Run the same downstream agent, model/backend, tools, evaluator, launcher, seeds,
public feedback, legal action space, retry policy, and budget in all arms:

`NATIVE`, `EVIDENCE_PROSE`, `STATIC_CARDS`, and `ADAPTIVE_PRIOR`.

The primary comparison is adaptive versus static cards. The other arms identify
evidence-content, representation, and total effects. A smoke test, deterministic
producer, or no-model vectorization run cannot replace this execution.

### 4. Trace-level efficiency instrumentation

Every matched run must retain enough public trace to compute the claim:

- action and feedback sequence with cumulative cost;
- card state, recommended route, selected route, and outside-prior choice;
- valid candidate and incumbent changes;
- repeated settled tests and post-contradiction actions;
- invalid proposals, retries, pivot latency, and finalization;
- endpoint score at fixed budget horizons;
- arm, task, seed, model/version, runtime, and exclusion reason.

Verifier-only annotations must stay outside agent mounts and be replayable from
raw traces. A run without complete provenance is excluded, not silently
imputed.

### 5. Task-level analysis and paper figures

The final analysis must use paired task-level comparisons rather than treating
retries or rounds as independent replications. Report uncertainty intervals,
win/tie/loss counts, heterogeneity, exclusions, and adverse cases. At minimum,
the paper needs:

1. cost-to-success or utility-versus-budget curves;
2. search-waste decomposition;
3. decision-reliability versus abstention or failure cost;
4. per-task and pooled matched contrasts;
5. a Chem case study showing the evaluation surface, not a Chem mechanism
   headline.

### 6. Human-review boundary

Either add independent human/domain review before treatment construction, or
explicitly label every model-based review and automated cohort screen as proxy
review. The paper cannot claim human-in-the-loop validation from another model's
approval.

## Ordered next steps

### P0: Freeze the claim and analysis contract

1. Update the confirmatory specification with the primary contrast, metric,
   horizon, practical effect, harm threshold, and exclusion rules.
2. Run the power/planning command and record the resulting design artifact.
3. Bind the specification, task catalog, cards, arm manifests, evaluator, and
   analysis code in one clean commit.

Acceptance: a read-only freeze report passes, no outcome field appears in the
cohort-selection inputs, and the claim ledger marks the efficiency effect as
`planned`, not `supported`.

### P1: Freeze an outcome-blind cohort

1. Build the complete candidate catalog from task mechanics and executability.
2. Screen every eligible task and record approvals or exclusions.
3. Select the required task/family/profile coverage with the registered seed.
4. Materialize public agent workspaces and verifier-only bundles separately.

Acceptance: cohort coverage, hashes, seeds, evaluator bindings, and exclusion
table pass without looking at treatment outcomes.

### P2: Run the matched study

1. Generate all four arm artifacts from the same frozen evidence bundle.
2. Execute the model-backed agent with identical budgets and seeds.
3. Seal public traces before endpoint access.
4. Open and score endpoints only after every arm is complete.

Acceptance: complete run index, zero forbidden-file exposure, valid workspace
audits, and no post-run mutation of cards or policies.

### P3: Analyze efficiency and failure modes

1. Curate valid runs with explicit exclusions.
2. Compute primary paired task-level effects and uncertainty intervals.
3. Compute mechanism metrics and inspect whether the agent actually used the
   public-feedback state.
4. Preserve null, harmful, stopped, and contradictory outcomes.

Acceptance: the same analysis code reproduces the report from the sealed run
index, and every headline sentence maps to the claim ledger.

### P4: Write and narrow the paper

1. Lead with workflow efficiency, not evidence-card novelty or Chem recovery.
2. Put endpoint gains behind the matched analysis and report negative results.
3. Treat policy-IR history, static Yelp, Chem pilots, and smoke tests as
   supporting or compatibility evidence only.
4. State the model/review/provenance limitations and avoid universal claims.

Acceptance: abstract, README, paper story lock, claim ledger, figures, and
results tables use the same thesis and status labels.

## What to remove from the paper now

- claims that EGAB universally improves endpoint quality;
- claims that static Yelp or Chem pilots validate adaptive EGAB;
- DRIY mediation language without an identification study;
- Bayesian-optimization convergence or regret guarantees;
- independent-human-review wording for proxy review;
- the legacy policy-IR experiment as the primary contribution;
- a Chem mechanism-discovery headline unrelated to agent efficiency.

## Repository artifacts to produce next

The next paper-ready commit should contain, at minimum:

```text
configs/                     frozen primary metric, thresholds, and seeds
docs/confirmatory-protocol-v1.md
docs/PAPER_STORYLINE.md
docs/PAPER_GAPS_AND_NEXT_STEPS.md
artifacts/cohort/             outcome-blind catalog, screen, and exclusions
artifacts/confirmatory/       matched arm manifests and sealed run index
results/process_metrics.*     trace-level efficiency summaries
results/endpoint_metrics.*    task-native endpoint summaries
results/claim_ledger.*        sentence-to-evidence mapping
```

Until these artifacts exist, the safe paper verdict is:

> EGAB provides a specified and auditable outer layer for optimizing
> autonomous-agent search under finite budgets. Its adaptive efficiency effect
> remains a planned matched multi-task evaluation, not an established result.
