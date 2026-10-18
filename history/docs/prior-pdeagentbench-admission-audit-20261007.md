# PDEAgent-Bench candidate admission audit

**Date:** 2026-10-07  
**Status:** conditional candidate; no model calls

This is a result-blind audit of whether PDEAgent-Bench can supply a stronger
independent scientific task family for the prior-material study. It does not
report an agent score and does not treat the repository's published leaderboard
as a result for this project. The machine-readable record is
`paper/analysis/results/prior_pdeagentbench_admission_audit_20261007.json`.

## What was verified

The repository was pinned to commit
`0ba9853f82a78196796fa4eeaf0951eb4c000a00`. The frozen snapshot contains the
645-row `benchmark_v2.jsonl`, the prompt builder, the execution wrapper, the
universal metric implementation, and the README. Their URLs, SHA-256 hashes,
and byte counts are retained under
`paper/analysis/results/prior_pdeagentbench_admission_raw/`.

The benchmark has 11 equation families: Poisson (91), convection-diffusion
(84), reaction-diffusion (64), linear elasticity (63), Stokes (61),
biharmonic (57), heat (50), Helmholtz (62), Burgers (43), wave (42), and
Navier–Stokes (28). Cases are evaluated against an oracle field with a grid
relative-L2 endpoint and runtime criterion. The repository provides a concrete
`solution.npz` output contract and evaluator code, so this has a substantially
stronger scientific endpoint than the single Matbench-derived bulk-modulus
screen.

The source wrapper removes `manufactured_solution`, oracle mesh settings,
finite-element settings, and oracle solver settings from the agent case view.
However, the generated prompt can expose pass/fail thresholds derived from the
oracle result, and the agent case specification carries `evaluation_config`.
That information must be either held identical and explicitly declared in all
arms or removed by a local frozen wrapper before a prior comparison.

## Why this is a better candidate, and why it is not admitted yet

The task has real numerical fields, multiple PDE regimes, and choices about
discretization, stabilization, linear solves, and verification. A prior can
therefore target a live method decision while preserving the legal solver
space. Its main risks are also visible before any calls:

- the repository has no `LICENSE` file at the pinned commit even though the
  README carries a CC-BY badge; redistribution and data-use permission remain
  unresolved;
- DOLFINx/Firedrake/deal.II and their numerical stacks are a substantial
  execution dependency, so a failed installation could masquerade as a prior
  failure;
- most cases contain manufactured solutions in the source JSON, and adjacent
  generated cases can share templates. A random case split would overstate
  generalization;
- pass thresholds and an API guide are part of the existing task contract, so
  they must be identical across `N`, `B`, and `M` and cannot be counted as the
  treatment;
- the benchmark's 645 rows are cases, not 645 independent scientific
  discoveries. Family-level holdouts are required for any transfer claim.

The candidate is therefore **conditionally stronger but not yet runnable as a
paper experiment**. The current paper should continue to describe Matbench as
one completed continuous endpoint and should not call PDEAgent-Bench a result.

## Gates before the first model call

1. Resolve the license and redistribution question at the pinned commit.
2. Freeze a DOLFINx-only subset and run one oracle case, one valid reference
   solver, and one malformed solver through the evaluator.
3. Verify the parser, error metric, timeout, and runtime measurement with no
   model call; retain all failures.
4. Select cases by equation family and reserve at least one family-level
   holdout. Do not select cases using treatment outcomes.
5. Freeze matched `N` (no added material), `B` (general finite-element
   background), and `M` (condition-specific method cards with applicability
   conditions and a public check). Keep the API guide, case specification,
   thresholds, tools, feedback, and budget identical.
6. Record planned-denominator delivery, executable validity, relative-L2,
   runtime, recovery after public feedback, method/check choices, and cost.

The first screen should use a small pre-registered DOLFINx subset spanning
several equation families. It should be a replication and task-admission
screen, not a replacement claim for the existing paper. A positive result
would justify a later multi-family cohort; a zero or delivery-only result would
still be informative about the prior's realization and delivery boundary.

## Evidence boundary

This audit uses only the pinned public repository snapshot and zero model calls.
It does not validate the benchmark's license, install the FEM stack, execute an
oracle, or estimate any prior effect. Until those gates pass, no PDEAgent-Bench
number belongs in the manuscript's main results.

The subsequent zero-call environment and contract check is recorded in
`docs/prior-pdeagentbench-execution-gate-20261007.md`. It confirms the output
contract and malformed-output rejection with synthetic local solvers, while
the oracle run remains blocked by missing numerical dependencies.
