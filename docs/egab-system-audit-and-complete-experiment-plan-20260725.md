# EGAB System Audit and Complete Experiment Plan

Date: 2026-07-25

## Decision

The current evidence is promising mechanism evidence, but it is not yet a
paper-complete efficacy result. Continue experiments; do not start the paper
results narrative yet.

## What V14 Actually Implements

EGAB retrieves and freezes source material, compiles a source-grounded
probability `q = P(z=true | E)` for a task property, and samples one advisory
state with common random numbers. The research agent receives that state before
its first proposal and directly generates one hypothesis from an open program
space. EGAB never enumerates or reranks a candidate set.

The induced hypothesis distribution is

```text
pi_q(h | x) = q G(h | x, z=true) + (1-q) G(h | x, z=false).
```

This is a prior-predictive, Thompson-style Bayesian intervention. It is not
online Bayesian optimization and does not require a finite candidate set.

The sampled-state method remains the paper mainline because it has the cleanest
causal estimand. An agent-visible continuous probability card is a useful
ablation, not a replacement for the main method.

## Current Result Audit

The four public-only blocks contain 96 valid cells and 48 matched arm pairs.
All four preregistered weighted candidate effects are positive. Both task
variants within every block are positive, and setting the single largest
positive weighted pair contribution to zero leaves every candidate and final
estimate positive.

The result is nevertheless narrow:

1. Each block contains only four discordant pairs, all positive. The smallest
   possible one-sided sign-test value is therefore `0.0625`.
2. Hill-Valley candidate effects are not majority-win effects: AutoResearch is
   `6/1/5` and DeepScientist is `7/1/4`. Gains come from large, theory-predicted
   route changes rather than broad small improvements.
3. DREAM4 AutoResearch is the only block with a clearly positive raw-pair sign
   test (`9/2/1`, one-sided `p=0.0107`). DREAM4 DeepScientist is `5/2/5`.
4. All headline metrics are public validation metrics from benchmark families
   chosen through development work.
5. Hill-Valley has a real disjoint owner-only test split. The V14 DREAM4
   `owner_eval/hidden` directory is empty. Old DREAM4 snapshots support
   cross-network transfer tests, not a hidden endpoint for the current task.

Detailed recomputation: `docs/egab-v14-robustness-audit.md`.

## Mandatory System Changes

Keep the V14 intervention and make only three reliability changes before new
confirmatory runs:

1. **Metric-blind repair:** after a runtime or output-schema failure, allow one
   implementation-only repair. Freeze the hypothesis, disclose only the error,
   and disclose no metric. Apply the same policy to every arm.
2. **Owner-only endpoint:** every prospective task must have a disjoint hidden
   endpoint frozen before any agent call. Public validation selects the final
   method; hidden evaluation runs once after all methods are sealed and never
   returns feedback.
3. **Prior calibration audit:** require at least eight target-disjoint reference
   cases, leave-one-source direction stability, Brier score and reliability
   reporting over held-out reference cases, and a frozen sensitivity interval
   for any likelihood-ratio update.

Already fixed: evaluator payloads with non-OK status or
`submission_valid=false` are invalid, and the valid alternate Codex skill path
is accepted by the tool audit.

Do not add candidate reranking, route menus, online posterior updates, or a
large multi-agent controller. Those changes weaken the causal story and are
not needed for the 0-1 paper claim.

## Complete Experiment Package

### E0: Existing-Evidence Reanalysis

- Recompute all four V14 public blocks from archived JSON.
- Report weighted mean, median, IQR, range, wins/ties/losses, task-only effects,
  discordant and same-state strata, largest-hit sensitivity, invalid rate, and
  token/runtime cost.
- Keep Hill-Valley and DREAM4 separate; never pool ROC-AUC with AUPRC.
- Status: complete, but development-conditioned evidence.

### E1: One-Time Endpoint Validation

- Hill-Valley: score every archived raw candidate and public-selected final
  method on the disjoint owner test split. No model calls, feedback, repairs, or
  method changes.
- DREAM4: separately score archived methods on origin-excluded networks. Label
  this `post-public cross-network transfer`, not hidden evaluation.
- Primary quantity: Literature minus Uniform candidate delta under the original
  task-by-stratum weights.
- Secondary quantities: final delta, public-to-external attenuation, invalid
  rate, and per-task effects.
- Hill-Valley status: complete. All `96` sealed candidate/final artifacts were
  evaluated with zero model calls or hidden feedback. Candidate hidden effects
  remained positive in both frameworks, so the no-joint-reversal gate passed.
- DREAM4 cross-network transfer status: pending. Any result remains transfer
  evidence, not same-task hidden validation.
- Evidence status: external/post-public validation, never original
  confirmatory evidence.

### E2: Prospective PriorBench Core

Freeze six previously unused tasks before any treatment call:

- Three anonymous univariate sequence-classification tasks from UCR.
- Three anonymous generated-rule classification tasks from PMLB.
- Exclude every dataset used as a V14 target, development task, or reference
  case.
- Within each family, apply objective eligibility rules and select the first
  three by SHA256 order. Do not screen on Native or treatment outcomes.
- Report all six selected tasks, including failures.

Eligibility is fixed: CPU evaluation under 120 seconds, open Python edit space,
disjoint train/public/hidden splits, a binary structural property, at least
eight target-disjoint reference cases, and a non-neutral calibrated prior with
leave-one-source stable direction.

Run both AutoResearch and real DeepScientist with local Codex using the same
model and reasoning profile. Use four arms:

| Arm | Sources | Prior |
|---|---|---|
| Native | none | none |
| Evidence Only | balanced factor semantics | none |
| Uniform Prior | balanced factor semantics | `q=0.5` sampled state |
| Literature Prior | balanced factor semantics | source-grounded sampled state |

For the primary Literature-versus-Uniform comparison, use six CRN pairs per
task: three discordant, two shared-true, and one shared-false pair. Natural
stratum probabilities, not sample quotas, define the marginal estimator.
Native and Evidence Only use two matched replicates per task and framework.

Total one-round budget:

```text
6 tasks x 2 frameworks x (12 Literature/Uniform cells + 4 control cells)
= 192 cells
```

### E3: Three-Round Persistence

Before E2 outcomes, select one task per family by SHA256. Continue only the
Literature and Uniform trajectories for three rounds in AutoResearch. Keep the
task-start prior frozen; round feedback contains public outcomes only.

Report best-so-far hidden utility after the sealed final round, public
area-under-improvement-curve, time to first improvement, and whether the
round-one advantage persists or reverses. This is a persistence analysis, not
an online-prior experiment.

### E4: Small Mechanism Ablations

Run on the two hash-selected E3 tasks only:

- Literature sampled state versus agent-visible continuous Literature card.
- Correct Literature prior versus permuted/wrong-direction prior.
- Evidence Only versus Native.

These are secondary. They test whether probability quality, rather than extra
text or a generic directional prompt, carries the effect.

## Endpoints and Statistics

Primary endpoint: paired raw first-hypothesis hidden metric, before public
fallback. This measures whether the prior improves the generated research
hypothesis rather than merely the controller's selection policy.

Secondary endpoints: public-selected final hidden metric, public metric,
discordant-minus-same-state contrast, task-level win rate, invalid rate,
tokens, wall time, and source-to-trace citation coverage.

Inference:

1. Estimate task-level stratum-weighted deltas.
2. Bootstrap tasks and within-task replicates hierarchically within each metric
   family; do not pool unlike metrics.
3. Report an exact paired randomization/sign analysis for discordant pairs.
4. Report all tasks and all invalid cells. Primary intention-to-treat scoring
   assigns an invalid candidate the frozen incumbent utility; complete-case
   analysis is sensitivity only.
5. Apply Holm correction only across the two prospective benchmark families.

## Gates

The paper efficacy claim advances only if all conditions hold:

1. Literature exceeds Uniform on the preregistered hidden candidate endpoint
   in both prospective families.
2. At least five of six tasks have positive task-level effects.
3. The discordant contrast is positive and larger than the same-state contrast
   in both frameworks.
4. No arm differs by more than 10 percentage points in invalid-candidate rate.
5. The Hill-Valley hidden audit does not reverse both framework effects.

If a gate fails, report the negative result and narrow the claim. Do not search
for replacement benchmarks after outcomes are visible.

## Paper Boundary

If E1-E4 pass, the defensible claim is: source-grounded task-start predictive
priors causally improve the first hypotheses generated by open research agents,
with gains concentrated where the prior changes the sampled task state. The
paper must not claim universal task improvement, online Bayesian learning, or
industrial-grade autonomous science.
