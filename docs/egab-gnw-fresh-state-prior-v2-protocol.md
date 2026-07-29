# Fresh GNW Sampled-State Prior V2

Status: `frozen_before_v2_agent_execution`

## Why V2

GNW V1 exposed the full prior probability to the agent. Literature (`0.9231`)
and Uniform (`0.5`) usually generated the same ExtraTrees mechanism, so the
probability contrast did not create an identifiable task-start state. V2 tests
one delivery-mechanism repair after the V1 public result was known. It is a
development experiment, not confirmatory evidence.

## Intervention

The task, source corpus, factor wording, Literature probability, Uniform
probability, public case, baseline, model, evaluator, and hidden-data policy are
unchanged. The controller uses a common random number to draw one advisory
factor state from each arm before round 1. The probability and draw remain
controller-private. The agent sees only the uncertain sampled state and its
matching frozen evidence, then generates one hypothesis from the complete open
action space. No candidate set or algorithm menu is supplied.

## Design

DeepScientist runs six paired Literature/Uniform blocks for one public round.
Replicate IDs are selected before V2 outcomes by scanning positive integers and
retaining the earliest IDs that fill fixed causal-stratum quotas:

- `3` shared-true pairs;
- `2` Literature-only-true pairs;
- `1` shared-false pair.

The resulting replicate IDs are `1, 2, 4, 5, 6, 8`. Arm order alternates within
pairs. There is no automatic retry, online prior update, or hidden evaluation.

## Metrics

The primary endpoint is the natural-stratum weighted paired difference in
round-1 system utility AUPRC. System utility is the selected final public AUPRC:
an invalid or rejected candidate retains the verified incumbent, while a
proposal-stage terminal failure retains the controller-verified starter. This
is an observed fallback outcome, not candidate-metric imputation.

Secondary endpoints are the discordant-stratum utility difference, valid-only
candidate difference, invalid/failure counts, and sampled-factor use.

The public gate requires:

- weighted Literature-minus-Uniform utility strictly above zero;
- discordant-stratum utility difference strictly above zero;
- Literature invalid/failure count no higher than Uniform;
- all startup-state, trace, open-generation, and public-evaluator audits pass.

Passing only justifies freezing an independent cross-framework or hidden
replication. Failing stops this delivery route.
