# Mechanism Sensitivity Simulation

Seed: `20261002`; episodes per cell: `20000`; cells: `240`.

## Model assumptions

- The task has one useful route and multiple less useful routes.
- A native Agent starts with probability 0.45 of selecting the useful route.
- Prior fit controls the probability of selecting the useful route initially.
- Objective feedback detects a wrong prior with probability `feedback`.
- `anchoring` is the probability of repeating a wrong prior route after a failed attempt.
- Context cost shrinks the prior's initial advantage and adds a small utility cost.
- Success probability is 0.72 on the useful route and 0.08 otherwise; budget is five actions.

These assumptions are a transparent sensitivity model, not an Agent run.

## Minimum prior fit for positive utility

The table fixes context cost at 0.15 and anchoring at 0.50.

| feedback reliability | minimum fit with positive utility delta |
|---:|---:|
| 0.00 | 0.80 |
| 0.30 | 0.60 |
| 0.60 | 0.60 |
| 0.90 | 0.60 |

## Extremes across the grid

- Best utility delta: `0.0909` at fit=0.95, feedback=0.0, anchoring=0.8, context_cost=0.0.
- Worst utility delta: `-0.2679` at fit=0.2, feedback=0.0, anchoring=0.8, context_cost=0.0.

## Interpretation

The simulation produces the qualitative boundary required by the framework:
a low-fit prior can be harmful, higher feedback reliability lowers the fit
needed for positive utility, and anchoring makes wrong priors more costly.
This is an internal-consistency result under the stated assumptions, not
evidence that a real Agent has these parameter values.
