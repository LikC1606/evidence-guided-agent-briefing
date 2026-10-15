# Failure-conditioned PDE prior probe: results

**Run:** `artifacts/pde-failure-conditioned-prior-20261008/`

The deterministic headroom gate passed for all three API-error states before
the endpoint was opened. The endpoint then completed all 20 planned requests
(five frozen failure states and four arms per state). No started request was
retried.

## Primary execution result

`program_valid` means that the public runner received the requested shape and
finite values. It does not certify that the field is numerically accurate.

| Failure state | N | D | A | S |
|---|---:|---:|---:|---:|
| `convdiff_low_pe/draw-0` | 1 | 1 | 0 | 1 |
| `heat_high_freq/draw-0` | 1 | 1 | 1 | 1 |
| `poisson_variable_kappa/draw-1` | 0 | 1 | 1 | 1 |
| `stokes_basic/draw-0` | 0 | 0 | 1 | 0 |
| `stokes_basic/draw-1` | 1 | 0 | 1 | 1 |
| **total finite deliveries / 5** | **3** | **3** | **4** | **4** |

The actionable arm A delivered a finite `stokes_basic/draw-0` field,
where N and D failed. Runtime observation subsequently showed that this was
an analytic fallback after a failed numerical solve, not numerical recovery.
A also failed the `convdiff_low_pe` revision because its returned
`solver_info` omitted a required field, and the N request for Poisson returned
no schema-valid proposal. These are counted in the planned denominator.

## Numerical-quality diagnostic

The fixed-support evaluator records finiteness and computes relative L2 error
against the held-out verifier after the run. The execution endpoint itself did
not expose that reference. The following is an exploratory diagnostic that
labels `rel_l2 <= 1e-2` as low field error; the cutoff was chosen after the
run only to separate the observed near-zero errors from the catastrophic
`rel_l2 = 1` zero-field outputs.

| Failure state | N | D | A | S |
|---|---:|---:|---:|---:|
| `convdiff_low_pe/draw-0` | 1.1e-6 | 1.1e-6 | invalid | 1.1e-6 |
| `heat_high_freq/draw-0` | 7.0e-5 | 7.0e-5 | 7.0e-5 | 7.0e-5 |
| `poisson_variable_kappa/draw-1` | no proposal | 8.8e-6 | 8.8e-6 | 8.8e-6 |
| `stokes_basic/draw-0` | invalid | invalid | 0 | invalid |
| `stokes_basic/draw-1` | 0 | no proposal | 1.0 | 1.0 |
| **low-error fields / 5** | **3** | **3** | **3** | **3** |

Thus the finite-delivery gain of A over N disappears under the quality
diagnostic. A returns an all-zero field for `stokes_basic/draw-1` where N
returns a field with zero reference error; S produces the same zero field. The
current primary endpoint would count both as successful because zeros are
finite and have the requested shape.

## Reference-free checks and solver provenance

`scripts/run_failure_conditioned_public_gate.py` evaluates the existing
outputs using only public cases. It checks shape/finiteness, non-degeneracy
conditional on nonzero forcing or boundary data, boundary RMSE, and an
independently calculated centered finite-difference residual where the
returned field supports one. All four arms pass the available public checks
on 3/5 states. The two zero Stokes fields fail both non-degeneracy and boundary
consistency (boundary RMSE 2.22).

This retrospective screen uses diagnostic thresholds, not a preregistered
endpoint. The scalar residuals are about 6.4e-4 for convection-diffusion and
1.7e-3 for Poisson. Heat's final field does not supply a time derivative, and
Stokes' magnitude does not supply velocity components or pressure, so their
PDE residuals are recorded as unavailable, not passed. Only three of the 14
finite outputs report a KSP convergence reason in their metadata; reported
metadata alone is not independent evidence.

To inspect the four finite Stokes proposals, the programs were executed again
with unchanged source in fresh isolated workspaces. A runner observer recorded
the actual `LinearProblem.solve` convergence reason, finite solution-vector
entries, and finite `Function.eval` outputs without changing those return
values. All four original fields were reproduced exactly. All four solves had
KSP reason -11, zero finite values among 37,507 solution-vector entries, and
zero finite evaluation values. Even the two fields with reference error zero
were therefore not numerical recoveries: their source falls back to analytic
expressions. A process return code of zero, field boundary checks, and even
zero reference error do not establish successful numerical execution.

The same four sources then received a single explicit deterministic
intervention in a separate runner: set
`pc_factor_mat_solver_type="mumps"`, leaving all other solver options and
proposal code unchanged. The resulting observations were:

| Quantity | Original backend | MUMPS intervention |
|---|---:|---:|
| Converged proposals | 0/4 | 4/4 |
| KSP reason | -11 | 4 |
| Finite solution-vector entries, each run | 0/37,507 | 37,507/37,507 |
| Finite evaluated velocity components, each run | 0/20,000 | 20,000/20,000 |
| Relative L2 field error | 0 or 1 | 1.29e-6 |
| Boundary RMSE | 0 or 2.22 | 1.51e-6 |

This identifies a reachable backend repair for these four proposals. It is a
retrospective within-program intervention on selected Stokes deliveries, not
four new tasks or evidence of a model-prior treatment effect. These eight
local executions make zero model requests and do not change the original
20-request denominator.

## What the run establishes

The API failures often provide enough information for N to infer a local
repair. This small cohort provides no evidence that descriptive background D
helps over N. More importantly, an all-nonfinite field does not locate the
fault in sampling: the four traced Stokes proposals failed inside the linear
solve. Their fallbacks conceal that failure, including with apparently perfect
fields. The actionable card's hypothesized sampling repair therefore did not
establish genuine Stokes recovery.

The defensible result is that **both finite-delivery and field-error endpoints
can misclassify failed numerical programs as recovered**, and that an observed
backend failure has a demonstrated, minimal repair in this runtime. The next
hypothesis about useful priors is more precise: a prior should add a missing
fact that resolves the root-cause decision, bind it to a minimal repair, and
check the repaired computation before postprocessing. The manual MUMPS
intervention proves repair headroom here; it does not yet prove that providing
such a prior causes an agent to choose it.

## Next experiment specification

The next cohort should compare (i) no optional prior, (ii) a symptom-level
sampling/check card, and (iii) an evidence-matched backend card, with identical
public runtime diagnostics available in all arms. Freeze state selection,
request order, and outcomes before further model calls. A second independent
Stokes task is needed before making a task-generalization claim. The verifier
should report separate fields for:

1. shape and finite coverage;
2. independently observed solver convergence and finite solved values before
   fallback; distinguish agent-reported metadata from runner observations;
3. non-degeneracy when the public forcing or boundary data are nonzero;
4. boundary-condition mismatch on the public boundary;
5. a normalized PDE residual or an independently recomputed coarse/refined
   consistency check.

The evidence-matched prior should associate an observed failed LU solve with
testing the available MUMPS backend and checking positive KSP reason plus
finite solved values. The observed computation must pass before a returned
field can count as recovery. Report delivery, low field error, and validated
numerical recovery separately. Generic finite-output checks alone are
insufficient, as the two analytic fallbacks demonstrate.

Machine-readable evidence: `public_quality_gate.json`,
`public_gate_trace/analysis.json`, `public_gate_mumps_intervention/analysis.json`,
and `backend_intervention.json` under the run directory.
