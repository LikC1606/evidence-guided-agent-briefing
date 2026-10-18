# Prospective EEG measurement-condition transfer

2026-10-06. Written before acquiring Sub02/Sub04 EEG prefixes or examining
their outcomes. This is a numerical transfer test, not an LLM prior comparison.

## Fixed source and target boundary

Source evidence is the completed Sub01/Sub03 admission and repetition study.
Its centered-full ridge alpha 10000 improves on a template at 80 repeats and
worsens at four. Its two descriptive template crossings are 10.77 and 10.05.
Freeze the source rule at `ceil(max(source crossings)) = 11` repetitions:
use centered-full ridge alpha 10000 if source-query repetition count is at
least 11, otherwise use the target training template. This is an empirical
source-derived policy, not a universal EEG condition or an algorithm novelty.

Targets are the new subject pair Sub02/Sub04, in both directions. Train on
training-array row indices 0:384, validate on 384:512, and retain 512:640 as a
secondary low-repeat holdout. Primary query stimuli are **test-array indices
24:48**, disjoint from source-study test indices 0:24. Training/validation
stimulus identities recur across subject pairs; this is new-subject and new-query
transfer in one dataset, not independent datasets or wholly disjoint stimuli.

Download the first 32 MiB of each training member and first 64 MiB of each test
member, starting at the member's local ZIP header. Parse member offsets from
64-KiB archive tails. If either prefix lacks all 640 training or 48 test rows,
stop and retain the acquisition failure. Do not replace a subject or stimulus.
Only complete prefix rows are used; do not authenticate full archives by their
advertised hashes. Full SHA256/CRC verification remains unavailable.

## Predictors and policies

Use the admission study's fixed template, channel ridge, full ridge and
train-template-centered full ridge definitions. All scalar normalization and
intercepts derive from the 384 training means only. Ridge alphas are 1, 100,
10000. There are 18 fits, nine in each direction. No training-target permutations
or extra alpha search are required in this transfer study.

Four policies are frozen before query scores:

1. **Raw validation:** select the predictor/alpha minimizing four-repeat public
   validation MSE, including the input-independent template.
2. **Unconditional source method:** always use centered-full ridge alpha 10000.
3. **Source condition:** apply the source-only 11-repeat rule above.
4. **Variance-adjusted validation:** for a requested source averaging count r,
   select the candidate with minimal
   `validation_MSE + (1/r - 1/4) * mapped_source_single_trial_variance`.
   Compute the variance from the four source-validation repetitions, after
   applying the fitted affine predictor. The template variance is zero.
   Do not clip negative estimates; record them. Template wins exact ties,
   followed by channel/full/centered-full and ascending alpha.

The fourth policy is an analytic comparator using observable target validation
data, not source evidence alone. It extrapolates a trial-noise contribution
from four repeats; stationarity and mean-zero independent subject noise are
assumptions. A target-noise adjustment is common to every candidate and does
not change ranking. Report it separately. This is not a new risk-estimation
algorithm, an unbiased-risk claim without assumptions, or an agent gain.

All policies can access the same training and four-repeat validation arrays,
query-source repetitions, acquisition counts and complete method definitions.
Only the source policies require the frozen prior source evidence. No query
target signal, final score or fitted query-target statistic is available to any
decision. Budget comparisons concern the shared nine-fit registry; the source
rule can also be executed with one fit, so no efficiency advantage is claimed.

## Fixed endpoint and measurement regimes

Evaluate source query repetition counts r=4 and r=80. The target is fixed at
its observed 80-repeat average, and the same 24 stimuli occur in both regimes.
These are paired measurement regimes, not two new tasks. Freeze all policy
decisions, query prediction means and per-coordinate sample variances before
computing query-target scores.

Because the maps are affine, the exact expected squared error over a uniform
r-subset of the 80 observed source repetitions is
`MSE_r = MSE_80 + (1/r - 1/80) * mapped_single_trial_sample_variance`.
Primary endpoint is its square root divided by the target training standard
deviation. It is the root of expected MSE, not the expected subset RMSE or a
prediction of unseen trials. Keep all nine candidates and the template.

Also retain one fixed random four-repeat subset per stimulus (seed 611084),
ordinary 80-repeat predictions, residual/total correlations, per-stimulus MSE,
source repeat variance, validation scores and each policy's actual choice.
An input-permuted control for centered-full alpha 10000 uses seed 611085.
Compare source condition versus raw validation, unconditional source method
and variance-adjusted validation in each regime. Use paired 2000-resample
stimulus bootstrap intervals (seed 611086), interpreted conditionally on this
one subject pair and selected cohort. Both directions share subjects/stimuli.
Retain a source-rule crossing sensitivity at 8 and 16 without selecting a
new threshold by query outcomes; both prescribe the same actions at r=4/80.

## Provenance and acceptance boundary

Safely validate the complete NPY numeric preamble against the source study's
known native shapes `(16540,4,17,100)` and `(200,80,17,100)`; never unpickle.
Archive file IDs, advertised hashes, range offsets and actual prefix hashes
belong in the manifest. Author source code supports condition sorting but
uses training and test partitions together for upstream MVNN whitening.
This is analysis of distributed preprocessed data, not fully inductive raw EEG.

If the source rule fails on the fixed new pair, retain the failure and do not
construct an LLM experiment promising that condition's efficacy. If it succeeds,
first determine whether the variance comparator explains the same decision.
A positive transfer only supports designing a later prior intervention. It
does not establish a general threshold, EGAB utility, agent autonomy or
top-tier readiness. No new subjects or favorable tasks are added after scoring.
