# Feature realization and scientific representation utility

2026-10-06. This round contains a stopped four-request agent cohort and a
separate zero-model-call descriptor ablation. The ablation adds three forest
fits and reuses two saved reference predictors. Old cohorts remain unchanged.

## Result

On a composition-disjoint crystal bulk-modulus task, **implemented composition
and physical-density descriptors both contribute prediction information**.
With the same 135-column matrix layout, fixed regressor and seed, final MAE
is 0.088290 for the full representation, 0.127978 after zeroing composition
descriptors, and 0.104192 after zeroing the density block. The full predictor
reduces MAE by 31.01% relative to the first masked variant and 15.26% relative
to the second.

These are representation interventions in handwritten pipelines. They do
**not** measure the benefit of giving this information to an agent. The new
agent cohort yields no valid predictor, so none of its material contrasts
can be estimated. This separates a task's demonstrated method headroom from
the still-unmeasured transfer of that method through text.

## Task and execution controls

The source is the same verified Matbench log bulk-modulus archive used in
the preceding development screen: 10,987 sanitized structures and 9,723 exact
reduced-composition groups. Unlike that earlier index split, the new split
assigns entire composition groups using label-independent SHA256 ranking.
It selects 1,500 training, 256 public-validation and 512 final-test structures.
Their actual composition-group counts are 1,353/230/440; all three pairwise
overlaps are zero. Selected source indices are unique. Boundary-group
overflow is discarded, not reassigned to another subset.

Exact composition separation permits new formulas within the same source.
It does not establish unseen prototypes, chemical families, or domains.
Several test records share a composition; the 512 records are not independent
agent tasks. The split is not an official Matbench evaluation.

The agent task returns `featurize(structures)`; a shared harness controls
learning. It calls the function once on training and query structures without
query labels. Unsupervised combined-input preprocessing is permitted; this
is not a strictly inductive feature-preprocessing claim. It uses training-only
median imputation and RandomForestRegressor with 200 trees,
max_features=0.5, min_samples_leaf=2, random_state=42 and n_jobs=1; other
parameters use installed defaults. The worker is pinned to one CPU and forces
Matminer featurizers to one job, correcting the earlier compliance uncertainty.
Raw feature matrices and aggregate API-error traces are saved.

## Agent cohort: stopped, no material-effect result

The frozen design requests four natural no-material initial programs, then
five shared-state continuations per program: N (none), C (conceptual scientific
advice), A (C plus supported API examples), V (C plus feature checks), and AV
(both additions). Its purpose is to separate API and checking additions while
holding the learned regressor fixed. Content and length remain confounded.

All four initial `deepseek-flash` requests terminate at 8192 completion tokens
without complete code. Three responses contain no content; one contains only
33 characters. The server reports 32,758 reasoning tokens across the four
responses, without returning reasoning text. The registered stop leaves
**all 20 continuations unrun**. No revision manifest is created, and there are
no retries, calibration calls, model searches or larger budgets.

The four responses report the same alias, not an immutable backend version.
Observed totals are 1,492 prompt and 32,768 completion tokens; summed request
duration is 141.878 seconds, not parallel wall time. This is a delivery outcome,
not evidence against scientific feature knowledge or API/check briefs.

The initial payloads were frozen before starts, and start/result hashes match.
The local reference pipelines both execute with one-CPU affinity; their public
MAEs are 0.122393 for geometry and 0.088677 for domain descriptors. Their
difference is a pipeline comparison, not an agent prior effect.

## Frozen zero-call representation ablation

After the service stop, a separate protocol freezes five pipelines before
additional fits or final scoring. It reuses the two reference predictions and
fits only three block-masked variants. All masked variants retain 135 columns,
the same training rows and labels, imputation, full regressor parameters and
seed. Their sole representation change is setting designated columns to zero.
Final predictions and hashes are saved before scoring.

The domain representation consists of 132 Magpie elemental-property summary
columns followed by DensityFeatures' `density`, `vpa` and `packing fraction`.
The latter block includes composition-dependent physical quantities; block
names do not imply independent sources of information. Geometry has 10 columns:
density, volume per atom, site count, lattice lengths/angles and element count.

| Pipeline | Public MAE | Final MAE | Final RMSE |
|---|---:|---:|---:|
| Geometry reference, 10 columns | 0.122393 | 0.145758 | 0.218510 |
| Full domain, 135 columns | 0.088677 | **0.088290** | **0.153629** |
| Zero composition, retain density block | 0.122731 | 0.127978 | 0.188627 |
| Zero density, retain composition block | 0.101496 | 0.104192 | 0.174389 |
| Zero both blocks | 0.270588 | 0.295289 | 0.378206 |

Errors use `log10(K_VRH/GPa)`. Relative to the full domain predictor, removing
composition raises MAE by 0.039688 and removing density raises it by 0.015902.
The full predictor has lower absolute error on 357/512 records than the
zero-composition variant and on 315/512 than zero-density. It improves over
geometry by 39.43% in final MAE, but that comparison changes matrix width and
representation jointly. Zeroing both blocks yields an input-independent
forest predictor; it is a signal-removal control, not a reasonable agent baseline.

Zero masks retain feature count but change the available split candidates.
The differences therefore measure total consequences of these block
interventions in this forest, not additive information quantities or a
particular elemental property's effect. One seed, one development split,
previously known public scores and correlated records limit generalization.

## Implication for selecting prior material

This task passes a useful quality screen: a supported scientific representation
has measurable headroom, and removing either declared descriptor block
deteriorates held-out prediction. Both blocks also show zero feature-call
errors in the full reference pipeline. Thus an agent study can target concrete
implementation content whose value is independently measurable.

The remaining question is whether text causes an agent to realize that
representation reliably and improve over its own no-material solution. The
earlier study already showed native Magpie use and silent feature failures;
the current stopped cohort cannot establish that API examples or checks cure
those failures. It cannot upgrade the preceding single-state 13.46% agent
comparison into a replicated effect. A representation's utility and successful
agent knowledge transfer require separate evidence.

## Artifacts

- Agent protocol and runner: `docs/prior-feature-realization-protocol.md` and
  `paper/analysis/run_prior_feature_realization.py`.
- Agent records: `paper/analysis/results/prior_feature_realization_raw/`,
  including `initial_manifest.json`, `runs.jsonl`, `started.jsonl`,
  `screen_stop.json`, `completion_audit.json` and `contract_audit.json`.
- Ablation protocol and runner: `docs/prior-representation-ablation-protocol.md`
  and `paper/analysis/run_prior_representation_ablation.py`.
- Ablation records: `paper/analysis/results/prior_representation_ablation_raw/`,
  including the frozen `manifest.json`, three `fits.jsonl` records,
  `predictions/`, `analysis.json` and `completion_audit.json`.

Audits confirm input composition separation, source/payload hashes, prediction
hashes, three matching fixed-regressor fits and one-core execution. No old
predictions, primary scores or failed delivery records were replaced.
