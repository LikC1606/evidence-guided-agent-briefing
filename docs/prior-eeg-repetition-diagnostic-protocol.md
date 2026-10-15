# Fixed-model source-repetition diagnostic

2026-10-06. This protocol is written after the 24-stimulus EEG admission
results. It is a post-hoc mechanism diagnostic, not an independent confirmation
or a new agent experiment. It cannot be used to choose a policy on those data.

The admission analysis selected train-template-centered full ridge alpha 10000
in both directions by validation within that family. Both improve high-repeat
RMSE over the training template by about 2%, whereas four-repeat validation
prefers the input-independent template. This diagnostic asks whether changing
query input measurement precision alone can reverse the preferred predictor.
It cannot establish that this is the sole cause of the validation/test reversal:
the stimuli, target repetition count and partition also differ there.

Use all three admission mapper families, in both directions, at their saved
validation-selected alphas. Fit exactly six aligned maps to the same 384
training stimuli. No new alpha search, data selection, model requests or
template estimation is allowed. Numerically reproduce each saved 80-repeat
test prediction before accepting its noise curve.

Hold the target fixed at its observed 80-repeat average. Apply each fixed
linear predictor to every source repetition for the same 24 test stimuli.
For a uniformly selected subset of r out of the R=80 source repetitions, the
exact finite-population expected mean squared prediction error is

`MSE_r = MSE_R + (1/r - 1/R) * mean_coordinate(sample_variance(predicted_repetitions))`.

This follows from linearity and the variance of sampling without replacement.
It requires neither independent repetitions nor a parametric noise model.
It describes randomized subsampling of these measured repetitions, not a
generalization claim to other sessions, subjects or acquired trials.

Report r in `1, 2, 4, 8, 16, 32, 40, 80`, every mapper, normalized MSE and the
square root of expected MSE. The latter is not the expectation of per-subset
RMSE. The template curve is constant because it ignores source inputs. An
analytic crossing repetition count is descriptive for this cohort, never a
source-derived prospective policy or a tuning rule.

Check the exact r=1 identity by directly averaging single-repetition MSE.
For r=4 and r=16, retain a 2000-subset Monte Carlo check (seed 611074) of expected
MSE; simulation error is reported rather than interpreted as model efficacy.
No outcomes from new stimuli are examined.

Original source preprocessing evidence was retrieved after the admission
manifest was frozen. The author code sorts by image condition and assigns
training rows by shared condition identifiers; it supports cross-subject
index alignment, without authenticating each partially downloaded archive.
Its MVNN routine averages covariance estimates across both training and test
partitions before whitening. Train-only normalization in our mapper does not
undo this upstream cross-partition preprocessing. This limitation applies to
all arms of the admission study and rules out a fully inductive raw-data claim.
