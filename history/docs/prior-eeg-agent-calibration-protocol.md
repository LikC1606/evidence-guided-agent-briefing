# Free-program EEG prior calibration study

2026-10-06. New development cohort, fixed before Sub05/Sub06 acquisition and
model requests. It tests actual generated predictors, not a candidate-choice menu.

## Task and cohort

Use THINGS-EEG2 Sub05/Sub06, both directions. Train on training indices 0:384;
public four-repeat validation is 384:512. Public high-repeat calibration is
test indices 0:24; hidden final queries are test indices **48:72**, not used
in either earlier numerical study. All arms know and can use the same train,
validation and labeled calibration arrays. Training images and calibration
images recur across subjects; this is subject transfer within one dataset.

Input shapes: train/validation `(n,4,17,100)`, calibration `(24,80,17,100)`,
query `(24,r,17,100)`, r in **4,12,80**. The query target is its observed
80-repeat average. For each r use a fixed uniform permutation of the 80 source
repetitions per stimulus (seed 611094) and take the first r, hence nested subsets.
The same program is independently invoked in each regime; no final-target labels
are included in a worker input. Output is finite `(24,17,100)` in target units.

Write `fit_predict(train_source, train_target, validation_source,
validation_target, calibration_source, calibration_target, query_source)`.
Use a learned affine linear EEG mapping, train template, or data-derived
selection/shrinkage between affine predictors. NumPy, SciPy, scikit-learn and
threadpoolctl are available. Source/target scalar statistics, if used, must
derive from the training partition. Model selection can use both labeled
public sets; refit on training only. Full task, schemas, target endpoint,
calibration permissions and all budgets are common context, not optional material.
No method registry or forced incorrect program is supplied to the LLM.

Acquire 32-MiB training and 96-MiB test prefixes per subject, with safe numeric
preamble matching and archive-tail offsets. If required complete rows are absent,
retain an acquisition failure and do not replace the pair. Full archive hashes
and ZIP CRC remain unverified. Upstream MVNN uses both partitions, so this
is distributed preprocessed data rather than an inductive raw-EEG claim.

## Frozen materials and shared-state intervention

N: no optional material.
S: source study's true centered-full ridge alpha10000 high-repeat success
record, including effect sizes, without prescribing a target rule.
C: S plus the source four-repeat failure, source crossings and resulting
11-repeat threshold. Clearly identify these as source observations.
K: C plus observed cross-subject threshold drift and a recommendation to
compare methods with labeled calibration at the current source repeat count.
No Sub05/Sub06 scores, query labels or target-derived crossings enter materials.
S/C/K have different content and lengths; this is not a pure formatting study.

Generate two unseeded no-material initial programs per direction (four calls).
For each natural initial state, provide its complete code and identical public
execution/calibration feedback to four revision branches N/S/C/K. Freeze all
16 revision payloads together before the first revision request. Score the
actual final revision, including regressions; never select an incumbent using
final labels. Initial candidates need not fail to enter the fixed revisions.

Use `deepseek-flash` at **http://47.114.62.223/v1**, temperature .6,
8192 completion tokens, 240-second timeout, one attempt, normal mode and two
workers. No retries, budget expansion, reasoning-token gate, repair of responses
or additional canaries. Save complete text, raw usage, response aliases, timing
and start/result ledger. Missing replies remain missing. If all four initial
requests fail at the service level, stop before revisions and retain the failure.
Maximum scientific calls: 20. No causal comparison with previous model campaigns.

Each program evaluation has one CPU thread, 8-GiB address-space limit,
180-second CPU limit and 240-second wall limit for all three regimes together.
Only pure numerical/library imports and data arguments are legal; no filesystem,
network, installation, subprocesses or external datasets. A static import/action
gate restricts obvious violations; it is not an OS security sandbox. Preserve
gate/execution failures separately from scientific endpoint quality.

## Feedback, references and endpoints

For initial/revision evaluation, first call the program on fixed r=4/12/80
subsets of the public source calibration signals, with target calibration
80-repeat means as truth. Public feedback reports per-regime normalized RMSE,
aggregate error, execution failures and legal-delivery status. The same candidate
sees the same public feedback in every branch. It may use all public target
arrays internally; this is a permitted calibration workflow, not hidden leakage.

Then invoke on final query source arrays and save predictions without scoring
their labels. Final endpoints are computed after all planned generation stages
are terminal. Primary aggregate is the arithmetic mean of regime normalized
RMSEs, with all regimes retained separately. Normalization uses target training
scalar SD. Also retain total/residual correlation, raw RMSE/MAE, per-stimulus
MSE, finite delivery, request tokens and execution time. Twelve-repeat results
must remain even if positive results occur only at 80 repeats.

Before LLM calls, run train-template, source unconditional centered ridge,
source 11-repeat rule, raw-validation nine-map selection, and matched-calibration
nine-map selection. These use the established channel/full/centered-full maps
at alphas 1/100/10000 with identical legal public inputs. Selection is by
per-regime public error, template first in ties. All references and final
predictions are retained regardless of performance; their outcomes do not gate
which tasks or material arms are run. References are not new modeling algorithms.

Primary contrasts K-N/K-C on matched delivered revisions; report S-N/C-N and
all missingness. Four shared initial states are repeated draws/directions of one
pair, not four independent datasets. Conditional stimulus bootstrap describes
within-cohort prediction differences only; no broad agent-efficacy significance
claim. Compare references to expose whether any apparent agent gain is a simple
selection rule already possible from shared data.

## Interpretation boundary

This can falsify that retaining applicability/calibration evidence helps a
small code-generation workflow. It cannot prove universal useful priors,
autonomous EGAB efficacy, a portable threshold, an optimizer novelty or
top-tier readiness. A null effect, a control already using calibration, bad
program delivery or a fixed-rule advantage are retained. No further subjects,
regimes or favorable draws are added after the outcomes are inspected.
