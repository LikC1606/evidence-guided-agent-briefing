# Prior Material Analysis Paper Figure and Table Specifications

**Status:** design freeze v0.1  
**Date:** 2026-10-02

The compact manuscript currently implements two evidence-linked figures:
`paper/figures/decision_boundary_framework.svg` (the four-step decision
discriminator and its two observed failure boundaries) and
`paper/figures/prior_effect_intervals.svg` (descriptive finite-sample contrast
intervals). The broader conceptual figures below remain supplement/design
options and are not presented as measured results.

## Figure 1: Prior as a Decision Intervention

```text
source material -> prior card -> initial route preference -> action
                                      ^                    |
                                      |                    v
                         card state <- public feedback <- observation
```

Add two dashed moderator arrows: `task headroom` to the action/outcome path and
`verification complexity` to the feedback/card-state path. The figure must show
that a prior can affect both initial action selection and later recovery, and that
feedback can demote the prior without changing the legal action space.

## Figure 2: Prior Taxonomy Matrix

Rows: declarative, procedural, mechanistic, negative, meta-control, exemplar,
oracle. Columns: task locality, actionability, falsifiability, provenance,
feedback compatibility, context cost, and leakage risk. Use `high / medium / low`
as conceptual labels only; do not imply a validated numerical scale.

## Figure 3: Prior Lifecycle

```text
dormant -> active -> supported
              |          |
              v          v
        inconclusive -> retired
              |
              v
           abstained
```

Transitions must be triggered by applicability checks and public observations.
The original source card remains frozen; only the runtime state changes.

## Figure 4: Causal Decomposition Protocol

Show three matched contrasts:

```text
content:   no prior              vs task-local prior
structure: prose prior           vs structured prior
feedback:  masked/shuffled       vs objective public feedback
```

Place `task headroom`, `model`, `seed`, `budget`, `legal action space`, and
`evaluator` in the common-control box. This figure is a protocol diagram, not a
result plot.

## Table 1: Evidence Matrix

Use `prior-material-literature-evidence-matrix.md`. Add columns for direct
locator, evidence class, and transfer boundary in the typeset version.

## Table 2: Proposition-to-Measurement Map

| Proposition | Primary process measure | Secondary endpoint / harm measure |
|---|---|---|
| P1 locality x headroom | first-action quality stratified by headroom | best@budget, AUC |
| P2 actionability | prior-use rate, route adoption | cost-to-success |
| P3 falsifiability | post-contradiction repetition, pivot latency | harmful-following rate |
| P4 content versus structure | structure-content discordance in actions | paired endpoint delta |
| P5 non-monotonic quantity | utilization versus token/position budget | utility per token |
| P6 external feedback | recovery after wrong-prior injection | masked-versus-true feedback contrast |
| P7 quality-signaling risk | adoption of incorrect high-confidence card | harm relative to no prior |
| P8 defeasibility | card retirement and abstention latency | regret or loss after contradiction |

## Figure 5: EGAB Boundary Cases

Use a small two-axis conceptual plot with `task headroom` on the x-axis and
`prior/task fit` on the y-axis. Place DS-1000 in a high-base, modest-headroom
region, BixBench near a capability-floor region, and SciBench near a
capability-ceiling region. Label this as an interpretation figure, not a fitted
empirical surface.
