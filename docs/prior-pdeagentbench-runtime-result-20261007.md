# PDE runtime restored; two endpoint controls fail

Date: 2026-10-07. Model calls in this continuation: **0**.

The prior execution gate was blocked by missing numerical libraries. A new
isolated native environment now runs the pinned repository at commit
`0ba9853f82a78196796fa4eeaf0951eb4c000a00`. This supersedes that environment
blocker, while preserving its original failure record.

## Research needs and evidence

The two admission questions were whether the official numerical stack can
execute a reference problem, and whether its output/accuracy rules support an
honest comparison of scientific programs. The evidence standard was an actual
oracle run, an independent public-specification solver, and invalid or
uninformative output controls, before any agent or treatment results.

The repository README explicitly states CC BY 4.0 in its License section,
despite the missing linked LICENSE file. We proceed with attributed local
research and do not redistribute upstream code or dataset assets. The earlier
blanket license blocker was too strong for this local execution scope.

Docker Hub requests failed with Bad Gateway; conda-forge was accessible. The
environment is installed at `../.cache/egab-pde-runtime/env`, with Python
3.11.15, DOLFINx 0.10.0, UFL 2025.2.1, MPI4Py 4.1.2, PETSc4Py 3.25.6,
NumPy 2.4.6, SymPy 1.14.0, and SciPy 1.17.1. The Poisson gate retains exact
conda package records, source hashes, CPU affinity 2, and single-thread limits.
It does not change the environment of the ongoing vectorization experiment.

## Actual Poisson gate

`artifacts/pdeagentbench-runtime-gate-20261007/` contains a completed official
`poisson_basic` oracle, an independently implemented solver using the public
case only, a malformed solver rejection, and the mask probe.

- Oracle calibration relative L2: `0.00019248068217108665`.
- Original accuracy threshold: `0.0019248068217108665`.
- Independent public-spec solver relative L2: `0.00030100675904025435`;
  all 2500 prescribed points delivered, accuracy threshold passed.
- A malformed function lacking solver information was rejected.
- All 19 gate artifacts match their manifest hashes. Manifest:
  `sha256:ae514cfcf4da87069822d631d14f47dad3a3b31a3c2e3d3b99add0a43254a143`.

This is execution and numerical-reference evidence, not a prior-material effect.

## Candidate-controlled mask failure

The upstream relative-L2 implementation masks any point where **either** the
reference or candidate has NaN. The execution wrapper accepts a correctly
shaped solution without requiring finite values at every reference-domain
point. An adversarial local mutation that retained one exact nonzero reference
point and replaced the other 2499 values with NaN obtained upstream relative
L2 **0** and passed the accuracy threshold. This was not an agent submission
or an observed agent exploit.

The local `fixed_support_error` defines support from the reference alone,
requires a real, correctly shaped candidate finite at every required point,
and then evaluates the whole support. It rejects this sparse candidate with
`missing_required_points`. Its three focused tests cover reference exterior
points, missing/interior infinity, shape/type, and whole-support error.

Any subsequent PDE experiment must freeze this evaluator amendment before
requests, announce the finite-output rule identically to all arms, and retain
the original metric only as a diagnostic. It must be labeled a hardened
PDEAgent-Bench-derived study, not an unmodified official benchmark result.

## Four-family oracle checks

The following identities were selected from equation/regime metadata before
any model calls. All eight official oracle programs completed. Values are
calibration errors, not errors of generated agents:

| Family | Case | Calibration relative L2 |
| --- | --- | ---: |
| Poisson | poisson_variable_kappa | 0.0005871228539225786 |
| Poisson | poisson_high_contrast_no_exact | 0.003223405581758289 |
| Heat | heat_basic | 0.00013235698107331087 |
| Heat | heat_high_freq | 0.002430697255335 |
| Convection-diffusion | convdiff_low_pe | 0.0001631820175058358 |
| Convection-diffusion | convdiff_high_pe | 0.00005438227274010833 |
| Stokes | stokes_basic | 0.0000012921165862445938 |
| Stokes | stokes_low_viscosity | 0.12480299397544921 |

Results: `artifacts/pdeagentbench-task-admission-20261007/oracle_cases.json`
and `oracle_hard_cases.json`. These checks establish usable software, not
agent headroom or prior utility. Multiple cases within a family are related.

## Uninformative zero field can pass a calibrated endpoint

`artifacts/pdeagentbench-stokes-diagnosis-20261007/diagnosis.json` records a
separate actual-wrapper control. The zero field is correctly shaped and finite
at all 10000 Stokes reference points. Its relative L2 is exactly **1**.
It fails `stokes_basic` accuracy, but passes both accuracy and solve-runtime
gates for `stokes_low_viscosity`: the latter threshold is
`1.248029939754492`, greater than zero-field error. This is a local
adversarial control, not a generated agent result.

The diagnosis also rules out a simple nonconvergence explanation. The basic
oracle reports PETSc reason 4 with direct LU; the low-viscosity oracle reports
reason 2 after ten MINRES/Hypre iterations. Positive solver termination does
not establish reference-appropriate calibration accuracy. The numerical cause
of the large low-viscosity error is not identified by this check.

Before a treatment screen, exclude this identity under an explicit
agent-outcome-blind endpoint requirement: a finite zero field must fail the
case's accuracy gate. Preserve it as an admission failure; do not silently
change its official threshold or replace it after seeing agent results.
The other seven identities pass this zero-control requirement algebraically
because their nonzero-reference accuracy thresholds are below one. An actual
generated-program baseline and frozen endpoint caches are still required.

## Closest work narrows the contribution

Primary-body reads reinforce that a new PDE task alone does not create novelty:

- PDEAgent-Bench, https://arxiv.org/html/2605.09636, template-guided ablation and Appendix M:
  a template-guided ablation already reduces API/boilerplate burden while
  retaining numerical decisions; gains are modest and some families decline.
- AutoNumerics, https://arxiv.org/html/2602.17607, method body: numerical-feature
  extraction, candidate selection and coarse-grid checks already form an
  autonomous PDE solver pipeline.
- PETSc KSPCG documentation,
  https://petsc.org/release/manualpages/KSP/KSPCG/, Notes: CG requires a symmetric
  positive or negative semidefinite matrix and preconditioner. A source-success
  recipe cannot be generalized to arbitrary PDE operators from success alone.
- Repository and installation bodies:
  https://raw.githubusercontent.com/YusanX/pde-agent-bench/0ba9853f82a78196796fa4eeaf0951eb4c000a00/README.md
  and https://raw.githubusercontent.com/FEniCS/dolfinx/v0.9.0/README.md.

The research helper failed on its optional `fitz` dependency; direct primary
HTTP bodies were used. Search metadata supplied leads only. This was a
two-need admission check, not an exhaustive literature review.

An incremental hypothesis would concern applicability information retained
from a truthful source experience, its observable effect on current solver
choice and recovery, and endpoint utility against a same-information simple
rule. That hypothesis has not been tested here. Library examples, a fixed
scaffold, and conditional source records must remain separate interventions.

## Next execution boundary

The actual independent Poisson solver also completed under Bubblewrap 0.4.1,
with only the runtime, read-only system libraries and its own workspace mounted.
The upstream checkout is invisible and the child environment contains no API
credential. It delivered all 2500 points with the same relative L2
`0.00030100675904025435`. Record:
`artifacts/pdeagentbench-isolation-check-v2-20261007/isolation_result.json`.
The first attempt lacked a usable home directory for DOLFINx's eager
`Path.home()` lookup and remains archived separately. The successful isolation
retains the original HOME value but mounts an empty artifact directory there.

Do not call models until the seven-case endpoint bundle and evaluator amendment
are frozen and the common task/API surface is audited. Actual generated-program
headroom remains unknown; this admission decision is independent of agent and
treatment outcomes.

The planned next screen compares N (common task/API only), B (domain
background), and M (method evidence with applicability conditions). Cases,
materials, request budget, feedback, support rule, and operational loss must
be frozen together before calls. No efficacy, broad independent-task
confirmation, or manuscript main-result claim follows from this gate.
