# AlgoTune Robertson Feasibility

Date: 2026-07-18

## Decision

The treatment-blind `NATIVE/NO_PRIOR` screen passed. Proceed to source-grounded
prior feasibility; do not run an EGAB arm until evidence and arm manifests are
frozen.

The two-round native run moved from `1.080x` public mean speedup to `1.632x`
hidden mean speedup with 100% correctness. A fixed-code timing calibration using
CPU-pinned paired ratios reproduced `1.644x` hidden mean speedup with `3.08%`
paired CV, below the 5% gate.

## Frozen Source

- Repository: https://github.com/oripress/AlgoTune
- Commit: `dff9914c10800c7a031c9e8c3d4d1c8cd1b38906`
- Public task description: Robertson stiff chemical kinetics
- Official output: final three-species concentration vector
- Official correctness rule: physical validity, mass conservation, and
  agreement with independent Radau and BDF references
- Official endpoint: correctness-conditioned speedup over the reference solver

The repository contains model solutions under `results/`, including a GPT-5.4
solution. The entire `results/` tree, task validator, reference solver, timing
records, and hidden problems must remain owner-only.

## Runtime Gate

Local environment: Python 3.12.10, NumPy 2.4.4, SciPy 1.17.1.

| n | Radau minimum (ms) | Independent BDF (ms) | References agree |
|---:|---:|---:|---|
| 64 | 23.680 | 18.680 | yes |
| 256 | 33.213 | 28.594 | yes |
| 1,024 | 47.875 | 34.622 | yes |
| 4,096 | 55.924 | 38.653 | yes |
| 16,384 | 61.618 | 57.943 | yes |
| 65,536 | 69.997 | 48.232 | yes |

Twenty-instance owner evaluation should remain within a few seconds before
process and repeated-timing overhead. This passes the fast-iteration gate.

## Remote Gate

- Python: 3.11.11
- NumPy: 1.26.4
- SciPy: 1.16.3
- `unshare -Urn`: available and successful
- Private user/mount namespace with tmpfs mount: successful

The candidate worker can therefore run without network access while the owner
evaluator path is masked inside its mount namespace.

## Agent Surface

Expose only:

- `program.md`: equations, input/output contract, budgets, and allowed libraries
- `solver.py`: starter `Solver.solve(problem)` using the public Radau baseline
- `run_contract.json` and public feedback history

Allow edits only to `solver.py`. Keep the program space open: the agent may use
any auditable NumPy/SciPy/Python implementation that passes the source audit.

## Owner Surface

Keep owner-only:

- deterministic public and hidden problem manifests
- reference Radau and BDF solvers
- correctness validator and timing harness
- all official `results/` code and timing records
- final hidden metrics until final submission

Before execution, parse candidate Python and reject file, process, environment,
reflection, dynamic import, serialization, and network access. Run the accepted
candidate in an unshared network/mount namespace and mask the owner snapshot.

## Native Screen

- Agent: local DeepScientist through local Codex
- Model: `gpt-5.4`, medium reasoning
- Budget: two research rounds
- Public feedback per round: validation correctness, mean speedup, invalid count,
  and timing dispersion on a frozen public subset
- Final endpoint: hidden 100% correctness plus arithmetic mean speedup
- No prior mount, no network search, no automatic retry

Retain the task only if round 1 improves over the starter without reaching the
ceiling, round 2 still changes the endpoint, and the hidden result remains both
correct and measurably below the best attainable reference. Reject native
failure, native saturation, unstable timing, or evaluator leakage before any
EGAB treatment.
