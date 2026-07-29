# PriorBench V5 Prospective Pilot

## Question

Does a source-derived Bayesian task-start prior improve the first open proposal
of AutoResearch after both treatment and control receive the same diagnostic
likelihood from visible training data?

## Frozen Mechanism

- Latent property: whether a bounded joint-sensitive learner is learnable enough
  at 96 labels to improve ROC-AUC over additive scoring.
- Literature base: `Beta(11,4)`, derived from 13 frozen PMLB benchmark problems
  or generator configurations (`10 true`, `3 false`).
- Uniform control base: `Beta(1,1)`.
- Common likelihood: one fixed four-fold out-of-fold diagnostic on the visible
  96-row training set. Source calibration is frozen before target profiles.
- Update: one task-start posterior by posterior odds = base odds x likelihood
  ratio. No later Bayesian update is allowed.
- Proposal space: open. No route menu, candidate set, utility bridge, reranking,
  or method recommendation is supplied.

## New Tasks

Four anonymous synthetic binary-classification tasks are generated once from a
frozen SHA256 namespace. Their latent states are sampled from the frozen
literature prevalence, and none has appeared in an earlier EGAB run.

The pilot gate uses the first two task IDs fixed by lexical order. The other two
remain reserved and are not used to decide whether the pilot passed.

## Arms

- `LITERATURE_PRIOR`: source packet plus the `Beta(11,4)` posterior after the
  common visible-data likelihood.
- `UNIFORM_PRIOR`: identical source packet and likelihood, but starting from
  `Beta(1,1)`.
- `EVIDENCE_ONLY`: identical source packet without a probability card.
- `NATIVE`: no EGAB source packet or probability card; secondary comparator.

## Execution

- Framework: local AutoResearch through local Codex.
- Model: `gpt-5.6-terra`, medium reasoning.
- Budget: one round, two replicates per task-arm.
- Primary endpoint: raw first-hypothesis owner-hidden ROC-AUC.
- Intention-to-treat: failed/invalid cells retain the frozen starter score; no
  automatic retry.

## Gate

The mechanism gate passes only if all conditions hold:

1. Mean paired `Literature - Uniform` ROC-AUC is positive.
2. Literature is positive on both pilot tasks or wins at least three of four
   replicate-level pairs.
3. Literature does not increase invalid/failure rate.
4. Literature and Uniform do not collapse to the same normalized hypothesis in
   every pair.

`Literature - Native` and `Literature - Evidence-Only` are secondary. A failed
pilot is analyzed but not rerun on the same tasks.
