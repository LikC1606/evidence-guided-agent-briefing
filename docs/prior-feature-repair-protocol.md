# Repairing observed scientific feature programs

2026-10-06, v0.1. Freeze all revision payloads before any model request.

## Question

Do supported API facts and feature-check instructions add value beyond public
diagnostics and conceptual advice when revising an observed scientific feature
program? Test both an observed silent-fallback state and an already functioning
domain representation. This is a targeted development follow-up, selected after
earlier observations; it does not estimate natural error prevalence or general
agent/EGAB effectiveness. Preserve the preceding stopped cohort unchanged.

## Seeds and task

Reuse the composition-disjoint 1,500/256/512 split and the fixed RF200 harness
from `prior_feature_realization_raw`. Reuse the original DeepSeek-generated
`revision_B_1.py` and `revision_M_1.py` from `prior_real_science_deepseek_raw`.
Mechanically extract each training feature pipeline into `featurize(structures)`:
remove the query duplicate and regression stage, rename training variables,
retain feature constructors, helpers and fallback logic, and return its feature
matrix. No defect is inserted or fixed in the seeds. Save original/adapted hashes
and the transformation source. Run both seeds locally for public feedback,
binding raw feature matrices, error traces and predictors. Final seed scores
are not provided to the model or used for selection.

The task, CPU affinity, enforced featurizer jobs, feature tracing, limits,
training-only imputation and complete RF parameters are unchanged from that
harness. The current seeds may be revised freely within the feature-only task;
do not impose a feature-width requirement or tune the regressor. Query labels
are absent from runtime input. Compare final prediction quality, delivery and
actual Matminer errors separately. Checks are text instructions; the common
instrumented harness applies to every arm and its public feedback already
provides feature-error evidence.

## Material and replication

Reuse exactly the five material texts from the preceding frozen feature cohort:
N (none), C (conceptual SAB background/descriptor advice), A (C plus supported
API examples), V (C plus feature checks), AV (both). These texts were selected
using previous failures; supported API snippets were locally validated before
the preceding stopped cohort. No new material is chosen by final scores.

For each of two states, make two unseeded service draws per arm: 20 requests.
Within a state, every arm receives exactly the same task, adapted code, public
validation metrics and feature diagnostics. Only optional material differs.
Freeze all 20 payloads together before requests, including a declared delivery
screen consisting of all five arms for the silent-fallback state, draw 0.
Shuffle those five cells and the remaining 15 with a fixed ordering seed.
If none of the first five cells yields valid predictions, stop without running
the remaining 15. Otherwise run every remaining cell, with no outcome-based
selection or replacement. The gate changes availability, not primary scoring.

Primary contrasts are C-N, A-C, AV-V, V-C and AV-A, within state and draw.
Numerical deltas require both actual final revisions to deliver predictions;
missing quality is not assigned an error value. Report each cell, paired
delivery differences, preserved/fixed feature-call errors and before/after
seed quality as separate descriptions. Repeated draws are not new tasks.
API and check additions are not length matched, API facts also recommend
representations, and free feature revisions can change many descriptors.
No significance tests, causal mediation or additive mechanism inference.

## Model and stopping

Use `http://47.114.62.223/v1`, `glm-flash`, temperature 0.6, max_tokens 8192,
`thinking: {"type": "disabled"}`, timeout 240 seconds, one attempt per cell,
two workers. This parameter is selected from the already saved arithmetic
response that delivered code with this flag. It is not a guaranteed non-thinking
mode: the earlier response reported 28 reasoning tokens. Retain all returned
reasoning/usage information; zero reasoning is not a gate. This is a new model
and mode cohort, not a retry or causal comparison with DeepSeek.

No canaries, parameter/model searches, retries, budget extensions or new initial
generation requests. Record starts before requests; never replay unresolved
starts after interruption. Use strict bare-code/single-fence extraction and
reject length-terminated output even if it contains a fragment.

Score final seed/revision predictions only after planned requests finish or the
delivery stop triggers. Bind protocol, runner, frozen worker, source programs,
data, material manifest and preflight hashes. Existing final test results have
already been inspected in earlier development studies, limiting confirmation.
All new claims remain local and exploratory even with positive results.

Artifacts: `paper/analysis/results/prior_feature_repair_raw/`.
Runner: `paper/analysis/run_prior_feature_repair.py`.
