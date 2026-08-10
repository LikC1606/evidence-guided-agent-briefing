# Evidence-Guided Experiment Planning Evidence Brief

This document is an advisory summary of the same reviewed source material
used to construct the structured prior. It changes attention, not the
legal hypothesis or action space. The task contract and valid observations
override every suggestion below; outside routes remain legal.

Objective: Use public correctness and paired timing feedback to improve a NumPy Conv2D forward pass without narrowing the legal solution space.

Before each decision, read the task program, current feedback, and the
execution contract. The declared budget is 3 candidate evaluations,
with finalization rule: After at most three candidate evaluations, retain the best correctness-valid public candidate and stop before verifier-only evaluation.
Use a shared reference and matched contrasts when they are legal, reserve
a challenge or held-out check when affordable, and record uncertainty rather
than inventing a missing mechanism.

## Evidence Summary

Evidence thread 1: The task exposes Candidate route: expose NHWC spatial patches as a view and contract them with kernels using explicit einsum axes. Sources (NumPy 2.3 sliding_window_view documentation, NumPy 2.3 einsum documentation, Frozen vectorization task contract) support this local expectation: A stride-sliced sliding-window view followed by an explicit NumPy einsum can remove the Python spatial and filter loops while preserving the frozen Conv2D semantics and improving paired public runtime. A competing explanation is that The non-contiguous window view, einsum dispatch, or an incorrect axis order may erase the speed benefit or violate shape and numerical requirements. Transfer is high reliable, with high task fit and moderate uncertainty.
Use the thread when The implementation remains NumPy-only and preserves NHWC input and output order; The kernel windows fit the public task sizes without an explicit full im2col copy. The cheapest discriminating measurement is to Implement only the view-plus-einsum route, then run the frozen checker on both public correctness cases and its paired timing case (cost 1); look for A correctness-valid paired speedup of at least 1.5 supports the route; speedup at or below 1.2 contradicts it for this task and environment. Weaken or reject it when Any public correctness case fails; Paired correctness-gated speedup is at most 1.2; A controlled matrix-multiplication route is faster under the same checker. Abstain when The active candidate already implements an equivalent sliding-window einsum; The required NumPy API is unavailable in the frozen environment.

Evidence thread 2: The task exposes Candidate route: reshape extracted patches and kernels into one matrix product. Sources (NumPy 2.3 sliding_window_view documentation, NumPy 2.3 matmul documentation, Frozen vectorization task contract) support this local expectation: An explicit im2col-style patch layout with a single matrix multiplication may trade one bounded materialization for efficient dense contraction and improve paired public runtime while preserving output order. A competing explanation is that Patch materialization and transposition may dominate these small tensors, allocate excessive memory, or silently permute channel and kernel axes. Transfer is high reliable, with high task fit and moderate uncertainty.
Use the thread when The flattened patch order exactly matches the flattened kernel order; The temporary patch matrix remains bounded for the task shapes. The cheapest discriminating measurement is to Implement only the patch-reshape-matmul route and compare it with the same public reference loop and correctness cases (cost 1); look for A correctness-valid paired speedup of at least 1.5 supports the route; speedup at or below 1.2 contradicts it for this task and environment. Weaken or reject it when Any public correctness case fails; Paired correctness-gated speedup is at most 1.2; Temporary allocation or copying removes the expected runtime advantage. Abstain when The active candidate already uses an equivalent patch matrix and matrix product; The remaining budget cannot isolate matrix layout from other changes.

Evidence thread 3: The task exposes Guardrail: preserve stride, padding, output geometry, activation, and float64 behavior while changing the contraction. Sources (NumPy 2.3 sliding_window_view documentation, Frozen vectorization task contract) support this local expectation: A shape-derived patch construction can preserve the frozen convolution semantics across both public stride and padding regimes without retaining the original nested loops. A competing explanation is that A fast path may only work for stride one, same padding, or ReLU and can therefore produce an attractive timing on one case while breaking the API contract. Transfer is high reliable, with high task fit and low uncertainty.
Use the thread when The candidate computes output geometry from input, kernel, padding, and stride; Timing is considered only after the public correctness gate passes. The cheapest discriminating measurement is to Run both frozen public correctness cases, including stride two without activation and stride one with padding and ReLU, before interpreting any timing (cost 1); look for Passing every public case supports the public guardrail; passing half or fewer contradicts it, while partial coverage remains ambiguous. Weaken or reject it when Output shape differs on either public case; Numerical error exceeds the frozen tolerance; The no-activation or stride-two case fails. Abstain when Public checking cannot execute to completion; The candidate changes the constructor or forward API.

## Working Boundary

Choose the affordable measurement that most clearly separates a relevant
explanation from its alternative. Do not infer a nonlinear shape from one
contrast, do not repeat a contradicted idea without a recorded reason, and
finish when the execution contract requires finalization. The complete
equation, hypothesis, and measurement spaces remain open.

The evidence was reviewed before execution. A proxy review is not human
validation, and post-run outcomes must not be used to rewrite this brief
for the same comparison.

## Sources

- NumPy 2.3 sliding_window_view documentation (https://numpy.org/doc/2.3/reference/generated/numpy.lib.stride_tricks.sliding_window_view.html)
- NumPy 2.3 einsum documentation (https://numpy.org/doc/2.3/reference/generated/numpy.einsum.html)
- NumPy 2.3 matmul documentation (https://numpy.org/doc/2.3/reference/generated/numpy.matmul.html)
- Frozen vectorization task contract (../agent_workspace/AGENTS.md and ../agent_workspace/task_context.json)
