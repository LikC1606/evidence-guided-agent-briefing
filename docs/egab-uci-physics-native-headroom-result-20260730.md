# UCI Physical Prior Block Native Headroom Result

## Decision

The frozen UCI physical-regression block is closed. Zero of three tasks passed
the pre-registered Native headroom gate, while at least two were required. No
EGAB treatment arm was generated or run, so this result is not evidence for or
against the Literature-versus-Uniform prior contrast.

| Task | Native decision | Public result | Screen result |
|---|---|---:|---:|
| Yacht Hydrodynamics | Reject without a model call | Starter `0.082317` | Starter `0.056738` |
| Concrete Strength | Reject | Final `0.352996` | Final `0.288146` |
| Energy Efficiency | Reject | Final `0.292010` | Final `0.222833` |

Yacht was rejected deterministically because its starter screen NRMSE was
already below the frozen `0.10` saturation threshold.

For Concrete, Native proposed histogram gradient boosting. After a metric-blind
repair corrected the estimator class name, the candidate was valid but improved
public NRMSE by only `0.004219` (`0.352996` to `0.348776`), below the frozen
`0.03` promotion threshold. The controller therefore retained the starter.

For Energy, Native independently proposed histogram gradient boosting. Its
public NRMSE was `1.614576`, a regression of `1.322566` from the `0.292010`
starter, so the controller retained the starter. The final screen difference
from the starter was only floating-point recomputation noise.

## Integrity

- Runner commit before model calls: `93846ae`.
- Concrete model invocations: `3` (proposal, implementation, one metric-blind
  implementation repair).
- Energy model invocations: `2` (proposal and implementation).
- Evaluator outputs: `9` public, `2` screen, `0` hidden.
- Automatic task retries: `0`.
- Treatment outcomes observed: `false`.
- Decision artifact SHA-256:
  `0a1836b8cec25b0efaaccbf91803692bc50d6a57ccf05ada0f9c90020e9dd7f0`.

The durable local package is
`D:/My work/egab_runs/uci_physics_native_headroom_v1_20260730`.

## Interpretation

This block fails as a confirmatory EGAB vehicle under its frozen admission rule,
not because an EGAB prior was ineffective, but because treatment was never
allowed to start. Both called Native agents converged on the same generic model
substitution despite different tasks, and neither produced a promotable method
from anonymous features in one round.

The run also identifies an admission-design mismatch. Requiring Native to
improve an anonymized task by `0.03` preferentially removes tasks where
source-derived feature semantics could create the largest startup advantage.
Changing this gate after seeing these outcomes would be post hoc, so UCI v1
remains closed. A fresh block should instead establish executable open-program
headroom and source-independent task validity before calls, then test the
pre-registered Literature-versus-Uniform startup-prior contrast directly.
