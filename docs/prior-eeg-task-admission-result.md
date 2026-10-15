# EEG development result: a measurable applicability boundary

2026-10-06. Completed numerical development study; **zero LLM requests**.
This establishes a task/method diagnostic, not prior efficacy or an EGAB gain.

## Main result

A fixed linear EEG mapper can help or hurt on the same stimuli depending on
the number of source repetitions averaged. With the target fixed at 80 repeats,
train-template-centered full ridge beats an input-independent target template
at 80 source repeats, but is worse at four. Its descriptive crossing is about
10-11 repeats in both directions. This is a concrete applicability boundary,
not a transferred decision rule. The improvement is small: **2.12% and 2.21%
RMSE reductions**. Whether stating this condition improves an agent is untested.

## Data and fitting

Safely decoded the first 32 MiB of both training and test NPY members for Sub01
and Sub03. Verified native shapes `(16540,4,17,100)` and `(200,80,17,100)`, finite
float64 values and exact exported-array correspondence. No pickle was executed.
Full-archive SHA256 and member CRC remain unverified; each range has its own hash.

The first 640 training stimuli are fixed to 384 training, 128 validation and
128 exploratory holdout stimuli. The last split was examined before the protocol
and is explicitly exploratory. The first 24 high-repeat test stimuli were fixed
before downloading their prefixes. No replacement by performance. Fit/normalize
only on the 384 averaged training stimuli; choose alphas 1/100/10000 by four-repeat
validation. Freeze all query predictions before computing test scores.

## Complete high-repeat comparison

Lower normalized RMSE is better; scale is the target training scalar standard
deviation. These are two directions of one subject pair, not independent tasks.
Every mapper's alpha is selected within its family by validation.

| Predictor | Sub01 to Sub03 | Sub03 to Sub01 |
|---|---:|---:|
| Input-independent target training template | 0.263152 | 0.255548 |
| Scalar-normalized identity | 0.570363 | 0.570363 |
| Shared channel ridge | 0.375897 | 0.340460 |
| Full ridge | 0.266654 | 0.249765 |
| Train-template-centered full ridge | 0.257567 | 0.249902 |
| Validation-selected predictor across families | 0.263152 | 0.255548 |

Both across-family selectors choose the template on low-repeat validation.
The small high-repeat centered-map advantage is **not achieved by the tested
deployable selector**. Full ridge changes sign across directions.

Centered-map minus template normalized-RMSE differences are -0.005585/-0.005646,
with conditional 24-stimulus bootstrap intervals [-0.007462,-0.003796] and
[-0.007603,-0.003640]. These are development intervals, not independent-dataset
inference or corrections for all explored models.

## Common waveforms versus stimulus information

The template ignores inputs yet has total Pearson correlations 0.908534/0.893259.
Centered full ridge has 0.912842/0.898189; its training-template-centered residual
correlations are only 0.213520/0.218621. Total Spearman likewise changes little:
template/centered-map values are 0.844118/0.845743 and 0.869533/0.872235.

A centered map fitted with shuffled training-target rows still yields total
correlations 0.907182/0.892678, with residual correlations 0.012234/0.039622.
Its RMSEs 0.264575/0.256350 are worse than the aligned map and template.
Shuffling query inputs gives RMSEs 0.268182/0.261366. There is one fixed
permutation per control; this is not an exhaustive permutation test.

High-repeat split-half residual reliability is 0.394622/0.433073; low-repeat
exploratory reliability is 0.036746/0.042713. A small genuine mapping advantage
coexists with an endpoint dominated by the common evoked template. High total
correlation alone does not certify stimulus-dependent transfer.

## Source precision counterfactual

This post-hoc diagnostic fixes fitted coefficients, stimuli and the 80-repeat
target; only the uniformly sampled source-repetition subset changes. Linearity
gives exact expected MSE under sampling without replacement:
`MSE_r = MSE_80 + (1/r - 1/80) * mean(sample variance of mapped repetitions)`.
The square root of expected MSE is not expected per-subset RMSE.

| Direction | Template | Centered Map, r=4 | Centered Map, r=80 | Descriptive Crossing |
|---|---:|---:|---:|---:|
| Sub01 to Sub03 | 0.263152 | 0.273749 | 0.257567 | 10.77 repeats |
| Sub03 to Sub01 | 0.255548 | 0.265029 | 0.249902 | 10.05 repeats |

The template is better at r=4 and the mapper at r=80 on this identical cohort.
All six map/direction curves are retained. Direct single-repetition checks match
the formula; 2000 random subsets each at r=4/r=16 agree with exact expected MSE,
with maximum discrepancy 1.34 Monte Carlo standard errors.

![Fixed-model source-repetition boundary](../paper/analysis/results/prior_eeg_admission_raw/source_repetition_boundary.png)

This isolates an input-precision effect within this cohort. It does not prove
that it alone explains the original validation/test reversal, where stimuli
and target precision also differ.

## Provenance and limits

The directly read author code sorts image-condition IDs, assigns training rows
by `img_cond == i+1`, and shuffles repetitions rather than conditions. It supports
row-index pairing; source images and complete archive history are not authenticated.
Its MVNN covariance uses **both training and test** partitions before whitening.
Our mapper's train-only normalization does not undo that upstream processing.
This is distributed preprocessed data, not a fully inductive raw-data experiment.
The older EEG2EEG notebook's target-test-based epoch selection is not used.

Read sources: [preprocessing utilities](https://files.osf.io/v1/resources/65h4p/providers/github/02_eeg_preprocessing/preprocessing_utils.py),
[entry point](https://files.osf.io/v1/resources/65h4p/providers/github/02_eeg_preprocessing/preprocessing.py),
and [resource README](https://files.osf.io/v1/resources/65h4p/providers/github/README.md).
The README identifies Gifford et al., *NeuroImage* 264:119754 (2022),
doi:10.1016/j.neuroimage.2022.119754. Snapshot copies and hashes are saved locally.

One subject pair, 24 test stimuli, purposive archive-prefix sampling, upstream
cross-partition whitening and post-hoc diagnostics prevent broad transfer or
top-tier-readiness claims. No causal prior comparison was executed.

## Next falsifiable prior hypothesis

Test **measurement-matched applicability evidence**: source material should
specify observable acquisition/validation conditions under which a method helps,
with a check for those conditions. Repetition counts, shapes, objective and input
permissions must remain common task metadata; do not hide them to create a deficit.

Validate the condition on a new subject pair before LLM calls. Compare a method
recommendation with the same source evidence retaining its measurement condition,
no material, and a deterministic same-information rule. Use actual numerical
endpoints, equal feedback budgets and no favorable task selection. The crossing
numbers here are target-derived diagnostics, not source-only recommendations.

## Reproduction

Artifacts: `paper/analysis/results/prior_eeg_admission_raw/`. This includes frozen
manifest/selections, extracted arrays, 72 prediction arrays, all scores, 36
contrast intervals, six noise curves, source snapshots and `endpoint_audit.json`.
Primary analysis uses 18 alpha fits and six shuffled-training controls; follow-up
reproduces six selected aligned fits. No LLM requests.

`python paper/analysis/audit_prior_eeg_admission.py` passes without fitting or API
calls: four prefix arrays, 72 endpoints, 18 validation records, 36 intervals,
six curve identities, selectors and query permutations. It does not independently
validate every fit or verify full archives. Export the figure with
`../.venvs/arm-cpu/bin/python paper/analysis/plot_prior_eeg_admission.py`.
