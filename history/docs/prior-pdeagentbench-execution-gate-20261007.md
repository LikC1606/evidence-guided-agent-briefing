# PDEAgent-Bench zero-call execution gate

**Date:** 2026-10-07  
**Pinned commit:** `0ba9853f82a78196796fa4eeaf0951eb4c000a00`  
**Model calls:** 0  
**Decision:** blocked before benchmark execution

This gate checks whether the current Westlake workspace can execute the
candidate task without involving a model. The machine-readable record is
`paper/analysis/results/prior_pdeagentbench_execution_gate_20261007.json`.

The complete repository was checked out at the pinned commit into a temporary
read-only smoke-test directory. The commit has no `LICENSE` or `COPYING` file,
although its README links a CC-BY 4.0 license. That leaves redistribution and
data-use permission unresolved.

The host has a rootless Podman-compatible `docker` command, but the active
Python environment contains NumPy only among the required numerical stack. The
imports for `sympy`, DOLFINx, MPI, PETSc, UFL, and Basix are unavailable. The
official single-case oracle command therefore exits before solving
`poisson_basic`; the observed first missing dependency is `sympy`, followed by
the FEM stack that the oracle imports. No model or external service was called.

Two local synthetic solver scripts exercised the agent output wrapper. A valid
50×50 output with all required `solver_info` keys produced both `solution.npz`
and `meta.json`, and the universal metric implementation returned zero RMSE,
zero MAE, and `R²=1` against an identical synthetic reference. A malformed
solver was rejected for missing `solver_info` before an output was accepted.
This validates the wrapper's basic success and rejection paths only; it is not
a PDE solve and does not validate relative-L2 against an oracle or runtime
thresholds.

The candidate remains outside the manuscript's main results. To reopen the
gate, the next run must resolve the license, provide a pinned DOLFINx-capable
environment (or an explicitly frozen supported container), execute one oracle
case, and repeat the valid/malformed checks with the actual evaluator and
runtime endpoint. Case selection must then be frozen by equation family before
any model calls.
