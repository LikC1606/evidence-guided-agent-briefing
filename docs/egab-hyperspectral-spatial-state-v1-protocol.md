# Hyperspectral Spatial-State Prior V1

Status: `frozen_before_public_agent_execution`

## Question

Does a literature-derived task-start belief about one conditional data property
improve an agent's first open hypothesis on Pavia University and Salinas?

The property is: local spatial context may contain class-relevant information
conditional on the central pixel spectrum. It is additive, not a choice between
exclusive algorithms. The central spectrum remains relevant in both states.

## Prior

Five independent pre-outcome hyperspectral sources provide four positive cases
and one boundary-spillover counterexample. A Beta-Bernoulli reference-class
estimate gives `P(true) = 5/7`; the Uniform arm uses `P(true) = 1/2`. The
controller samples one state with a common random number before round 1. The
agent sees the sampled state and matching evidence, but not either probability.

## Public Design

- Tasks: Pavia University and Salinas, with deterministic disjoint `8x8`
  spatial-tile train/public/hidden splits.
- Frameworks: AutoResearch first; DeepScientist runs only if the frozen
  AutoResearch public gate passes.
- Model: local Codex `gpt-5.6-terra`, reasoning effort `medium`.
- Budget: one open-generation round, six paired Literature/Uniform replicates
  per task and framework.
- Frozen CRN strata: three shared-true, two Literature-only-true, and one
  shared-false pair.
- Endpoint: equal-task mean of the natural-stratum-weighted paired difference
  in raw-candidate public balanced accuracy.
- Restrictions: no candidate menu, reranking, online prior update, automatic
  retry, target-label probe, hidden metric, or outcome-based task replacement.

The public gate requires positive family and Literature-only-true effects, all
24 raw candidates valid, all audits passing, all Literature-only-true candidates
retaining central spectra, and a Literature-only-true hybrid rate of at least
`1/2`. Route diversity and sampled-state-to-route determinism are always
reported, including on failure.

## Hidden Design

Hidden evaluation is permitted only after both framework public gates pass.
The exact raw `candidate_edit_surface/method.py` files are frozen by hash and
evaluated once on both hidden splits with zero model calls, no feedback, no
retry, and no selective rerun. The hidden gate requires a positive equal-task
family effect in both frameworks and all 48 methods valid.

## Claim Boundary

This is a bounded two-task, one-round test of task-start prior efficacy. The
six-pair estimator is descriptive and supports no universal population or
formal significance claim. A failed gate remains negative evidence and stops
the corresponding downstream stage.
