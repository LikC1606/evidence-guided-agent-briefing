# Conditional candidate coverage under a fixed search budget

2026-10-06. This is a new bounded continuation study. It tests whether
source-only evidence that specifies complementary candidate coverage is more
useful than a historical winner or a complete score table when an agent has
exactly two current validation opportunities.

## Hypothesis and boundary

The primary hypothesis is that a conditional portfolio prior, built only from
source validation scores and source metadata, reduces target search regret by
placing two complementary candidates in the agent's evaluated set, while all
arms retain the same legal action space. The
prior is useful only if it improves final target error against both no material
and a deterministic policy using the same two checks. A change in first action
or candidate concentration is not endpoint evidence.

This is a fixed-registry model-search study, not unrestricted programming,
retrieval, a new optimizer, an official PMLB benchmark, or a full EGAB-system
evaluation. Source and target identities are frozen before target fitting and
before any model request. Target final labels and final scores are absent from
all material and feedback.

Portfolio construction and metadata-based algorithm selection are established
methods, not our novelty claim. Auto-sklearn 2.0 (Feurer et al., 2022,
https://jmlr.org/papers/v23/21-0992.html; primary method body at
https://arxiv.org/html/2007.04074, Sections 3.1 and 4.1) constructs portfolios
from a source performance matrix and selects policies with dataset metadata.
Its exclusion of evaluation datasets from portfolio construction motivates our
source/target separation. Our test concerns the delivery of such evidence to
an LLM searcher and its incremental endpoint value under shared feedback.

## Data and splits

The PMLB commit is `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68`. Sources are
`1028_SWD`, `1029_LEV`, `197_cpu_act`, `225_puma8NH`, `294_satellite_image`,
`503_wind`, `505_tecator`, and `519_vinnie`. Targets are
`229_pwLinear`, `579_fri_c0_250_5`, `556_analcatdata_apnea2`,
`557_analcatdata_apnea1`, `4544_GeographicalOriginalofMusic`,
`665_sleuth_case2002`, `678_visualizing_environmental`, and
`581_fri_c3_500_25`.

The source set contains no target identifiers. The target set is deliberately
limited and includes related apnea tasks and two synthetic Friedman tasks; these
families receive sensitivity interpretation. Dataset identifiers do not establish independence from prior
projects or model pretraining. PMLB numeric encodings are used as distributed.

Sources use split seed 611061. Targets use 611061 and 611062. Exact identical
full-feature rows are kept in one group. A seeded permutation assigns 60%, 20%,
and 20% of groups to train, validation, and final. Feature NaNs are handled by
the declared train-only median imputer; infinite features and nonfinite targets
abort admission. Random-group regression on time-indexed data is not a
forecasting evaluation.

## Fixed candidates and endpoint

The registry is fixed before fitting: standardized ridge (alpha 1),
standardized RBF SVR (C 10, epsilon .1), random forest (100 trees,
max_features .8, min_samples_leaf 2, seed 42), ExtraTrees with the same tree
settings, and histogram gradient boosting (100 iterations, learning rate .1,
15 leaves, L2 1, seed 42). All use train-only median imputation and one CPU.
MAE divided by the training-target standard deviation is the primary endpoint;
raw MAE is retained. There are 120 fixed predictors, all saved before model
requests. Target final scores are calculated after choices.

## Source-only coverage prior

For each source, retain every registry validation score and source metadata
including row count and feature count. Partition sources into `compact` and
`wide` by the median source feature count. For each stratum, choose the ordered
pair of non-ridge candidates that minimizes the mean source validation error of
the best among ridge and the pair. Ties use registry order. If a stratum has fewer
than two sources, use the global pair. This is a deterministic source-only
portfolio rule, frozen before target outcomes.

The C material reports the two stratum rules, their source-only coverage
scores, the feature-count threshold, and a transfer caveat. It does not report
target validation or final scores. The deterministic C comparator applies the
same stratum rule, proposes the two candidates, and selects the lower current
validation score. The comparator is not tuned on target final labels.

## Arms and model budget

All arms share target metadata, the ridge baseline, registry definitions and
feedback format. N supplies no source material. W supplies each source's
validation winner and score. F supplies the complete source comparison table.
C supplies only the conditional candidate-coverage portfolio described above.
The arms differ in information content and length; C is not a pure formatting
intervention.

Two models (`glm-flash`, `deepseek-flash`), eight targets, two target splits,
four arms, and two unseeded draws give 256 episodes and 768 requests. Each
episode has one ridge baseline, exactly two new candidate proposals and one
final choice. Invalid proposals consume the opportunity. No retries,
response repair, extra checks or content-dependent task replacement are
allowed. Strict JSON is `{"candidate":"name"}`.
Use `http://47.114.62.223/v1`, temperature .6, 8192 completion tokens,
JSON-object replies, the same three disabled-thinking flags, 240-second
timeout, one attempt and two request workers. Shuffle episodes with seed
611063. If both first episodes for one model fail all requests at service
level, stop its remaining episodes and retain unrun cells. Unresolved request
starts must not be replayed.

## Comparators and analysis

The primary contrasts are C-N, C-W and C-F on dataset-equal final normalized
MAE, with complete split/draw coverage reported. Also report the deterministic
conditional portfolio rule under the same two checks, a fixed forest/SVR rule,
and the all-five larger-budget diagnostic. Report first proposals, candidate
sets, proposal validity, final delivery and validation-minimum agreement.

The post-hoc decomposition separates the gap caused by untested candidates
from the gap caused by choosing among tested candidates. Final-label minima are
diagnostic bounds only and cannot be used to select a policy. Draws and splits
are repetitions within targets, not independent tasks. Related apnea tasks are
collapsed as a family sensitivity analysis, as are the two Friedman tasks.
GLM missing outputs remain missing.

## Reproduction

Runner: `paper/analysis/run_prior_coverage_transfer.py`.
Independent audit: `paper/analysis/audit_prior_coverage_transfer.py`.
Artifacts: `paper/analysis/results/prior_coverage_transfer_raw/`.
The frozen manifest records dataset, source, fit, prediction, payload and
response hashes. Reconstruction never calls a model or fits a predictor.
