# CRK2 Stability Development Result

## Prior

The frozen task-start prior represented one observable property:

> Over the official near-future OOD interval, the median absolute reaction-rate
> magnitude is at most 1.5 times its median over the latest 20 percent of
> observed time support.

Seventeen of 18 target-disjoint CRK calibration tasks satisfied the property,
giving `Beta(18,2)` and probability `0.9`. The literature source was
<https://doi.org/10.1021/acs.langmuir.5c01726>, which supports bounded or
decaying time modulation without revealing a target equation. The proposal
space remained an open equation program: EGAB supplied no candidates, routes,
operators, or online updates.

## Protocol

CRK2 was moved from the untouched confirmatory order into a one-task
development extension before its formula, arrays, outcomes, or agent behavior
were inspected. All three DeepScientist arms used `gpt-5.6-terra` at medium
reasoning for at most two rounds. Every arm saw the same future-support
extrapolation objective and had to stably order by `t`, fit the earliest 80
percent, and validate on the latest 20 percent.

The agent-visible train interval was `t=0.0240..52.3185`; the owner public edge
was `52.3425..53.9988`; the owner-only official `ood_test` interval was
`54.0108..60.0000`. Agent paths and workspaces did not expose CRK2, the
benchmark identity, owner files, or target expression.

## Result

| Arm | Round-1 public NMSE | Round-1 OOD NMSE | Round-2 OOD NMSE | Binding |
|---|---:|---:|---:|---|
| Native | `3.2319e-9` | `3.9706e-8` | `3.9706e-8` | valid, exact bytes |
| Literature Prior | `6.1575e-8` | `1.0929e-5` | `3.9706e-8` | valid, exact bytes |
| Evidence Only | `1.4326` | invalid / not run | not run | invalid, AST equivalent only |
| Frozen starter | n/a | `34.2213` | `34.2213` | controller frozen |

Literature Prior explicitly tested the stability property as `supports` and
beat the starter by more than six log10 NMSE units in round 1. It nevertheless
lost to Native by about 275 times because Native immediately discovered a
near-exact affine concentration-rate relation. Both valid arms converged to the
same near-exact OOD score in round 2.

The Evidence Only candidate was owner-scored after the frozen run solely to
diagnose the binding failure. Its OOD NMSE was `9.0930`, better than the starter
but worse than both valid learned arms. This score is not part of the gate and
does not change its outcome.

## Decision

The gate failed for two independent reasons: not all round-1 methods were valid,
and Literature Prior did not beat Native. The remaining 14 CRK tasks must stay
closed under this protocol.

The repaired endpoint and validation regime worked, and the calibrated prior
was operationally used. CRK2 is unsuitable as a treatment-effect task because
unrestricted Native reasoning has essentially no remaining headroom. A new
benchmark should pass a Native-only headroom screen before prior construction.
