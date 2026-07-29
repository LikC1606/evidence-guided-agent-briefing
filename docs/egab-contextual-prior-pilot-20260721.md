# EGAB Contextual-Prior Pilot

Date: 2026-07-21

## Question

Can literature improve a research agent by supplying a frozen Bayesian prior
over task mechanisms when a new task has pre-outcome metadata that places it in
a defensible reference class?

The prior changes the startup belief over latent mechanisms. It does not define,
rank, or restrict candidate hypotheses. The downstream hypothesis space remains
open.

## Frozen Task

The first unseen task is NASA C-MAPSS FD001 remaining-useful-life prediction.
It was not used to design the contextual-prior change and has no earlier EGAB
run directory.

- Source commit: `ed40e40e38f95fcfb84a8f48972a3f22a46fbb1d`
- Frozen split seed: `20260716`
- Train: 80 units, 16,490 rows
- Public validation: 20 units, 2,910 rows
- Owner endpoint: 100 units, 13,096 rows
- Budget: 3 rounds, at most 3 public evaluations per round
- Edit surface: `method.py`; open Python hypothesis space

The shared pre-outcome context states that this is run-to-failure turbofan
monitoring with one operating condition, one fault mode, 21 sensor channels,
complete training trajectories, and truncated evaluation trajectories. Labels,
target values, residuals, metrics, hidden outcomes, and sibling runs are excluded.

## Order And Gates

1. Freeze data, context, evaluator, baseline, source manifest, and literature
   prior before any Native agent attempt.
2. Compile with local Codex `gpt-5.6-terra`, `xhigh`, using V12 unchanged gates.
3. Stop and retain a negative result if fewer than two factors are informative,
   source-robust, and decision-separating.
4. Run one treatment-blind Native first-hypothesis screen only after the prior is
   frozen; factors already present in Native context do not pass novelty admission.
5. If admitted, run AutoResearch with Native, Evidence Only, Uniform Prior,
   Literature Prior, and Permuted Prior for 3 seeds and 3 rounds. Replicate with
   DeepScientist only after the block is complete.

Primary outcome is best-so-far normalized utility AUC over rounds. Secondary
outcomes are final RMSE, MAE, NASA score, wall time, tokens, invalid-run rate,
and evidence-use traces. Pilot success requires Literature Prior to beat both
Native and Uniform Prior in mean AUC and in at least 2 of 3 paired seeds. All
failures remain in intent-to-treat results.

## Setup Check

Before prior compilation, the frozen baseline completed in about four seconds:
public RMSE `18.2361` and owner RMSE `25.4389`. These values establish evaluator
health and runtime only. They are forbidden compiler inputs and do not alter any
admission threshold.

The ecological-interaction task is excluded from confirmatory evidence because
it was used to diagnose and repair the prior semantics.
