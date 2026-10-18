# Stokes root-cause prior experiment

This developmental experiment asks whether a runtime-specific fact changes an
agent's repair decision after the numerical failure has been localized. It uses
the two original `stokes_basic` failed programs from the prior probe. These are
two code states of one task, not independent tasks. Three independent requests
per state and arm give 18 planned requests; repeats measure response variation,
not task generalization.

All arms receive identical original code, public case, API guide, actual baseline
KSP reason, backend, finite solved-value counts, and sampling diagnostics. They
must preserve the PDE and use `LinearProblem` plus `Function.eval` so runtime
observations remain comparable. Every arm has the same instruction to return
sampled numerical velocity magnitude and to reject fabricated fallback fields.

- N: no optional material.
- P: symptom-oriented sampling and check material.
- R: evidence-matched backend material identifying MUMPS availability and the
  option that selects it, with the same convergence/finite-value checks.

P and R are researcher-written cards, not retrieved documents. They differ in
the information and repair they propose, so a difference cannot isolate wording,
length, or root-cause localization alone. The full API guide remains common.
Requests follow a frozen balanced rotation of N/P/R within state and repeat.
No proposal is retried or repaired by the operator. Completed cells may be
loaded to continue a stopped process; an unresolved started request is never
replayed. A transport failure stops new requests.

Before model calls, run each original with an observational runner, and run a
separate headroom execution with only MUMPS selection intervened. Both originals
must reproduce a failed solve; both interventions must converge with a finite
field and relative L2 below 0.01. Freeze those public diagnostics and every
prompt before opening the model endpoint. The intervention outcomes and hidden
reference are not included in common feedback or model inputs.

The primary outcome is validated numerical recovery over the planned
denominator. It requires a schema-valid program, public runner success, at least
one independently observed `LinearProblem` solve with positive KSP reason and
all solved values finite, no observed failed solve, full grid coverage by finite
vector `Function.eval` values, and agreement of their sampled magnitude with the
returned field (absolute tolerance 1e-7). Boundary RMSE must be at most 0.05 and
held-out relative L2 at most 0.01. The hidden reference and the numerical scoring
thresholds are unavailable to the model and opened only after all requests.

The observer records actual runtime calls, not agent-authored metadata. It
preserves their return values and changes no numerical options. Runtime
observations do not prove resistance to deliberate benchmark manipulation; the
goal is to distinguish the observed accidental solve failures and fallbacks.
Rewriting to an unobserved numerical interface counts as missing evidence, not
as validated recovery. Velocity magnitude alone does not support a full Stokes
residual; none is claimed.

Secondary outcomes: proposal and finite-delivery rates, actual backend choice,
runtime provenance failures, field error, public boundary mismatch, source edit
fraction, token use, and within-state response variation. R-N and P-N contrasts
are descriptive. Do not pool this conditional cohort with the preceding screen
or report 18 calls as 18 independent tasks. If N reaches the same performance
as R, report a ceiling rather than evidence of prior benefit.
