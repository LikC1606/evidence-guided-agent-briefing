# EEG source-condition transfer: benefit and calibration failure

2026-10-06. Completed numerical transfer study, **zero LLM requests**. Subjects,
query stimulus indices, predictors, policies and endpoints were fixed before
acquiring target data. Threshold sensitivity is explicitly post-hoc.

## What transferred

The Sub01/Sub03 source evidence recommends centered-full ridge alpha 10000
for sufficiently averaged source signals, and a target training template for
noisy source signals. The frozen source rule chooses the mapper at >=11 repeats.
It improves decisions at the prespecified four- and 80-repeat endpoints on
Sub02/Sub04, including 24 new query stimuli. At 80 repeats it lowers error
relative to raw validation by **1.81%/1.30%**. At four repeats it avoids the
**6.83%/3.89%** error increase from the unconditional source recommendation.

The precise source threshold does **not** transfer: target crossing estimates
are 16.53 and 14.11 repetitions. At 11 repeats, the source rule chooses a
mapper worse than the template in both directions. The supported relation is
that measurement precision changes method utility; a portable numerical
threshold and an effective agent prior are not established.

## Fixed design and denominator

Sources: previous Sub01/Sub03 task-admission and repetition diagnostics.
Targets: Sub02/Sub04, both directions, training rows 0:384, public validation
384:512, secondary low-repeat holdout 512:640. Query rows are **test indices
24:48**, disjoint from the source study's test indices 0:24. Subject identities
and query stimuli are new, while training/validation images recur across subjects.
There is one dataset and one new subject pair, not four independent tasks.

The target training arrays have four repeats per stimulus; query arrays have
80. Target query signals are fixed to their 80-repeat mean. Source measurement
regimes r=4/r=80 occur on the same 24 stimuli. For every affine mapper, exact
finite-population expected MSE for random r-subsets is reconstructed from
its 80-repeat mean and within-stimulus mapped-trial sample variance.
Primary reporting uses its square root normalized by target training scalar SD.
This is root expected MSE, not expected RMSE over subsets or unseen trials.

The registry contains a template plus channel/full/centered-full ridge at
alphas 1/100/10000: 18 mapper fits, all retained. Frozen choices and prediction
statistics precede query-target scoring. There are 104 saved prediction-statistic
arrays, 84 candidate endpoint records and 16 policy endpoint records.

## Primary policy results

Lower root expected normalized MSE is better. Each direction's two regimes
share the exact same final targets. The source policies use the source material;
every policy has the same legal target training/validation information.

| Direction | Source Repeats | Raw Validation | Unconditional Source Method | Source Condition | Variance-Adjusted Validation |
|---|---:|---:|---:|---:|---:|
| Sub02 to Sub04 | 4 | 0.241657 | 0.258168 | 0.241657 | 0.241657 |
| Sub02 to Sub04 | 80 | 0.241657 | 0.237294 | 0.237294 | 0.241657 |
| Sub04 to Sub02 | 4 | 0.271862 | 0.282435 | 0.271862 | 0.271862 |
| Sub04 to Sub02 | 80 | 0.271862 | 0.268329 | 0.268329 | 0.271384 |

Raw validation chooses the template in both directions. Unconditional source
method always uses centered-full alpha 10000. The source condition keeps the
template at r=4 and uses that mapper at r=80. The variance adjustment subtracts
the fitted map's expected source-noise contribution using source-validation
repeat variance; at r=80 it selects a template and full ridge alpha 10000,
respectively. It assumes trial-noise stationarity and does not dominate the
source rule here. Model selection among noisy validation scores and changes
in stimulus distribution remain alternative explanations; this comparison
does not identify the cause of the adjustment's remaining errors.

Source condition minus raw validation at r=80 is -0.004363/-0.003534, with
conditional 24-stimulus bootstrap intervals [-0.006246,-0.002461] and
[-0.005628,-0.001430]. At r=4, source condition minus unconditional method is
-0.016511/-0.010573, with intervals [-0.018871,-0.014397] and
[-0.014261,-0.007545]. Equal choices produce exact zero contrasts and are retained.
These are not independent-task confidence intervals or correction for every
candidate comparison. No inference-cost superiority is claimed.

Shuffling query-source stimulus correspondence worsens centered-map r=80
error from 0.237294/0.268329 to 0.244993/0.274505, above the template in both
directions. One fixed permutation is diagnostic, not a full permutation test.
All candidate scores, fixed four-repeat-subset metrics, low-repeat holdouts,
ordinary/residual correlations and choices remain in `analysis.json`.

## Threshold transfer failure

The post-hoc dense sensitivity uses saved prediction means/variances only,
without new fits, queries or tuning. It reveals failures omitted by examining
only widely separated measurement regimes:

| Direction | Source Threshold | Retrospective Target Crossing | Counts Where Source Rule Is Worse Than Template | Relative Harm at r=11 |
|---|---:|---:|---|---:|
| Sub02 to Sub04 | 11 | 16.53 | 11 through 16 | +1.13% |
| Sub04 to Sub02 | 11 | 14.11 | 11 through 14 | +0.44% |

Conditional crossing-bootstrap intervals are [12.23,24.75] and [9.05,27.12].
One of 2000 reverse-direction resamples has no beneficial crossing by r=80;
the interval conditions on having a crossing. The counts and target crossings
are descriptive endpoint diagnostics. They are never used to change the frozen
11-repeat rule or choose an improved target policy. Fixed source sensitivities
8/16 agree at the primary r=4/r=80 endpoints and do not validate either threshold.

![Transferred relation and shifted boundary](../paper/analysis/results/prior_eeg_condition_transfer_raw/condition_transfer_boundary.png)

The apparent success at endpoint regimes therefore cannot justify the statement
that "11 repeats is sufficient" on unseen subjects. A mechanistic condition,
source-specific effect magnitude and locally checked calibration are different
pieces of evidence. Naming the condition alone need not make a prior reliable.

## What this means for prior research

This is evidence for a new **testable hypothesis**, not a general recommendation:
useful scientific priors may need both the condition under which a method helps
and evidence for how that condition was calibrated. A source success statement
can be true while its practical boundary is wrong on the target.

For a subsequent agent study, give all arms complete shapes, repeat counts,
objectives, legal inputs and budgets. Compare no optional material, a truthful
source method-success record, the same record retaining its measurement condition,
and an uncertainty/calibration-aware version. Use another frozen subject/query
cohort, include cases near the source boundary, and retain a deterministic
same-information rule. Avoid supplying new target-derived crossing numbers.
Measure final scientific error, delivered code and actual decisions separately.

The current two-regime policy advantage is insufficient to establish that an
LLM can use such evidence, that calibration-aware material improves a predictor,
or that EGAB benefits. An agent trial should not advertise a reliable threshold
based on this source rule. The calibration gap must remain a failure case.

## Acquisition, provenance and limits

Four exact member prefixes were acquired, with 32-MiB training and 64-MiB test
ranges. Sub02's stalled test transfer was cancelled, then its identical range
was acquired as two contiguous 32-MiB parts, checked against HTTP Content-Range,
and assembled. Incomplete attempts are not data. Safe numeric preambles match
the earlier study's NPY headers; no upstream pickle is executed. Range hashes,
ZIP-directory offsets, advertised archive hashes and extracted data are saved.
Full archive SHA256 and member CRC remain unverified.

Author code supports stimulus-condition sorting but MVNN preprocessing uses
both training and test partitions. Train-only mapper normalization does not
undo that operation. This is distributed preprocessed EEG, not raw-data inductive
generalization or official ScienceAgentBench performance. Prefix-selected
stimuli, one new pair, recurring training images, small effect sizes and a
post-hoc boundary analysis limit the claims.

## Verification and artifacts

`python paper/analysis/audit_prior_eeg_condition_transfer.py` passes without
refits or LLM calls: four prefix arrays, 104 prediction statistics, 84 candidate
and 16 policy endpoints, 20 validation records, frozen choices and 12 contrast
intervals. Saved mapped-trial variances are not independently refitted.

Raw results: `paper/analysis/results/prior_eeg_condition_transfer_raw/`.
Protocol: `docs/prior-eeg-condition-transfer-protocol.md`. Runner:
`paper/analysis/run_prior_eeg_condition_transfer.py`. Post-hoc sensitivity:
`paper/analysis/diagnose_prior_eeg_transfer_boundary.py`. Figure export:
`../.venvs/arm-cpu/bin/python paper/analysis/plot_prior_eeg_condition_transfer.py`.
