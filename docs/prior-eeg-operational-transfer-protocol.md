# Operational source records: prospective EEG factorial

2026-10-06. Fixed before acquiring Sub07/Sub08 numerical arrays. The neutral
explicit-import check passes both aliases; its predetermined selection is
deepseek-flash. It establishes two numerical-conformance observations, not
scientific delivery reliability. Previous EEG outcomes motivate this development
experiment; they cannot select its subjects, stimulus blocks or favorable arms.

## Fixed task and legal inputs

Use distributed THINGS-EEG2 Sub07/Sub08, both directions. Training stimulus
indices 0:384 and four-repeat validation 384:512; labeled calibration uses
test stimuli 0:24 and final queries **72:96**, unused in the preceding studies.
The subject pair is new. Training images/calibration images recur across
subjects; this is not independent-dataset replication. Target query truth is
the observed 80-repeat mean. Source query regimes are 4,12,80, with nested
uniform subsets seed611100. Do not replace a subject or query block if results
are negative or acquisition fails.

Acquire archive tails, 32-MiB training member prefixes and 128-MiB test member
prefixes. Verify range sizes, numeric preambles and finite complete rows without
unpickling. Archive advertised SHA/CRC remains unverified. Upstream MVNN uses
both partitions. Train-only downstream fitting does not make this a fully
inductive raw-data evaluation.

Use the same seven-argument fit_predict signature and shapes as
docs/prior-eeg-agent-calibration-protocol.md. All arms have the same full task,
train/validation/calibration permissions, target endpoint and import whitelist.
Allow arbitrary learned affine predictors, template, and data-derived affine
selection/shrinkage; no candidate registry constrains the generated program.
Mapping coefficients must fit on training stimuli only; calibration can choose
predictors or blend weights. Query target labels are absent from worker inputs.
The runner sets thread limits, explicitly forbids os/environment changes, and
retains the static gate (not OS isolation). Execution limit: one thread, 8 GiB,
180 CPU seconds, 240 wall seconds for public/final calls across all regimes.

## Materials and factorial intervention

N: no optional material.
B: preceding source success/failure and empirical 11-repeat rule; same C text
as the closed Sub05/Sub06 campaign.
I: B plus a reconstruction-complete record: average train repetitions into
stimulus rows, train-derived source/target scalar SD, coordinate templates,
standardized centered ridge alpha10000 with summed squared loss, then invert
target units. This identifies the source estimator, not a required target method.
D: B plus source boundary drift and precision-matched calibration with the
standard clipped least-squares blend between template and predictor. It permits
estimating degree of use instead of only choosing an all-or-none threshold.
ID: B plus exactly I's and D's added text. B/I/D/ID form a 2x2 information
factorial, with N an additional baseline. Content and length vary; do not
attribute an effect exclusively to wording, length or internal reasoning.
No new-subject statistics or final labels enter any material.

Generate one no-material initial candidate per direction, evaluate public
calibration and freeze the shared candidate/feedback before branching to all
five arms. Freeze all ten revision payloads together. Include all actual final
revisions, including regressions; never select incumbents with final labels.
If neither initial program legally executes, stop at two scientific calls.
If one executes, retain both states, including the empty/failed state, and
separately state that distinction. Maximum12 scientific calls, one attempt
each, no retries, expansion or outcome-dependent additional draws.

deepseek-flash at http://47.114.62.223/v1; temperature .6, max_tokens32768,
normal mode, HTTP timeout480 seconds and two workers. Exact common import
contract is fixed after the separate neutral calibration, before this cohort.
No causal model/budget/prompt comparison with old studies.

## References, endpoints and inference

Before scientific calls, fit the nine established channel/full/centered-full
ridge maps (alphas1/100/10000) in each direction. Save train-template,
unconditional source map, 11-repeat source rule, raw-validation selection,
precision-matched calibration selection and precision-matched convex blending
of the source map. Select with legal public data only; freeze all predictions
and scores used for decisions before LLM calls. Reference final endpoints stay
unscored until all planned generation stages terminate.

Primary endpoint: arithmetic mean of normalized RMSE at r=4/12/80; normalize
by target training-stimulus-mean scalar SD. Retain each regime, raw error,
residual/total correlation, per-stimulus MSE, usage, execution and missingness.
Primary delivered contrasts are ID-N, I-B and D-B; also retain ID-I/ID-D and
the factorial interaction ID-I-D+B. Report only complete numerical contrasts
and their exact denominators; no failure-to-error-score imputation. Distinguish
delivery effects from numerical quality and from estimator fidelity. A current
program can already use calibration without material; retain that null.

Optional stimulus bootstrap (seed611101,2000 resamples) is conditional on these
models/calibration and is not independent-agent or independent-task inference.
Two directions share subjects/stimuli and have one unseeded draw each. The
study tests a bounded development hypothesis, not general prior efficacy,
algorithm novelty, official benchmark performance, autonomous EGAB benefit or
top-tier readiness. Do not add favorable queries, subjects or models after scores.

Artifacts: paper/analysis/results/prior_eeg_operational_transfer_raw/.
Runner: paper/analysis/run_prior_eeg_operational_transfer.py.
