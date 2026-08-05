# CRK Development Result

## Prior

Two exact literature passages and 18 target-disjoint CRK calibration tasks
defined one task-start property: a single autonomous `a*A + b*A^2` law is OOD
insufficient. Calibration produced `Beta(18,2)`, or probability `0.9`. The
agent still generated from an open equation-program space; EGAB supplied no
candidate, route, operator list, or online update.

Frozen literature sources:

- <https://doi.org/10.1007/s11538-016-0220-y>
- <https://doi.org/10.1021/acs.langmuir.5c01726>

## Endpoint Audit

The legacy snapshot builder loaded official `test` into `hidden_test.npz`.
Therefore CRK8 and CRK23 did not measure OOD despite their frozen labels. Their
Literature Prior gains are retained only as exploratory ID evidence:

| Task | Native round 1 | Evidence round 1 | Literature round 1 | Endpoint |
|---|---:|---:|---:|---|
| CRK8 v2 | 0.027735 | 0.028423 | 1.07e-8 | official ID `test` |
| CRK23 | 0.112258 | invalid | 0.001232 | official ID `test` |

CRK23 used identity-free agent paths. Evidence Only failed before method
emission because of a one-character syntax error, so its three-arm gate did not
pass.

## Clean OOD Gate

CRK27 was rebuilt with explicit owner-only `ood_test` before any agent call.
All three DeepScientist arms used `gpt-5.6-terra` at medium reasoning, two
rounds, one exploratory command, and at most one command repairing only a failed
execution. No arm used the repair allowance. Every round-1 method was bound
exactly to its successful public-data analysis output.

| Arm | Round-1 OOD NMSE | Round-2 OOD NMSE | First mechanism |
|---|---:|---:|---|
| Native | 118440.79 | 7895.79 | affine concentration law |
| Evidence Only | 9399.20 | 6889.33 | first-order concentration loss |
| Literature Prior | 98319.44 | 98319.44 | time-modulated quadratic kinetics |
| Frozen starter | 2137.18 | 2137.18 | constant training mean |

Literature Prior generated a mechanism distinct from both controls and had a
valid public cross-validation estimate, but it did not beat Evidence Only and
all learned candidates were worse than the starter on OOD. The gate therefore
failed and no confirmatory task was opened.

## Diagnosis

The public analysis optimized random in-support cross-validation while the
primary endpoint was future-support OOD extrapolation. Literature Prior's
time-modulated term improved public CV but extrapolated unstably. The prior was
also too weakly identifying: knowing that autonomous mass action is
insufficient does not distinguish a bounded transient or non-classical order
from an unbounded time trend.

The next protocol must expose the evaluation regime equally to every arm and
use support-edge validation without prescribing candidate equations. A stronger
CRK prior must be calibrated on an observable stability property, not merely on
the failure of a broad baseline family.
