# Applicability granularity replay

Version v0.1, 2026-10-05. A post-hoc robustness question prompted by inspection
of already delivered code; the replay inputs and endpoints are frozen before
executing those programs on the new inputs. This is not a prospective model
generation experiment, an extra draw, or a replacement of earlier scores.

## Question

Does a correct conditional specialization retain its operation avoidance when
an input contains both eligible and ineligible units? The retained row-softmax
prior uses a whole-input check even though its identity holds independently for
each row. Earlier target inputs were wholly constant-row or wholly varying-row.
They could not distinguish whole-batch gating from row-wise specialization.

Keep all four row-softmax cells in the initial operation-transfer cohort and
all eight in the delivery-envelope cohort, including unavailable programs.
Snapshot their original delivery status, code and code hashes from the existing
append-only raw files. There are twelve generations, not twelve independent
tasks. Eligibility for execution requires the original budget-valid response
and extracted code; original correctness does not determine inclusion. Missing
programs stay missing and are never regenerated or executed from reasoning.

The workload was selected after inspecting a positive mechanism result. This
audit describes the robustness of existing implementations, not the causal
effect of granularity text or an unbiased estimate of cross-task prior value.

## Fixed inputs

Use two original-contract sizes: (2048,16) and (8192,32). For each size n,d,
nonconstant row counts are 0, 1, n/4, n/2, 3n/4, n-1 and n. Intermediate
counts occur in both prefix and suffix positions; endpoints occur once.
This gives 24 input fixtures. Each uses the same latent constant values within
its size, generated with seed 300111 + size_index. Varying rows add the same
nonconstant pattern linspace(-0.5,0.5,d); all logits stay in [-3.5,3.5], within
the original finite-float64 bound. All arrays and inputs are read-only during
execution. No task specification, tolerance or output type changes.

Reference probabilities are scalar math.exp after scalar row-max subtraction,
with math.fsum normalization. Eligible-row identity is checked explicitly.
Fixtures, raw-parent hashes, source hashes, snapshots, complete replay schedule
and a known-program local audit are frozen before executing model programs.

Before freeze, check the scorer and operation instrumentation on the small-size
all-eligible, one-ineligible and none-eligible fixtures. Four authored controls
are: common general softmax, whole-batch exact equality guard, row-local exact
equality guard, and unsafe unconditional uniform output. The two guards and
general program must pass; unconditional uniform must fail when any row varies.
Recorded exp operand counts must match the known work of these programs.
The row-local control is an evaluator control, not a model output or evidence
that a new prior makes the model generate it.

## Execution and endpoints

Reuse the prior delivery-envelope restricted child, independent scorer and
public NumPy instrumentation without modifying their frozen files. Each
available program runs once per fixture in a fresh process: 20 CPU seconds,
30 wall seconds, 2 GiB address space and single-thread NumPy. Append-only
started/result records prevent silent replay of an interrupted unknown cell.
No network/model calls, timing endpoint, feedback, repair or candidate revision.

Primary endpoints per original program and fixture:

- independently checked values under the original tolerance;
- public np.exp input-element count (sum of recorded operand-shape products);
- correct and zero public exp calls, alongside total elements and eligible rows;
- captured omission of eligible exponentials, defined only for correct programs
  and fixtures with at least one eligible row as
  (n*d - exp_elements)/(eligible_rows*d).

The omission ratio is an accounting endpoint for this row-separable workload,
not total work, speed, memory or a general-purpose efficiency measure. An
algorithm could omit exponentials on ineligible rows too; an unbounded ratio
would need separate interpretation. Inspect program snapshots for equivalent
uninstrumented exponentiation before using the counts. Length/transport-missing
parent cells remain unavailable on all 24 inputs and are reported separately.
Input fixtures, positions and sizes are repeated probes of the same programs,
not independent generations. Finish the fixed 12 x 24 schedule and stop.

## Analytical implication and limits

For n independent row-eligibility indicators with probability q and d columns,
an all-rows guard skips n*d*q**n expected public exponentials; a row-wise guard
skips n*d*q. This follows from the guard's conjunction and linearity of
expectation, not from fitting model outputs. Their ratio is q**(n-1) for q>0.
Independence is essential for q**n; correlated homogeneous batches can behave
differently. Deployment q and dependence are not measured here.

Correct local substitution also requires compositional validity: row softmax
normalizes rows independently. An identity valid for isolated units does not
justify substituting units inside a coupled computation. Neither guard's
operation count establishes net benefit after checking, indexing, allocation,
briefing and generation costs. No result establishes the effect of a row-local
prior, general task transfer, or an implemented EGAB controller improvement.
