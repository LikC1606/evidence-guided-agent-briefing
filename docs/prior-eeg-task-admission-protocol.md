# EEG task admission: signal and endpoint checks

2026-10-06. This is a dataset/task development study with no LLM requests.
It follows the completed tabular studies and investigates a THINGS-EEG2-derived
task motivated by ScienceAgentBench task 71. It is not an official SAB run or
a new EEG modeling method.

## Questions and evidence boundary

1. Does a legitimate train-only linear mapper improve an EEG numerical endpoint
   over an input-independent target-subject training template?
2. Does the endpoint reward stimulus-dependent transfer, or largely a common
   evoked response? Compare training-pair and query-pair permutations and
   repeated-trial reliability. Total flattened correlation alone is insufficient.

The public EEG2EEG notebook at upstream commit
`715ffbc6d96225f87a54650ccc037613c9f5fe4e` standardizes with training scalars,
but evaluates target-test correlation every epoch and saves the best model by
that correlation. That selection procedure is unavailable to our predictor.
It is not imported as a legal reference workflow. The public current data has
100 time points, whereas its older extraction/model code expects 200.

The first 640 training stimuli of Sub01 and Sub03 have already been examined
with a contiguous 384/128/128 split and several linear formulations. These
results are exploratory, not preregistered confirmation. They show a strong
target-template correlation and weak repeat-residual reliability. The new
high-repeat check below is fixed before inspecting either test-member prefix.

## Fixed high-repeat continuation

Download exactly the first 32 MiB from the local ZIP header of each subject's
`preprocessed_eeg_test.npy` member. Select the first **24** common test stimuli,
regardless of performance, from the expected `(200,80,17,100)` float64 array.
If either prefix does not provide all 24 complete stimuli, stop and record the
acquisition failure; do not substitute stimuli. The sample is deliberately
small and archive-prefix selected; it is not representative of the full corpus.

Learn from the first 384 training stimuli. The next 128 training stimuli are
validation. The following 128 training stimuli remain an exploratory holdout
whose results have already been inspected. Average repetitions for fitting
and primary prediction, while preserving unaveraged repetitions for split-half
reliability checks. All repetitions of a stimulus stay together.

Map Sub01 to Sub03 and also Sub03 to Sub01. These two directions share subjects
and stimuli; they are paired diagnostics, not independent tasks.

Use subject-specific scalar mean/standard deviation from averaged training
signals only. All predictions are returned to the target's original units.
An ERP-centered endpoint subtracts the target's training mean at each
channel/time coordinate and measures correlation of residual predictions;
centering is never fitted on validation or query data.

Fixed baselines are the target train template (no query input), scalar-normalized
identity, a shared 17-by-17 channel ridge map, a 1700-by-1700 full ridge map,
and a train-template-centered full ridge map. Both linear maps use intercepts
fitted only on training data. Alphas are `1, 100, 10000`; choose by validation
RMSE with the ascending-alpha tie break. A template versus chosen-mapper
selector is also fixed by validation RMSE. Report every validation alpha; do not choose
a model using either holdout.

For each selected mapper, fit an additional version on one training-target
permutation using seed 611071 and the same alpha. Also evaluate the already
fitted aligned mapper after permuting query inputs using seed 611072. The
permuted-training control intentionally disrupts correspondence and must
never be presented as a deployable model. All query predictions and selected
alphas are frozen before computing query target scores.

Primary endpoint is target-training-scalar-normalized RMSE; retain original-unit
RMSE/MAE, total flattened Pearson and Spearman correlations, train-template-
centered correlations, and per-stimulus errors. Compare aligned and permuted
query inputs by per-stimulus paired error; use a fixed 2000-resample stimulus
bootstrap (seed 611073) for development uncertainty. These conditional
intervals do not repair the purposive sample or imply independent datasets.

Reliability compares the first and second half of each subject's repeated
trials, with train-only half-specific templates. Include an independently
permuted half to distinguish common templates from matched-stimulus signal.

## Provenance and alignment

The OSF parent is `3jk45` (*A large and rich EEG dataset for modeling human
visual object recognition*), with preprocessed-data node `anp5v`, CC-BY 4.0.
Training-member archive offsets are 208635096 (Sub01) and 69 (Sub03). Test-member
offsets are 69 (Sub01) and 862958730 (Sub03). The full archive lengths and OSF
advertised hashes are retained in the manifest. Only byte ranges are acquired:
full archive SHA256 and ZIP member CRC remain **unverified**.

Parse ZIP headers, raw DEFLATE prefixes, NPY headers and pickle opcodes as data.
Never call pickle.load or np.load with allow_pickle=True on upstream files.
Verify the exact numeric-array preamble and declared byte length, then read
only complete little-endian float64 rows. Prefix hashes and extracted-array
hashes bind the locally used bytes; they do not authenticate a complete archive.

Current cross-subject alignment assumes the distributed preprocessed arrays
share stimulus row indices. Common shapes and named members alone do not
prove this. Seek source preprocessing/sorting evidence; if unavailable, retain
this as an unresolved condition and do not assert stimulus transfer.

## Decision and limitations

If an aligned mapper does not improve over the target template, or its apparent
gain survives destroyed stimulus correspondence, this task cannot yet support
a claim that optional prior knowledge improves scientific transfer. Preserve
the negative admission result instead of adding LLM calls. A positive numerical
check only justifies designing a later prior experiment; it is not an agent
treatment effect, a validated selector, an EGAB result or top-tier readiness.

One subject pair, first-prefix stimuli, partial archive integrity, two related
directions, a small test cohort, exploratory training diagnostics and unresolved
semantic alignment all limit this development analysis. No prior arms are
constructed or tested in this round.
