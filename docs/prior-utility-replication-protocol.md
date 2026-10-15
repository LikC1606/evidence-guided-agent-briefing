# Does a historical descriptor recommendation survive new populations?

2026-10-06. Freeze this protocol, source files, and both new splits before
feature extraction or fitting. This is an exploratory follow-up to a selected
same-dataset result, not a new agent efficacy experiment.

## Need map

- Does the source-validation ordering survive two additional disjoint
  populations? Require fixed-program, matched-width contrasts on both cohorts,
  including reversals and all three predefined forest seeds.
- Is a small neighbor benefit distinguishable from held-out composition
  variation? Report paired composition-cluster bootstrap intervals conditional
  on each fitted predictor; do not treat seeds or rows as independent tasks.
- Does target validation justify overriding historical evidence? Compare a
  fixed source-minimum rule with a target-validation-minimum rule. The latter
  has additional target feedback and is not an equal-information baseline.

## Frozen source and populations

Reuse the exact composition and neighbor programs, source-validation MAEs,
RF200 parameters, and same-width include/zero-mask alternatives from
`prior_utility_transfer_raw`. The historical rule includes composition and
omits neighbors. These choices are frozen before any new score.

From the unchanged Matbench log K_VRH archive, exclude every composition group
assigned in both the original diagnosis/recipe cohort and the first utility
transfer cohort, including assigned source groups with truncated rows.
Clean and deduplicate structures as in the preceding transfer study. Order
eligible groups by SHA256 of UTF-8
`prior-utility-replication-20261006:<composition key>`.

Assign whole groups sequentially to C2 train/public/final, then C3
train/public/final, with capacities 1,500/256/512 each. Skip groups exceeding
the remaining capacity and retain them for later assignments. Assert exact
capacities, no within/between-cohort composition overlap, no overlap with either
excluded cohort, and no source-index reuse. Abort rather than change capacities
if insufficient eligible data remain. Neither new labels nor structure quality
influence assignment. These are new populations in one property dataset;
prototype separation and all-development-history separation are not claimed.

## Fixed computation and accounting

Two cohorts x two blocks x include/omit x seeds 42/73/101 = 24 RF200 fits.
Seed 42 is primary. Preserve 165/152 columns, mask only 132 composition or
three neighbor columns, fit median imputation on training data only, and use
one CPU. Reuse the preceding feature worker for extraction plus include/42;
its fit counts toward the 24. Store matrices, predictions, timestamps,
parameters, source/split/prediction hashes, and all extraction outcomes.
Do not search hyperparameters, select programs, repeat failed fits, or extend
the cohort after seeing scores. Compute public and final metrics only after
all 24 predictions have been saved. No model calls are planned: the existing
evidence-equipped agent choices already equal the historical rule.

## Outcomes

For every cohort/block/seed, report public/final include and omit MAEs,
final omit-minus-include MAE, the historical choice, and its regret relative
to the better final option (an oracle diagnostic, not an available policy).
Report the public-minimum choice and its final MAE. Compare both rules with
always include, the observed no-evidence decision in the preceding agent
experiment. Do not label these new rule outcomes as new agent gains.

Use 2,000 bootstrap draws with base seed 611052, sampling final composition
groups with replacement and retaining all rows within each sampled group.
Recompute row-weighted paired omit-minus-include MAE with the sampled group
sums/counts. Report the 2.5/97.5 percentile interval and group count for each
fixed predictor pair. These are conditional resampling diagnostics; they
exclude training variability and do not establish external generalization.
Reuse saved first-cohort predictions solely to give the same diagnostic for
that already inspected result; clearly mark C1 as retrospective.

Report every planned cell. Two blocks, three seeds, and three observed cohorts
are not eighteen independent tasks. Directional agreement across seeds within
one cohort is a sensitivity result. Do not pool it into a significance test.

Runner: `paper/analysis/run_prior_utility_replication.py`.
Artifacts: `paper/analysis/results/prior_utility_replication_raw/`.
