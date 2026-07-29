# Fresh GNW Hidden Confirmatory V1

Status: `frozen_before_hidden_generation`

The hidden stage uses the already registered GNW cases `case-003` through
`case-005`. Before generating them, it freezes the final public-selected method
from all 12 DeepScientist cells and all 12 AutoResearch cells. Hidden evaluation
then runs those 24 methods on all three networks without model calls, feedback,
adaptation, retries, or selective reruns.

The primary effect is unchanged: for each framework and hidden network, compute
the paired Literature-minus-Uniform AUPRC difference within each frozen causal
stratum and weight the stratum means by their natural probabilities. Average
that value over the three hidden networks. Success requires a positive effect
in both frameworks and all 24 methods to be valid on all three networks.

A fixed-seed hierarchical bootstrap interval and exact paired sign tests are
reported as supplementary uncertainty summaries. They do not replace the
primary estimand or alter the gate. With only three hidden networks, the
interval remains descriptive rather than a population-wide confidence claim.
