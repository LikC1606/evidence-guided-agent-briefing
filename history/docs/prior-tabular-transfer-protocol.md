# Source experience under equal target-validation budgets

2026-10-06. Freeze dataset identities, repository commit, whole-feature-group
splits and candidate registry before source or target fitting. Freeze source
materials and episode messages before model requests. This is a new bounded
component study, not an official PMLB benchmark or autonomous EGAB evaluation.

## Question and evidence needed

Does retaining only the winning source method discard comparative information
that changes target model search, and do either source reports outperform a
no-report agent and simple target-validation rule under equal budgets?
Measure final error after exactly two candidate-validation opportunities;
record initial method selection, validation-responsive changes and delivery.
Literature already covers memory transfer and domain mismatch. The candidate
contribution is a controlled test of experience selection under target feedback,
not a novelty claim for memory, uncertainty fields or workflow abstraction.

## Fixed data and population boundary

PMLB commit: `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68`.
All files come from its `datasets/<name>/<name>.tsv.gz`; save byte hashes.
Resolve Git LFS pointers through the corresponding media URL and require exact
object size and SHA-256 agreement; preserve pointer bytes as provenance.
Official README and dataset metadata establish the corpus/data format. Numeric
encodings, including categorical/ordinal columns, are used as distributed.
This is not categorical-aware preprocessing or a leaderboard evaluation.

Sources, chosen before any new score: `230_machine_cpu`, `522_pm10`,
`1027_ESL`, `529_pollen`. Targets: `1030_ERA`, `547_no2`, `560_bodyfat`,
`auto_insurance_price`, `auto_insurance_losses`, `solar_flare`,
`690_visualizing_galaxy`, `712_chscase_geyser1`, `695_chatfield_4`,
`666_rmftsa_ladata`, `nikuradse_1`, `first_principles_supernovae_zg`.
No winner, agent failure or target effect is used for selection. These are a
deliberate, limited corpus of small regression datasets. Education/air-pollution
sources and targets can be related; the insurance pair is related and must not
be counted as separate independent domains. Exact unseen identifiers do not
establish absence of overlap with all historical data or training corpora.

Seeds 611055/611056 generate target splits; sources use 611055 only.
Hash rows by their full numeric feature vector and allocate all identical
feature rows together using a seeded permutation of group hashes. First 60%
of groups train, next 20% validation, remainder final (row counts can differ).
Splits are frozen before fitting and use no target values for grouping. Assert
nonempty splits, no within-split group reuse, numeric features without infinity,
finite targets (feature NaNs use the shared train-only imputer),
and nonzero training-target standard deviation. Abort malformed datasets
without substituting another. Temporal datasets use this explicit random-group
regression task, not a future-forecasting claim; there is no temporal leakage
claim or official source-task fidelity. Retain exact-feature duplicate groups.

## Registry and fitting

Five fixed candidates, all using train-only median imputation:

1. ridge: standard-scaled features, standardized training targets, Ridge alpha 1.
2. svr: same scaling/targets, RBF SVR C 10, epsilon .1, gamma scale.
3. forest: RF100, max_features .8, min_samples_leaf 2, random_state 42, one CPU.
4. extra: ExtraTrees100 with the same feature/leaf/seed/thread settings.
5. hist: HistGradientBoosting max_iter 100, learning_rate .1,
   max_leaf_nodes 15, l2_regularization 1, random_state 42, one CPU.

Four source splits x five and 24 target splits x five = 140 fixed fits.
All candidate predictions and fit parameters are saved before model requests;
only validation scores are computed/exposed before the decisions. New final
metrics are calculated after every episode is recorded. No refits, tuning,
program changes, score-dependent retries or task replacement.
Normalized MAE is MAE divided by training-target standard deviation. Scaling
is shared between choices within a task; this is the task objective, not
official PMLB scoring. Record raw MAE as well when final scoring is permitted.

## Arms and agent budget

N has no source material. W supplies each source's winner and its validation
normalized MAE, chosen by the minimum among the fixed registry. F supplies the
complete source comparison table; the W records are exact subsets of F.
Each includes source training/validation sizes, feature count, registry/metric
conditions and a transfer caveat. Neither report recommends a target winner.
F contains additional comparative information and text; it is not a pure
format/length intervention. All arms see identical target training metadata,
candidate definitions, baseline ridge validation score and legal actions.

Two models (glm-flash/deepseek-flash), 12 targets, two splits, three arms,
two unseeded draws = 288 episodes. Each has two candidate proposals excluding
already evaluated methods, with a saved current-validation response after
each, then a final choice among successfully evaluated methods: 864 planned
service calls. Every arm has one baseline plus two evaluation opportunities.
Invalid proposals consume their opportunity and get the same schema-error
response; no repair/retry. Final delivery has the planned episode denominator.
The harness fixes implementations; the agent selects/searches, not writes code.

Use http://47.114.62.223/v1, temperature .6, 8192 tokens, the prior three
disabled-thinking flags, JSON-object replies, 240-second timeout, one attempt,
two request workers and shuffle seed 611057. Return only `{"candidate":"name"}`.
If both initial episodes for a model fail all three requests at service level,
stop its remaining episodes and retain unrun cells. Preserve started/result
logs; unresolved starts must not be replayed. No additional candidate budget
after failures and no exposure of source/target final labels or metrics.

## Comparators and reporting

Report per dataset before combining split/draw sensitivity. Report W-N, F-N,
and F-W in normalized MAE, delivery, selected methods, and target validations.
Use dataset-level mean contrasts; repeated service draws/splits are not
independent datasets. Related insurance tasks are also one family-level
sensitivity group. Keep all invalid/unrun episodes in delivery accounting;
report delivered-only quality with its denominators, not imputed scores.

Simple comparators: ridge baseline; a fixed no-report search of forest then
svr; a source-winner-vote search of the two most frequent source winners;
a source-full-table search of the two smallest mean source normalized MAEs.
Ties use registry order. Each comparator uses the same two candidate checks
plus baseline, then picks minimum target-validation MAE. A full five-candidate
validation minimum has a larger search budget and remains a separate oracle
diagnostic, as does the final minimum. Do not claim LLM value just by matching
these rules. All feedback minima are chosen without final labels.

A simple equal-budget selected-validator rule and the final oracle define
regret diagnostics. Counterfactual selection differences can be evaluated
because all candidate predictions are fixed, but are not causal explanations
of generation internals. Confidence estimates, if later added, must cluster
related tasks and cannot convert this deliberate corpus into population sampling.

This design tests supplied source evidence, not literature retrieval quality.
It also does not test unrestricted programming, actual sequential compute
cost, dataset-independent memory induction, or an EGAB-system benefit.

Pre-freeze data-contract correction: native insurance features contain NaNs.
Before any fit or score, align admission with the already declared imputer:
allow feature NaNs, retain infinity/target-finiteness checks and record counts.
No dataset is substituted; these are development preparation findings.

Runner: `paper/analysis/run_prior_tabular_transfer.py`.
Artifacts: `paper/analysis/results/prior_tabular_transfer_raw/`.
