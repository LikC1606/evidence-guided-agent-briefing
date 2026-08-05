# EGAB Operational-Prior Repair

> Historical diagnostic design. Superseded for the paper mainline by
> [EGAB-Lite](egab-lite-paper-mainline.md). The operational-boundary treatment
> and CRN language below must not be used for new confirmatory claims.

Date: 2026-07-31

## Problem

The latest two-round GNW audit showed that retrieval and selection were working,
but the Literature trajectory gain over Native was effectively zero. Agents read
and cited the evidence, yet a prior such as "nonlinear directed response matters"
did not force the implementation to produce a valid target-conditional,
source-to-target scoring operator.

The missing component was the bridge from prior state to executable scientific
operation.

## Repair

Each source-grounded factor may now include an algorithm-independent operational
boundary:

- supported scientific structure;
- implementation invariants that must hold;
- substitutions that do not implement the claimed mechanism.

When a factor has this boundary, every arm uses
`egab.scientific_hypothesis.v2`. The agent still chooses from the open hypothesis
space, but it must state the estimator family, attribution operator, direction
mapping, and preserved invariants. A legacy descriptive hypothesis is rejected
before implementation.

Downloaded sources are copied once to `source_bundles/<tree-sha256>`. Every
evidence arm binds that exact tree through `source_bundle_binding.json`. The
complete bundle remains controller-side; it is not silently added to agent
startup context.

## Next Experiment

The next GNW target must be generated from previously unused reserve seeds after
the protocol is frozen. It uses the same open proposal space in four arms:

| Arm | Identified component |
|---|---|
| Native | Cold-start agent |
| Evidence Only | Value of downloaded material |
| Uniform Prior | Value of the prior interface without source calibration |
| Literature Prior | Full source-grounded Bayesian prior |

The historical primary comparisons were Literature minus Uniform and Literature
minus Native over two-round accepted-incumbent AUPRC. Later audit showed that
these calls did not share model sampling seeds and therefore were not CRN or
paired model replicates. New EGAB-Lite experiments randomize arm order within
replicate blocks and analyze independent model calls explicitly.

Success requires both a meaningful mean effect of at least `0.01` and positive
sign consistency of at least `0.75`. A merely positive mean no longer passes.

## Current Claim

The system defect is repaired and covered by regression tests. The new causal
replication has been designed but has not yet produced a result.
