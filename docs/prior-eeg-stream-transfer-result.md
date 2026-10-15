# Streamed EEG prior intervention: delivered controls outperform source records

2026-10-06. All12 scientific requests terminate;8 programs execute. Independent
reconstruction passes4 prefixes, request/payload/SSE assembly, shared candidate
and feedback, public decisions, worker input isolation and84 prediction sets.
This cohort finally supplies numerical material contrasts, with mixed delivery.
It does not show useful agent priors: B loses to N in both directions, and
the sole complete ID-N contrast also loses. D-B is effectively tied in one
direction and slightly worse in the other. The I and full-factorial effects
remain unidentified because I never executes.

## Fixed design and delivery

Protocol: `docs/prior-eeg-stream-transfer-protocol.md`.
New Sub09/Sub10 subjects, both directions; train0:384, validation384:512,
public calibration test0:24, final queries72:96. Nested source query counts
4/12/80, seed611100; target truth is its80-repeat mean. Final target arrays
are absent from worker inputs. Eighteen reference fits and all public choices
and reference predictions are frozen before scientific calls. Final scores
are computed only after every generation stage ends.

All arms share task/schema/data/calibration permissions and execution budgets.
N has no source report; B retains source success/failure and11-repeat rule;
I adds precise observation-unit/normalization/loss conventions; D adds boundary
drift and precision-matched convex-blend guidance; ID combines both additions.
Source method is optional, never a required legal algorithm. Materials differ
in information and length. One initial no-material program per direction is
then branched into all five arms with exactly the same code/feedback. Ten
revision payloads are frozen together. No retry, rescue or added draw occurs.

deepseek-flash uses stream=true, include_usage=true, temperature.6,
max_tokens32768 and480-second timeout at http://47.114.62.223/v1.
The2-MiB stream bound is common and fixed; one initial stream exceeds it.
This includes event overhead, not just code/reasoning characters, so its failure
is a transport-record budget artifact, not scientific inability. Its partial
events remain saved; usage is absent. Other transport and execution evidence
must not be conflated with this cap.

| State / material | Requests | Complete stop-terminated code | Valid execution |
| --- | ---: | ---: | ---: |
| Initial |2 |1 |1 |
| N revision |2 |2 |2 |
| B revision |2 |2 |2 |
| I revision |2 |1 |0 |
| D revision |2 |2 |2 |
| ID revision |2 |1 |1 |

The10-to-09 initial program executes and scores. Its shared revisions are
changes to a natural valid incumbent, not repairs to a planted failure.
The09-to-10 initial lacks code after the size cap; its five revisions share
an empty state and delivery-failure feedback. It is not a scientific-error
repair. These two state types must remain separate.

I09-to-10 produces code but calls `rng.choice(80,size=(24,r),replace=False)`,
requesting24*r globally distinct indices; that exceeds the population and
fails. Per-stimulus sampling would require separate draws, but the primary
code is not patched. I10-to-09 ends at the32768-token length ceiling without
code. ID09-to-10 is a complete terminal stream with finish_reason=stop but
no content; it remains unavailable. ID10-to-09 executes. Exactly8/12 primary
programs are legal and finite, including the one initial program.

Observed usage across11 usage-bearing replies:18,556 prompt tokens and195,995
completion tokens, including183,483 reported reasoning tokens. The capped
stream's consumption is unknown. A no-material scientific revision runs for
124.02seconds and finishes normally, independently adding a sustained stream
observation to the separate synthetic probe. No causal transport/model comparison
is identified across cohorts.

Acquisition retains its first manifest and a wrapper-direction implementation
revision recorded before numerical extraction; subjects, final block, materials
and endpoints do not change. Full archive SHA/CRC is unverified, and upstream
MVNN still uses both partitions. The static numerical gate is not OS isolation.

## All generated final endpoints

Normalized RMSE uses target training-stimulus-mean scalar SD. Aggregate is the
arithmetic mean over source repeat counts4/12/80, with each regime retained.

| Direction / state | Material | r=4 | r=12 | r=80 | Aggregate |
| --- | --- | ---: | ---: | ---: | ---: |
| 09 to10, empty initial | N | .285073 | .282017 | .275019 | .280703 |
| 09 to10, empty initial | B | .289173 | .286560 | .283225 | .286320 |
| 09 to10, empty initial | I | unavailable | unavailable | unavailable | unavailable |
| 09 to10, empty initial | D | .289181 | .286559 | .283225 | .286322 |
| 09 to10, empty initial | ID | unavailable | unavailable | unavailable | unavailable |
| 10 to09, valid initial | Initial N | .277207 | .274785 | .270970 | .274321 |
| 10 to09, valid initial | N | .276403 | .273591 | .268665 | .272886 |
| 10 to09, valid initial | B | .275246 | .274436 | .272193 | .273959 |
| 10 to09, valid initial | I | unavailable | unavailable | unavailable | unavailable |
| 10 to09, valid initial | D | .277207 | .274808 | .270970 | .274328 |
| 10 to09, valid initial | ID | .278916 | .276703 | .272597 | .276072 |

| Delivered contrast | Complete states /2 | Delta09-to-10 | Delta10-to-09 |
| --- | ---: | ---: | ---: |
| ID-N |1/2 | unavailable | +.003186 |
| I-B |0/2 | unavailable | unavailable |
| D-B |2/2 | +.000002 | +.000370 |
| ID-I |0/2 | unavailable | unavailable |
| ID-D |1/2 | unavailable | +.001743 |
| B-N |2/2 | +.005616 | +.001072 |
| ID-I-D+B |0/2 | unavailable | unavailable |

Positive deltas are worse. B-N worsens aggregate by2.00%/.39%, though B improves
r=4 in the valid-initial direction. D-B is near-identical in the empty-state
direction; its other aggregate is slightly worse despite improving r=80.
The sole ID-N complete pair is worse by1.17% in aggregate and in all three
regimes. No unavailable I/factorial contrast is imputed as zero or a loss.

Within-stimulus2000-resample conditional intervals (seed611101) for B-N are
[.003479,.007781]/[.000389,.001770]; ID-N's available interval is
[.001538,.004943]. D-B intervals cross zero in both directions. These describe
the fixed predictions and24 query stimuli; they do not supply independent-task
or independent-agent inference, and omit calibration/subject uncertainty.
Two directions share subjects/stimuli and have one unseeded draw each.

## Same-information numerical comparators

| Direction | Template / raw validation | Unconditional source | Hard source rule | Matched hard choice | Matched source-map blend |
| --- | ---: | ---: | ---: | ---: | ---: |
| 09 to10 | .290983 | .284448 | .284144 | .284144 | .283210 |
| 10 to09 | .281045 | .278600 | .276865 | .278229 | .276238 |

The generated N programs beat the matched source-map blend by.89%/1.21%
and the source hard rule by1.21%/1.44%. That does not establish a generally
superior LLM search algorithm: the reference has a fixed nine-map registry,
whereas generated programs may construct other legal affine predictors.
The public inputs and calibration permissions are identical, but model families
and internal fit/search counts differ. There is no verified equal-fit advantage.

The10-to-09 matched hard choice rejects the map at12 repeats, yet the map
helps the final query there. Hard public selection has finite-sample errors;
calibration is an available decision signal, not an oracle. Both prospective
source-map blends still modestly beat their hard source rules. That numerical
value cannot be reassigned to textual-prior benefit when N already calibrates.

## Observed program changes, without a causal-mechanism claim

The valid initial program already uses public calibration and multiple affine
predictions. Its N revision adds global spatial and per-channel temporal
predictors to per-coordinate/per-time models, and fits normalized NNLS mixtures
on20 precision-matched public subsets. The empty-state N program separately
searches per-time channel ridge alphas and fits channel-specific blend weights
using stacked precision-matched calibration predictions. N is therefore neither
an uncalibrated template nor an implementation-only control.

B09-to-10 uses a single native-unit centered full ridge trained on flattened
repetitions, plus an analytic repetition-dependent blend. D09-to-10 uses the
same estimator and estimates blend risk over contiguous matched-repeat blocks;
their predictions are nearly identical. B10-to-09 combines a native flattened
full map with simpler affine predictors using NNLS. D10-to-09 mostly preserves
the initial multi-predictor code, with negligible endpoint change.

ID10-to-09 faithfully uses384 stimulus means, scalar train SDs, coordinate
templates, standardized full ridge alpha10000 and public clipped blend weights
averaged over20 matched subsets. It removes the initial program's broader
predictor portfolio and has higher final error than N. Fidelity to the source
estimator therefore does not establish optimality on the new subject pair.
Different programs change many elements; the comparison does not identify
portfolio restriction as a causal mediator or an internal anchoring mechanism.
Content length, stochastic draws and state differences remain confounds.

## Implication and remaining contribution requirement

This directly falsifies a local expectation that adding estimator conventions
and calibration guidance must improve this code-generation workflow. A source
success record can provide a reproducible hypothesis while a no-material agent
already uses its legal data to build a better predictor. The correct evaluation
is incremental utility against that competent baseline, not against a template
that artificially ignores public information.

Useful-prior research therefore needs to locate an actual unresolved decision
and retain alternatives and target feedback; source-method identity and source
success alone are insufficient. This cohort establishes no better briefing
method. The negative result and missing I effects remain in the paper, rather
than selecting the successful reference-policy gains as positive agent evidence.

Raw artifacts: `paper/analysis/results/prior_eeg_stream_transfer_raw/`.
Runner: `paper/analysis/run_prior_eeg_stream_transfer.py`.
Independent audit: `paper/analysis/audit_prior_eeg_stream_transfer.py`.
No additional programs, subjects or favorable draws are appended after scoring.
The full top-tier objective still needs independent scientific task families,
replicated agent contrasts and a contribution beyond existing workflow/API-memory
and generic negative-transfer findings.
