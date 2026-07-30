# Glider Dynamics Hidden Confirmatory Protocol V1

Status: `frozen_before_hidden_evaluation`

Freeze the 24 methods already selected by public validation: 12 DeepScientist
methods and 12 independent AutoResearch methods. Evaluate each method exactly
once on the owner-only 80-row test split. Hidden evaluation makes no model calls,
does not adapt a method, and permits no retry or selective rerun.

For each framework and natural stratum, compute paired `Uniform mean_nmse -
Literature mean_nmse`, then weight the three stratum means by `0.50`, `0.25`,
and `0.25`. Positive values favor the literature prior.

The confirmatory gate requires a strictly positive weighted effect in both
frameworks, all 24 methods valid, all 24 methods scored exactly once, zero model
calls, and no retry or selective rerun. Pooled effects, discordant-stratum
effects, signs, and solved counts are secondary.

This is a task-level held-out confirmation. One test split and six pairs per
framework do not support a broad population or formal significance claim.
The DeepScientist source run retained the documented public-label isolation
limitation: labels were physically present, although its frozen command audit
found no access in 24 rollouts. AutoResearch is the independently clean public
replication and physically excluded those labels from every agent workspace.
