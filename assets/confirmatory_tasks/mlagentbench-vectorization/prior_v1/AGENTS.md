# Evidence-Guided Experiment Planning Prior

<!-- prior_bundle_hash: sha256:151b4d20374c0e5f75f3b5539e8a8d761bf3bea0aaba98f2a8ea584ff8cc6fcd -->

Objective: Use public correctness and paired timing feedback to improve a NumPy Conv2D forward pass without narrowing the legal solution space.

This is a source-grounded soft prior. Keep the complete legal hypothesis
and action spaces open. Observations and the task contract override this
document. Use routes outside these cards when feedback supports them.

## Runtime Contract

- Read before every decision: AGENTS.md; task_context.json; public_run_state.md; prior_planning_view.md.
- Budget: 3 candidate evaluations.
- Finalization: After at most three candidate evaluations, retain the best correctness-valid public candidate and stop before verifier-only evaluation.
- Preserve a common reference and use matched contrasts when feasible.
- The experiment harness records card state changes and observation references in a verifier-side ledger.
- Reserve a challenge or held-out check when the budget permits.

## Prior Cards

### V001: Candidate route: expose NHWC spatial patches as a view and contract them with kernels using explicit einsum axes.

- Sources: S001, S002, S004.
- Transfer: source reliability high; task fit high; uncertainty moderate.
- Claim: A stride-sliced sliding-window view followed by an explicit NumPy einsum can remove the Python spatial and filter loops while preserving the frozen Conv2D semantics and improving paired public runtime.
- Rival: The non-contiguous window view, einsum dispatch, or an incorrect axis order may erase the speed benefit or violate shape and numerical requirements.
- Applicability: The implementation remains NumPy-only and preserves NHWC input and output order; The kernel windows fit the public task sizes without an explicit full im2col copy.
- Cheapest test: Implement only the view-plus-einsum route, then run the frozen checker on both public correctness cases and its paired timing case. (cost 1); expect A correctness-valid paired speedup of at least 1.5 supports the route; speedup at or below 1.2 contradicts it for this task and environment..
- Falsify with: Any public correctness case fails; Paired correctness-gated speedup is at most 1.2; A controlled matrix-multiplication route is faster under the same checker.
- Abstain when: The active candidate already implements an equivalent sliding-window einsum; The required NumPy API is unavailable in the frozen environment.

### V002: Candidate route: reshape extracted patches and kernels into one matrix product.

- Sources: S001, S003, S004.
- Transfer: source reliability high; task fit high; uncertainty moderate.
- Claim: An explicit im2col-style patch layout with a single matrix multiplication may trade one bounded materialization for efficient dense contraction and improve paired public runtime while preserving output order.
- Rival: Patch materialization and transposition may dominate these small tensors, allocate excessive memory, or silently permute channel and kernel axes.
- Applicability: The flattened patch order exactly matches the flattened kernel order; The temporary patch matrix remains bounded for the task shapes.
- Cheapest test: Implement only the patch-reshape-matmul route and compare it with the same public reference loop and correctness cases. (cost 1); expect A correctness-valid paired speedup of at least 1.5 supports the route; speedup at or below 1.2 contradicts it for this task and environment..
- Falsify with: Any public correctness case fails; Paired correctness-gated speedup is at most 1.2; Temporary allocation or copying removes the expected runtime advantage.
- Abstain when: The active candidate already uses an equivalent patch matrix and matrix product; The remaining budget cannot isolate matrix layout from other changes.

### V003: Guardrail: preserve stride, padding, output geometry, activation, and float64 behavior while changing the contraction.

- Sources: S001, S004.
- Transfer: source reliability high; task fit high; uncertainty low.
- Claim: A shape-derived patch construction can preserve the frozen convolution semantics across both public stride and padding regimes without retaining the original nested loops.
- Rival: A fast path may only work for stride one, same padding, or ReLU and can therefore produce an attractive timing on one case while breaking the API contract.
- Applicability: The candidate computes output geometry from input, kernel, padding, and stride; Timing is considered only after the public correctness gate passes.
- Cheapest test: Run both frozen public correctness cases, including stride two without activation and stride one with padding and ReLU, before interpreting any timing. (cost 1); expect Passing every public case supports the public guardrail; passing half or fewer contradicts it, while partial coverage remains ambiguous..
- Falsify with: Output shape differs on either public case; Numerical error exceeds the frozen tolerance; The no-activation or stride-two case fails.
- Abstain when: Public checking cannot execute to completion; The candidate changes the constructor or forward API.

## Decision Rule

1. Mark inapplicable cards dormant before allocating measurements.
2. Prefer the affordable experiment that best separates an important unresolved claim from its rival.
3. Do not continue a supported card without residual, challenge, or interaction evidence.
4. Demote or retire a card after valid contradictory feedback; do not repeat it without a recorded reason.
5. Do not assign a nonlinear shape or interaction without an identifiable design.
6. Finalize when required and record unresolved uncertainty instead of issuing another experiment.

## Sources

- S001: NumPy 2.3 sliding_window_view documentation. https://numpy.org/doc/2.3/reference/generated/numpy.lib.stride_tricks.sliding_window_view.html
- S002: NumPy 2.3 einsum documentation. https://numpy.org/doc/2.3/reference/generated/numpy.einsum.html
- S003: NumPy 2.3 matmul documentation. https://numpy.org/doc/2.3/reference/generated/numpy.matmul.html
- S004: Frozen vectorization task contract. ../agent_workspace/AGENTS.md and ../agent_workspace/task_context.json
