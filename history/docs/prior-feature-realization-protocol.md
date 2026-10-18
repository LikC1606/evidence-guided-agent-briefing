# Feature realization on composition-disjoint crystals

2026-10-06, v0.1. Freeze before any requests in this cohort.

## Question and scope

Does implementation-ready scientific material improve generated feature maps
over conceptual descriptor advice, and do explicit feature checks add value?
This follow-up is motivated by the previous saved API/fallback failures. It is
a development study on one property dataset, not a held-out task-family study,
official Matbench evaluation, or EGAB efficacy test. A null result is retained.

## Task and evaluation

Reuse the verified Matbench log bulk-modulus archive (10,987 records, SHA256
44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd).
Remove serialization and nonstructural site metadata; deduplicate exact sanitized
structures. Group by exact reduced elemental composition, computed with rational
occupancies. Rank groups by SHA256 of a fixed salt and composition, independently
of labels. Consume whole groups until each 1,500/256/512 subset is filled; retain
only the requested number of rows and discard overflow from its assigned group.
No composition group may occur in another subset. This tests unseen compositions
within the same source; it is not prototype-disjoint or out-of-domain evaluation.

Generate `featurize(structures)`, returning a numeric matrix with 1--512 columns.
The worker calls it once on training plus query structures, so all rows share
one feature map. Query structures are visible; query labels are not. Unsupervised
use of the combined structures is permitted, without claims of strictly inductive
feature preprocessing. The common harness replaces nonfinite values with NaN,
uses training-only median imputation with empty columns retained, and fits the
same RandomForestRegressor: 200 trees, max_features=0.5, min_samples_leaf=2,
random_state=42, n_jobs=1, remaining parameters at their installed defaults.
Candidates may not fit a regressor or access files/network. Scientific content
and feature-map design vary; learned-regressor settings do not.

The worker pins itself to one available CPU and forces BaseFeaturizer.n_jobs=1;
subprocesses inherit affinity. CPU/wall/memory limits are 180s/240s/8GiB.
Save raw feature matrices, their training zero/constant/nonfinite diagnostics,
and aggregate Matminer feature-call errors for every delivered matrix. These
common measurements do not provide treatment-specific runtime assistance.
Exact API snippets are locally checked before requests using the same harness.

Public MAE/RMSE and feature diagnostics, or the initial execution error, are
provided identically to all continuations of an initial state. Final MAE/RMSE
are computed only after all planned calls finish and predictions are saved.
Primary quality contrasts use actual final revisions; failures have no imputed
quality score. Delivery is reported separately, including transport failures.

## Arms and calls

Four independent unseeded initial N requests establish natural candidate states.
For each, freeze all five revisions together after common public feedback:

- N: no optional material.
- C: the previous SAB background and conceptual feature advice.
- A: C plus supported API examples and version-specific interface facts.
- V: C plus instructions to check intended descriptor blocks and inspect failures.
- AV: C plus both A's API block and V's check block.

All 20 revision payloads must be frozen before the first revision call. API and
check blocks are identical wherever included. Contrasts are C-N, A-C, AV-V,
V-C and AV-A. For a complete four-arm factorial state, report API and check
main contrasts and their difference-of-differences descriptively. No significance
test, mediation, internal-mechanism or population inference is planned. Report
every state and missingness; do not select states by initial correctness or score.

Material content, length and wording are not isolated. API snippets also select
particular representations, so their effect is not pure API-knowledge acquisition.
Checking instructions may overlap with visible feedback. Native use of the same
representation, and changing other feature choices, must qualify interpretation.

## Service and stopping rules

Use the existing http://47.114.62.223/v1 endpoint and deepseek-flash alias in
normal mode: temperature 0.6, max_tokens 8192, request timeout 240s, one attempt,
two workers. No calibration calls, retries, budget extensions or model searches.
The maximum is 24 scientific requests. If no initial program delivers a feature
matrix and valid predictions, stop after four requests and retain the reason.
Otherwise run every frozen revision, including those with initially unavailable
programs. Existing starts without results block resume rather than trigger repeats.

Bind source/data/protocol hashes, payload hashes, dependency versions and starts.
Keep old cohorts and their scores untouched. Artifacts:
`paper/analysis/results/prior_feature_realization_raw/`; runner:
`paper/analysis/run_prior_feature_realization.py`.
