# Representation ablation after the feature-delivery stop

2026-10-06, v0.1. Freeze before additional forest fits and final-test scoring.

The feature-realization cohort stopped after four length-terminated initial
requests. Its 20 continuations remain unrun. This separate zero-model-call
analysis asks which declared scientific descriptor blocks carry prediction
information on the already prepared composition-disjoint development task.
Task and representation choices were informed by the previous study and the
new public preflight scores; this is not an independently held-out confirmation.

Reuse the exact saved geometry (10 columns) and domain (135 columns) matrices,
data split and fixed random forest from `prior_feature_realization_raw`.
The domain matrix concatenates 132 ElementProperty Magpie columns and three
DensityFeatures columns. Freeze five pipelines:

1. Geometry reference: reuse its saved predictions; do not refit.
2. Full domain reference: reuse its saved predictions; do not refit.
3. Zero composition: set the first 132 domain columns to zero.
4. Zero density: set the last three domain columns to zero.
5. Zero both blocks: set all 135 domain columns to zero.

Fit only the last three variants. Keep dimensions, row order, training labels,
imputation, forest hyperparameters and seed identical to the full domain
pipeline. Pin one CPU, use n_jobs=1, and save predictions and hashes before
scoring the 512 final records. Report all five public/final MAE and RMSE values,
and paired error deltas relative to the full domain predictor. Do not select
features, variants or seeds using final scores. No model requests, retries of
the failed agent cohort, significance tests or new dataset acquisition.

Zeroing is an intervention on this implemented representation, not on text
provided to an agent. It changes the availability of split candidates even
with a fixed matrix width; it does not identify one elemental property or an
independent additive mechanism. A benefit from a descriptor block establishes
local prediction utility, not successful knowledge transfer, novelty to a model,
or EGAB efficacy. Exact composition separation is not prototype separation.

Artifacts: `paper/analysis/results/prior_representation_ablation_raw/`.
Runner: `paper/analysis/run_prior_representation_ablation.py`.
