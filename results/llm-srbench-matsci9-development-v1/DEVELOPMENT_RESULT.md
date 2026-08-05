# MatSci9 Development Result

## Setup

MatSci9 was moved from the untouched confirmatory order into a one-task
development extension before its formula, data, or agent behavior was
inspected. The remaining nine MatSci confirmatory tasks stayed closed.

All three DeepScientist arms used `gpt-5.6-terra` at medium reasoning for two
rounds. Every arm received the same open equation space, official OOD endpoint,
and epsilon-ordered support-edge validation. The Literature Prior arm received
one property: `P(non-affine OOD stress response)=11/14` from a target-disjoint
`Beta(11,3)` calibration. No equation, operator menu, or candidate set was
provided.

## Result

| Arm | Round 1 OOD NMSE | Round 2 OOD NMSE | Round 1 prior test |
|---|---:|---:|---|
| Native | `14.111889` | `8.4801e-13` | not available |
| Evidence Only | `14.110924` | `23.770306` | not available |
| Literature Prior | `14.110924` | `1.312733` | rejects |
| Frozen starter | `38.252527` | `38.252527` | not available |

All methods were valid, used support-edge validation, and had exact-byte source
bindings. The Prior arm read the prior and exact literature passage.

The frozen rank-only condition technically passed because the Prior round-1
NMSE was numerically below all controls. This is not a meaningful treatment
effect: its advantage over Evidence Only was only `8.557e-8` NMSE, or a
relative `6.064e-9`. Both arms submitted the affine-interaction family, and the
Prior arm explicitly rejected the supplied non-affinity property.

Round 2 gives a useful diagnostic rather than a win. Prior improved by `90.7%`
within arm and beat Evidence Only by `94.5%`, but Native found a near-exact
cubic response and beat Prior by roughly `1.55e12` times in NMSE.

## Decision

Do not open the remaining nine confirmatory tasks. The development gate was
underspecified because a strict numerical rank can pass on a scientifically
negligible difference. More importantly, the calibrated property concerns
hidden OOD behavior while the agent can only test it on the visible support
edge. On this task that proxy produced a false round-1 rejection and delayed
the useful nonlinear route instead of accelerating it.
