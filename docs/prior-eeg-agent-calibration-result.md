# EEG agent calibration: delivery failure and estimator sensitivity

2026-10-06. All 20 frozen requests are terminal. Independent reconstruction
passes. The agent-quality effect is **unidentified**, because no material
contrast has two delivered programs. A separate eight-fit numerical diagnostic
finds that estimator conventions and continuous calibration change the usefulness
of the transferred rule; it is exploratory and makes no agent-efficacy claim.

## Agent experiment and complete accounting

Protocol: `docs/prior-eeg-agent-calibration-protocol.md`.
New Sub05/Sub06 subjects, training indices 0:384, validation 384:512,
labeled high-repeat calibration 0:24, final test stimuli 48:72. Final target is
the observed 80-repeat mean; source regimes are 4, 12 and 80 nested repetitions.
All arms receive the same data permissions, task specification and budgets.
Normalized RMSE divides by the target's training-stimulus-mean scalar SD;
aggregate is the arithmetic mean of the three regime errors, not pooled RMSE.

Four initial no-material generations precede four revision branches per state.
N has no source report; S retains high-repeat success; C adds failure conditions
and the source 11-repeat rule; K additionally reports boundary drift and
recommends matching public calibration to query precision. Materials differ
in both information and length. All 16 revision payloads were frozen together.

| Stage / material | Planned / terminal calls | Complete code | Valid execution |
| --- | ---: | ---: | ---: |
| Initial, no material | 4 / 4 | 0 | 0 |
| Revision N | 4 / 4 | 0 | 0 |
| Revision S | 4 / 4 | 1 | 0 |
| Revision C | 4 / 4 | 2 | 2 |
| Revision K | 4 / 4 | 0 | 0 |

Exactly 16 requests terminate at length, one is transport-unknown and three
return complete code. The S program imports `os` and fails the frozen import
gate. It is not repaired or scored as a primary delivered program. The two C
programs are both Sub06-to-Sub05 revisions. Each runs within the execution
budget (24.61 / 15.26 seconds) and produces essentially identical endpoints.

All four initial states lacked complete code. The intervention therefore
branches from empty delivery states, not scientific errors in initial programs.
K-N, K-C, S-N and C-N each have **0/4 complete numerical pairs**. The C delivery
count is 2/4 versus 0/4 elsewhere; these four states are two repeated draws per
direction of one subject pair, not independent scientific tasks. No numerical
effect of K, no zero-effect estimate, and no general delivery benefit follows.

Observed usage across the 19 responses with usage fields is 11,865 prompt tokens
and 145,796 completion tokens, of which 143,774 are reported reasoning tokens.
Every length response reports 8192 reasoning tokens and no complete code.
The transport-unknown call has no reported usage. This is a severe delivery
constraint at the requested 8192-token budget, not evidence that calibration
knowledge has no scientific value. No retries or additional generation calls
were made. Requests used `deepseek-flash` at `http://47.114.62.223/v1`.

## Final endpoints and same-information references

Reference predictions were frozen before the first generation request. Endpoint
scores were computed after all generation stages were terminal. Both raw
validation policies choose the train template in every regime. Both
matched-calibration policies choose template at four repetitions and
centered-full ridge alpha10000 at 12/80, exactly matching the source rule here.

| Direction | Predictor / policy | r=4 | r=12 | r=80 | Aggregate |
| --- | --- | ---: | ---: | ---: | ---: |
| 05 to 06 | Template / raw validation | .247040 | .247040 | .247040 | .247040 |
| 05 to 06 | Unconditional source map | .261287 | .248246 | .240581 | .250038 |
| 05 to 06 | Source rule / matched calibration | .247040 | .248246 | .240581 | .245289 |
| 06 to 05 | Template / raw validation | .255098 | .255098 | .255098 | .255098 |
| 06 to 05 | Unconditional source map | .261319 | .250826 | .246490 | .252878 |
| 06 to 05 | Source rule / matched calibration | .255098 | .250826 | .246490 | .250805 |
| 06 to 05 | Delivered C, draw 0 | .255098 | .252393 | .248550 | .252014 |
| 06 to 05 | Delivered C, draw 1 | .255098 | .252393 | .248550 | .252014 |

The reference map's 80-repeat improvement over template is 2.61% / 3.37%.
At 12 repeats it is worse than template in the first direction, despite winning
the public calibration comparison. Public condition matching is not sufficient
to eliminate finite-sample selection error.

Delivered C improves aggregate error over template by 1.21% on its one
delivered direction, but is 0.48% worse than the same-information source rule.
This is a comparison to a numerical reference, **not C-N agent benefit**.
Both C programs ignore the validation and calibration arrays. They flatten
four training repetitions into 1536 rows and use alpha10000 in native units.
The source reference instead fits 384 stimulus means after train-only scalar
standardization. Optional source material did not fully specify these conventions;
the generated implementations cannot be treated as exact source-method copies.

## Exploratory estimator and decision diagnostic

Script: `paper/analysis/diagnose_prior_eeg_implementation.py`.
Separate artifacts: `paper/analysis/results/prior_eeg_implementation_diagnostic_raw/`.
This cohort's outcomes were already observed before designing the diagnostic.
Its choices and predictions were frozen before its own final scoring, but
that timing does **not** make it a prospective confirmation study.

The 2x2 diagnostic changes training observation unit (stimulus average versus
individual repetitions) and scalar standardization (training-stimulus-mean SD
versus native units), retaining coordinate templates and alpha10000. Repetition
rows retain the generated code's pairing by repetition index across subjects;
no scientific claim about that pairing is established. All four variants are
retained in both directions. Averaged-standardized reconstructs the reference
predictions; trials-native reconstructs delivered C on its available direction.

For each estimator, compare four policies using the same legal inputs: the
source threshold, template-versus-map choice on raw validation, that choice on
source-precision-matched calibration, and calibration-fitted convex shrinkage.
With template t, map residual d = p-t and calibration target residual e = y-t,
the last policy estimates

```text
w = clip(sum(d * e) / sum(d * d), 0, 1)
prediction = t + w * (p-t)
```

Mapping coefficients remain fitted on training stimuli; only the blending weight
is fitted on public calibration, and final labels never enter either fit. This
is a standard one-parameter least-squares comparator, not a new learning algorithm.

| Direction | Estimator | Source rule | Raw validation | Matched hard choice | Matched shrinkage |
| --- | --- | ---: | ---: | ---: | ---: |
| 05 to 06 | Averaged, standardized | .245289 | .247040 | .245289 | .243889 |
| 05 to 06 | Averaged, native | .245481 | .247040 | .245481 | .245303 |
| 05 to 06 | Trials, standardized | .251791 | .247040 | .246308 | .244610 |
| 05 to 06 | Trials, native | .245096 | .247040 | .245207 | .243962 |
| 06 to 05 | Averaged, standardized | .250805 | .255098 | .250805 | .249911 |
| 06 to 05 | Averaged, native | .252958 | .255098 | .252685 | .252562 |
| 06 to 05 | Trials, standardized | .256651 | .255098 | .253593 | .251236 |
| 06 to 05 | Trials, native | .252014 | .255098 | .252014 | .251014 |

Three specific observations matter:

- Implementation effects interact. Trials-standardized plus the source rule
  harms r=12 by 6.66% / 3.60% relative to template. Trials-native is slightly
  better than averaged-standardized in aggregate on 05-to-06 and worse on
  06-to-05. There is no uniform fidelity penalty or isolated causal normalization
  explanation of the agent result.
- Identical alpha strings do not imply identical estimators. Standardized
  alpha10000 equals native alpha2373.38 / 2419.77 here; the identity is verified
  numerically. Flattening repeats also changes row count and loss scaling.
  Holding alpha10000 fixed across that change does not hold regularization per
  observation fixed. Noise covariance changes as well.
- A complete map can lose while part of its signal remains useful. With fixed
  prediction and target arrays, squared risk is R(w)=R(0)-2wB+w^2 A. A full map
  loses when A>2B, while a positive partial weight can help whenever B>0. Thus
  the source full-map crossing is not a boundary for all use of source signal.

For averaged-standardized, matched shrinkage estimates weights
(.0844, .5168, 1.0000) / (.4281, .7565, 1.0000) at r=4/12/80. Aggregate error
falls 0.57% / 0.36% relative to the hard source rule, or 1.28% / 2.03% relative
to template. All eight estimator/direction shrinkage aggregates improve on their
own source rule in this cohort. That descriptive consistency does not validate
a general benefit or independent-task significance.

Retained 2000-resample stimulus intervals show limited evidence precision.
For averaged-standardized shrinkage minus source rule, r=12 intervals are
[-.005707, -.001093] / [-.001623, .000555]; r=4 intervals are
[-.001386, -.000228] / [-.005405, .001225]. The second direction's intervals
cross zero. Resampling conditions on fitted models, public weights and this
cohort; it omits model/calibration/subject uncertainty. Other variants and
intervals remain in `analysis.json`, not selected out of the result.

## Verification, interpretation and next experiment

`audit_prior_eeg_agent_calibration.py` verifies all 20 payload/start/result
records, four prefix extractions, four shared-state blocks, absence of final
target arrays from worker inputs, public/final prediction hashes, 42 scored
prediction sets and all reference choices. It makes no calls or refits.
The numerical diagnostic makes eight primary fits and two algebra-check fits,
with assertions reproducing frozen reference/generated predictions and the
ridge scale identity. It is not an independent refit audit of every estimator.

The findings motivate a narrower prior hypothesis: preserve the estimator's
observation unit and scale conventions, and support local calibration of how
much evidence to use, rather than only exporting a method name and a hard
success threshold. No text-material treatment in this round has demonstrated
that benefit. Source reports about scientific applicability, implementation
reconstruction, and target-calibrated decisions remain distinct evidence needs.

The next meaningful agent test must establish reliable code delivery separately
from the scientific cohort, freeze an operationally complete source record and
matched controls, and evaluate actual programs against the same-information
calibration rule on new, fixed tasks. It must retain mixed and negative outcomes;
neither more favorable draws nor a new threshold fitted to these query labels
would validate the hypothesis. The original campaign is closed at 20 calls.

One dataset, prefix-selected stimuli, training images shared across subjects,
and upstream MVNN using both partitions constrain every result. Full archive
SHA/CRC verification is absent; the static gate is not OS isolation. This is
neither official ScienceAgentBench performance nor end-to-end EGAB benefit.
The canonical paper's claim strength is not increased by this diagnostic, and
the top-tier-paper objective remains unmet.
