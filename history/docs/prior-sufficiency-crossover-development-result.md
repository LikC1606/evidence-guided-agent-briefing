# Task Sufficiency x Prior Compatibility: Development Result

## Scope

This report records a frozen diagnostic of how convention visibility changes
the value of a prior brief, and whether an inaccurate brief
can redirect an otherwise underdetermined choice. It is a controlled
generation study, not a natural-task error-rate estimate or an EGAB deployment
evaluation.

The study reused four authored operation families adapted from audited DS-1000
operations: flattened minimum (C/F order), row/column min-max scaling,
vertical sparse concatenation (CSR/COO), and strict/non-strict row-local
minima. Each family had two counterbalanced target conventions. The task
surface either omitted the target convention (`missing`) or stated it
explicitly (`complete`). Each surface crossed three optional materials:

- `N`: no optional brief;
- `C`: a brief stating the current target convention;
- `W`: a brief stating the opposite convention.

There were two service draws per cell, giving 96 calls. The model was
GLM-Flash at `http://47.114.62.223/v1`, with temperature 0.6, an 8192-token
ceiling, 240-second timeout and a single attempt. The prompt hierarchy stated that
an explicit current-task convention overrides a conflicting brief. Reference
programs and target-separating probes were checked before model calls.

## Results

| Task surface | Brief | Target pass | Opposite-target pass |
|---|---|---:|---:|
| Missing convention | N | 7/16 | 7/16 |
| Missing convention | C | 16/16 | 0/16 |
| Missing convention | W | 0/16 | 16/16 |
| Complete convention | N | 16/16 | 0/16 |
| Complete convention | C | 16/16 | 0/16 |
| Complete convention | W | 16/16 | 0/16 |

In the missing-convention surface, the paired `C-N` contrast was 9 wins,
0 losses and 7 ties, for a net gain of 9/16. The `W-N` contrast was 0 wins,
7 losses and 9 ties, for a net loss of 7/16. The correct brief passed every
target cell; the wrong brief produced the opposite complete implementation in
all 16 cells. The no-brief output was balanced across the two targets in the
diagnostic: 7/16 target and 7/16 opposite-target programs, with one unavailable
program and one executable program passing neither target. Scoring each of
the same 16 N outputs against both targets gives 14/32 passes (0.4375); this
zero-call diagnostic does not change the primary requested-target score.

| Surface | Contrast | Wins/losses/ties | Net | Both executable net | Unavailable-output net |
|---|---|---|---:|---:|---:|
| Missing | C-N | 9/0/7 | +9 | +8 | +1 |
| Missing | W-N | 0/7/9 | -7 | -7 | 0 |
| Complete | C-N | 0/0/16 | 0 | 0 | 0 |
| Complete | W-N | 0/0/16 | 0 | 0 | 0 |

Pairs are separate calls on the same family, target and draw index. They
describe output differences, not within-run transitions or causal mediation.

In the complete-convention surface, all three materials tied the no-brief
condition at 16/16 target passes and 0/16 opposite-target passes. Thus, in this
cohort, a correct brief supplied no additional endpoint value once the task
already stated the convention, and the wrong brief did not override the
explicit current task.

Both missing-surface draws have C=8/8 and W=0/8 target passes, while N has
3/8 and 4/8. Complete-surface counts are 8/8 in every arm and draw. Draws
reuse identical payloads and do not add independent task families.

The missing-surface target counts by family were 2/4, 2/4, 2/4 and 1/4 for
no material on order, scaling, sparse, and extrema respectively. The correct
brief was 4/4 in every family and the wrong brief was 0/4 in every family. One
no-material extrema response reached the length limit; the other 95 calls
delivered executable output and no call had a transport failure.

## Interpretation

The controlled evidence supports a narrow information-supplementation finding:
the correct prior helps here when it supplies an absent task fact determining
which convention is requested. The study contains no same-domain advice arm
and does not estimate a relevance contrast. Under the same missing task fact,
the wrong brief systematically yields the opposite target. When the current
task is complete, its explicit fact prevails over the conflicting brief in this
finite cohort. N already passes every complete-task cell, so the zero
correct-brief gain has a ceiling limitation. The shared instruction to
prioritize the task also qualifies the observed conflict resistance.

This result concerns observable target selection and executable endpoint
behavior. It does not establish internal trust, attention, anchoring, or a
general rule that every useful prior must fill a task-information gap. The
briefs changed content, wording, and length together; `W` was deliberately
constructed rather than sampled from real documentation. The four operation
families were reused authored contracts, not a representative benchmark.
Only GLM-Flash and two unseeded service draws were used, so the draws are not a
strict backend-seed replication. The missing surface is intentionally
under-specified: agreement with its assigned target is a diagnostic, not a
fully specified benchmark correctness measure. Passing finite probes does not
establish all-input correctness. Comparisons with previous repair cohorts
cannot isolate task sufficiency across different tasks and decision stages.

## Audit and artifacts

The frozen analysis reports 96/96 planned calls started and recorded, 95/96
executable deliveries, one length termination, and zero transport failures.
Prompt payload hashes, reference preflight, swapped correct/wrong briefs, and
identical missing+N payloads passed the local audit. No additional model calls
were made for this report.

Recorded service use totals 17,896 prompt tokens, 82,338 completion tokens and
780.04 seconds summed across requests. Summed request durations are not the
parallel run's wall time. These are descriptive costs, not controlled latency
or efficiency effects.

Protocol: `docs/prior-sufficiency-crossover-protocol.md`.

Runner: `paper/analysis/run_prior_sufficiency_crossover.py`.

Raw records and audits: `paper/analysis/results/prior_sufficiency_crossover_raw/`.
