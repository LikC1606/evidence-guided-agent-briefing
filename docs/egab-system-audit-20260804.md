# EGAB System Audit - 2026-08-04

## Verdict

The latest sampled-state experiment was not the intended EGAB system. It tested
randomized advice states rather than a literature-derived Bayesian startup
distribution. The direct-probability path is the correct base, but its SICK
prior was not valid enough to support an efficacy conclusion.

## Defects Found

1. `p=0.857` for SICK came from five supporting and zero opposing source
   families. Leave-one-out scoring on those selected positives is circular.
2. The sampled-state path discarded `p` and made independent LLM variation
   dominate the treatment contrast.
3. The retrieved NLI evidence supported a broad lexical-overlap claim, not the
   target-specific claim that a particular meaning-sensitive construction would
   improve SICK Spearman by at least `0.03`.
4. Historical protocols added changed-argmax tests, neutral-optimum generation,
   candidate diagnostics, and living-prior logic that are unnecessary for the
   first paper result.
5. Documentation simultaneously described direct probability and sampled state
   as the main treatment.

## Locked Minimal Design

`frozen task -> frozen sources -> one direct prior brief -> open agent proposal -> hidden score`

The brief contains one probability-bearing scientific property, source locators,
scope, observable predictions, and falsifiers. It is supplied once
before round 1. EGAB does not generate, rank, or restrict actions.

The main arms are `NATIVE`, `EVIDENCE_ONLY`, and `LITERATURE_PRIOR`. The primary
contrast is Literature minus Evidence-only. Uniform probability is optional and
sampled state is historical only.

## Code Correction

Paper-facing finalization now rejects a reference cohort when all counted
observations have the same state. This prevents a support-only search from being
admitted merely because its leave-one-out score beats `p=0.5`.

## Remaining Work

Use a fresh, fast task whose literature contains matched, transportable outcomes
and whose Native agent has measurable first-round headroom. Freeze the task and
protocol before compiling its prior. Run a small three-arm public pilot first;
do not call the hidden evaluator unless the prior is valid and the public blocks
are complete.
