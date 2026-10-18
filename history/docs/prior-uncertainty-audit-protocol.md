# Does uncertainty in a prior change an agent's validation decision?

2026-10-06. Freeze source evidence, all first-stage payloads and the shared
validation-reveal template before requests. This is a development intervention
on already inspected pipelines/populations, not an independent confirmatory
trial. No new fitting or feature execution is planned.

## Question

Does giving uncertainty alongside a truthful historical comparison change
whether the agent requests current validation, and does that decision improve
the final selected endpoint? Separate validation requests, action changes,
delivery and endpoint MAE. Do not equate more checking with more useful checking.

## Materials and action space

Use the composition and neighbor comparisons from the preceding utility study.
Their historical include/omit validation MAEs are 0.097624/0.140353 and
0.088388/0.087000. Recover the paired validation errors from the saved original
predictions, with labels and groups from the corresponding source assets.
Compute 2,000 composition-cluster bootstrap draws, base seed 611053 plus the
first four SHA256 bytes of the block name. Use only the 256 validation rows,
not source final scores or any target score. Preserve row weighting and whole
composition groups. The intervals condition on the frozen trained predictors
and give no guarantee about target transfer.

Every first-stage task offers include, omit, or CHECK. CHECK reveals both
already saved target validation MAEs (256 rows) and their paired composition
interval, after which the agent must choose include/omit. Both implemented
actions preserve width and all other columns. Current final labels and scores
are never supplied. The objective is lower final MAE; audit usage is reported
separately because no empirical time/MAE exchange rate is specified.

Optional material has four arms:

- N: no optional material.
- E: historical point estimates, source sizes/metric and a single-split caveat.
- EC: exact E plus a technical provenance paragraph matched to U's extra
  paragraph in whitespace-word count. The extra paragraph repeats existing
  pipeline conditions and contains no new quality measurement or decision rule.
- U: exact E plus the historical paired uncertainty interval, resampling scope
  and limitations. It gives no directive to CHECK, include or omit.

EC controls extra words imperfectly; tokenization and semantic content differ.
Any U-EC difference is an exact text intervention, not an isolated internal
uncertainty mechanism. Do not assert matched tokenizer length.

## Cohorts, models and schedule

Reuse C1, C2 and C3's saved include/omit predictions at forest seed 42.
C1 and C2/C3 are the first and subsequent composition-disjoint transfer
cohorts; all final outcomes have been inspected before this development study.
Do not select or drop a cohort, arm or block by its result.

Two models (glm-flash, deepseek-flash) x three cohorts x two blocks x four arms
x two unseeded draws = 96 first-stage calls. There are at most 96 conditional
follow-ups. The cohort name is absent from first-stage prompts: without current
feedback the same block/arm/draw has byte-identical messages across cohorts.
These are repetitions of an identical information state, not six distinct
first-stage scientific tasks. Alternating draws swap include/omit A/B labels.
CHECK always has label C. Shuffle first-stage scheduling with seed 611054.

Use http://47.114.62.223/v1, temperature 0.6, 8192 completion tokens,
JSON-object replies and the previously used disabled-thinking flags, one
transport attempt and 240-second timeout. Record aliases and actual response
model/usage. Two request workers. No retries, repaired outputs or changed
budgets. If both initial requests for a model fail at service level, stop its
remaining first-stage calls and retain all planned cells in accounting.
Do not replay unresolved starts. Conditional replies append the initial
assistant action and the exact frozen current-validation module.

## Outcomes and simple comparators

Report each model/block/arm's planned/delivered first decisions, CHECK frequency,
final delivery and include/omit frequency, with cohort-level selected MAEs.
Repeated decisions reuse the same predictors. Report U-E and U-EC within
each frozen cohort/block/draw/model descriptively, without treating call pairs
as coupled randomness or claiming causal mediation.

Always include, historical-point minimum and always CHECK/current-validation
minimum are comparators. The fourth comparator checks only when the historical
paired interval spans zero, otherwise selects the historical minimum; after
CHECK it selects the current-validation minimum. This is an information/action-
matched deterministic policy for U, not a learned policy. Also report the final
better-option oracle as a diagnostic unavailable to any agent.

Keep invalid and unrun outputs in planned delivery denominators; unavailable
choices have no imputed MAE. Do not compare delivered-only means without their
delivery counts. No significance tests or claim of net computational benefit:
CHECK reveals saved scores, so call count is not a measured experiment cost.

Artifacts: `paper/analysis/results/prior_uncertainty_audit_raw/`.
Runner: `paper/analysis/run_prior_uncertainty_audit.py`.
