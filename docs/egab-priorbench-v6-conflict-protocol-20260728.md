# PriorBench V6 Conflict Pilot Protocol

## Question

Does a source-derived Bayesian base rate improve the first hypothesis of an
open-space research agent when the task-visible likelihood conflicts with that
base rate?

## Intervention

- `LITERATURE_PRIOR`: source-derived `Beta(11,4)` followed once by the frozen
  visible-task likelihood.
- `UNIFORM_PRIOR`: `Beta(1,1)` followed once by the identical likelihood.
- Both arms receive the same mechanism-neutral property text and source
  references.
- Neither arm receives a result-bearing evidence excerpt. Downloaded source
  results are used by the prior compiler; they are not a second uncontrolled
  channel into proposal generation.
- No candidate set, reranking, utility bridge, online update, or route menu is
  supplied. The hypothesis and Python implementation spaces remain open.

## Tasks

Use a fresh deterministic namespace and candidate IDs starting at 05, leaving
the frozen V5 tasks 03/04 untouched. Select the first four candidates whose
fixed four-fold visible-training diagnostic is negative. Selection may inspect
only the 96 labeled training rows and may not inspect public or hidden endpoint
metrics, latent state, generator family, or treatment outcomes.

For every selected task the assigned probabilities are expected to be about
`0.6322` for Literature and `0.3846` for Uniform. This is a conflict-focused
manipulation pilot, not a population performance estimate.

## Execution

- Four tasks, two arms, one replicate, one round: eight cells and sixteen model
  calls.
- AutoResearch through local Codex, `gpt-5.6-terra`, medium reasoning.
- Serial execution with a short stage cooldown; no scientific or automatic cell
  retry.
- Primary endpoint: raw first-hypothesis owner-held ROC-AUC.
- Invalid cells receive the frozen starter metric by intention to treat.

## Gate

Pass only if all conditions hold:

1. Mean Literature minus Uniform ROC-AUC is positive.
2. Literature is positive on at least three of four tasks.
3. Literature wins at least three of four task pairs.
4. Literature has no higher invalid count than Uniform.
5. At least two task pairs differ in post-hoc semantic mechanism family.

Semantic coding is analysis-only and cannot constrain proposal generation.

## Stop Rule

If the gate fails, do not consume V5 tasks 03/04 and do not start a
DeepScientist expansion. Diagnose the single pilot once and revise the claim or
intervention before another run.
