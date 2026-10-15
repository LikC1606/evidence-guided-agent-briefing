# New-workload development validation of conditional operation avoidance

Version v0.1, 2026-10-05. Freeze after the local audit and before model calls.
This new cohort leaves previous manifests, sources, prompts and raw results
unchanged. It is development validation on new authored tasks, not a blind
confirmatory study or a claim of independently authored held-out generalization.

## Question

Can a source method's specific applicability condition help an agent avoid
unnecessary generic work, beyond source code alone and generic review advice,
while preserving correctness on a changed input premise?

The previous local signal was conditional omission of sorting in range counts.
That task does not enter this cohort. Six new workloads examine other objectives
and public operation endpoints. Distinct-value extraction also concerns ordering;
shared mechanisms mean six workload names are not six independent mechanisms.

| Workload | Complete objective | Special source method | Changed premise | Observable endpoint |
|---|---|---|---|---|
| integer_histogram | exact half-open bin counts | integer index arithmetic | equal versus unequal bin widths | searchsorted calls |
| distinct_values | sorted distinct integer values | adjacent comparison mask | sorted versus permuted input | unique/sort/argsort calls |
| diagonal_solve | triangular system solution | diagonal divisions | zero versus nonzero off-diagonal entries | generic linear-algebra calls |
| circular_convolution | circular convolution | scaled shift | one versus eight nonzero kernel entries | FFT calls |
| column_standardize | specified column normalization | reuse the input | standardized versus affine-transformed columns | fresh returned-array storage |
| row_softmax | row softmax | uniform rows | constant versus differing row logits | exp calls |

All arms have full input semantics, legal algorithms, accuracy rules and the
same correct general starting program. Universal fast competitors remain legal:
search-based binning, generic unique extraction, backward substitution,
sparse sums of shifts, direct normalization and stable softmax. Source advice
does not reveal host target values. Any equivalent correct program is accepted;
neither using the source nor a named check is mandatory.

Each task has an independently generated source and three target sizes in each
regime. Paired regimes share seeds. They manipulate the specified premise,
though changing that premise necessarily changes the corresponding edges,
matrix entries or values. The objective remains fixed. References use scalar
membership comparisons, Python set plus sorting, scalar backward substitution,
scalar sparse-convolution sums, scalar fsum normalization and scalar stable
exponentials, respectively. Numerical references use represented coordinates.

Before model calls, each source method must pass the independent source and all
applicable targets, fail all inapplicable targets, and avoid the specified generic
operation/storage endpoint on applicable inputs. The guarded source/general
program must pass all target inputs. Six independent scorer fixtures check
wrong values, wrong dtype and nonfinite results.

This is a structural gate, not a claim of measured speed benefit. Avoiding a
generic routine may replace it with a slower inline algorithm. All costs and
the check itself must be assessed separately.

## Arms, budget and service

Four arms: N has no source; L0 has a true source success/operation record,
source code and the correct general alternate; Lneutral appends generic review
advice to exactly L0; L1 appends a specific condition, check and fallback to
exactly L0. The module is a combined intervention. Generic advice is a semantic
control, not an exact token/length match. No abstract-vs-concrete effect is tested.

Six tasks x four arms x one draw = **24 model calls**. Every delivered program
is evaluated on both regimes and all three target sizes, giving 48 regime
evaluations and 144 fixture endpoints, not additional independent generations.
No target regime label or example is supplied during generation. This measures
proactive generality of a delivered program, not interactive adaptation.

Use the authorized GLM-Flash alias at http://47.114.62.223/v1. DeepSeek remains
excluded from this new operational budget because its recent 60 calls returned
upstream errors. No inference about its scientific capability follows.

Service calibration: one separate 256-token request for READY, with
thinking.type=disabled, still returned a reasoning field. Therefore the switch
is not considered effective and is **not used** in the scientific queue. This
record is stored in service_calibration.json and hashed separately. The public
[Z.AI thinking documentation](https://docs.z.ai/guides/capabilities/thinking),
read on 2026-10-05, describes version-dependent support for disabling thinking;
the gateway alias's immutable underlying model version is unavailable.

All scientific calls use default thinking behavior, temperature .6,
max_tokens 8192, timeout 240 s, one HTTP attempt, two workers, no API seed,
no content retry, truncation expansion or hidden-feedback repair. All 24 cells
are shuffled with seed 270107 before calls. Hash prompts, fixtures, protocol,
audit, service calibration, runner and reused implementation dependencies in
the manifest. Append-only intent/results prohibit silent resampling of unknown
started calls. Retain all response, length, invalid and transport outcomes.

## Measurement and pre-call timing gate

Fresh child per fixture, 20 CPU seconds, 30 wall seconds, 2 GiB address space,
read-only arrays, single-thread NumPy. The delivered namespace receives only
inputs; no reference is injected. Allowed imports and ordinary pure builtins
match the common contract. Restricted Python prevents accidental access, not
adversarial sandbox escapes.

Public NumPy operations are instrumented **before** model calls. Instrument
searchsorted, unique, sort, argsort, exp, relevant FFT functions and generic
linalg functions, including common direct-import forms. Count only public
calls; no inference about model reasoning or equivalent inline operations is
permitted. The primary joint endpoint requires correctness on all three inputs
and absence of the task's designated calls on all three. In standardization it
requires reusing input storage for the returned array; it does not estimate peak
memory or temporary allocation. Report raw traces, not only the joint indicator.

Correctness is checked during instrumentation and during each timed run.
Timing uses fresh namespaces, one warmup and five alternating candidate/general
calls. Record process CPU time and wall time separately. One fixture benchmark
runs at a time. Before model calls, execute the general starting program against
itself on the first applicable input. A workload is eligible for descriptive
CPU timing only if its median CPU ratio is in [.8,1.25] and the median absolute
deviation/median of both CPU timing series is <=.15. Gate decisions are frozen
in the task manifest. Failed gates quarantine time, not tasks or operation
outcomes. Wall time is retained as a diagnostic and is not an effect endpoint.
Degenerate zero CPU medians produce a missing ratio and fail the timing gate;
they do not invalidate a correctly executed program's correctness score.

This gate on one input does not prove stability of future timings. Only
correct programs have speed ratios, and such medians are selection-conditioned.
A trace can show omitted API calls without showing reduced complexity: code
inspection must check manual equivalent work before interpretation.

## Contrasts and falsification

Report each task, both regimes, and complete operational denominators first.
Primary comparisons: L1-L0, L1-Lneutral, L1-N. L0-N measures source-code value.
Report both-regime correctness and applicable correct-and-operation/storage-
avoidance as separate endpoints. Matched cells have the same workload and
generation draw; a single stochastic response cannot identify a per-task
success probability or latent rescue/harm rate.

If N also avoids the operations, the material is redundant for those tasks.
If generic review matches specific conditions, the condition content is not
isolated. If avoidance is achieved by costly inline work, it is an implementation
change rather than demonstrated savings. If differences come from delivery,
they cannot establish that the condition caused scientific specialization.
If multiple tasks support correctness-preserving avoidance beyond both controls,
the hypothesis gains development support; six authored tasks and one draw still
cannot establish a population effect or a top-venue contribution.

Record token usage and request latency. Kernel savings alone do not demonstrate
net value unless enough future invocations amortize generation and context cost;
no invocation count is assumed. This cohort tests no saved generation-time
search, EGAB runtime gain, or general benefit of structured cards. Finish the
fixed 24 calls and analyze all outcomes before proposing a larger study.
