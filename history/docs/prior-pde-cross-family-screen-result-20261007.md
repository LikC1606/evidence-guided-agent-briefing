# PDE prior screen: recovery, quality, and implementation dependence

The frozen screen completed all 56 requests across seven cases and four PDE
families. Method material (M) improved planned-request operational loss over
no optional material (N), but this difference was dominated by discordant
validity. The strongest recovery is explained locally by one linear-algebra
backend setting. The screen does not establish a general numerical-method or
EGAB advantage.

## Contract and provenance

- Protocol: `docs/prior-pde-cross-family-screen-protocol.md`.
- Search: `artifacts/pde-prior-cross-family-screen-20261007/`.
- Frozen identity: `sha256:b840eb884f9b4211969d08005c7f7a7be3ecc80c809eb5364aecaaa0e921a47e`.
- Endpoint: search root's `endpoint_analysis/analysis.json` and `observations.json`.
- Independent accounting: `artifacts/pde-prior-cross-family-audit-20261007/`.
- Execution traces: `artifacts/pde-prior-stokes-trace-20261007/`.
- Backend interventions: `artifacts/pde-prior-stokes-backend-probe-20261007/`.

Fourteen initial N requests precede 42 N/B/M revision requests. Each revision
block shares the initial source and public execution feedback. All arms receive
the same complete DOLFINx guide. B adds general background; M adds B and a
researcher-authored, public-source-grounded family method card. The model is
the service alias `deepseek-flash`, temperature 0.6, with streaming, 32768
tokens, one attempt, and no response repair. The isolated execution and
fixed-reference support rules are unchanged. No gold error was fed back;
scoring opened after all 56 requests finished. The accounting audit verifies
893 completed artifacts, all 56 cells, request/response hashes, shared initial
state, and the exact branch prompts. All responses report the requested alias;
an immutable underlying model version is unavailable.

**Registration ambiguity:** the protocol's opening calls common-valid quality
primary; its analysis section calls planned-request loss primary. Both were
specified before requests and are reported. The endpoint hierarchy is
ambiguous, so this is a descriptive screen rather than clean confirmation.

## Endpoint accounting

For a valid program, operational loss is `min(relative_L2, 1)`; for an invalid
program it is 1. This cost is not an imputed numerical score for missing code.
All 14 revision blocks remain in each contrast. Repeated draws and related
cases do not support population confidence intervals or significance tests.

| Arm | Valid / planned | Mean operational loss | Reported prompt tokens | Reported completion tokens |
| --- | ---: | ---: | ---: | ---: |
| Initial N | 9/14 | 0.357302 | 126872 | 149725 |
| Revision N | 10/14 | 0.285791 | 147734 | 169403 |
| Revision B | 10/14 | 0.285738 | 148756 | 175740 |
| Revision M | 11/14 | 0.214346 | 150448 | 136937 |

Reported usage is present for 56/56 requests: 1,205,615 total tokens. M uses
fewer completion tokens in this finite screen, while execution time among
launched M programs averages 4.84 seconds versus 3.40 for N. These quantities
have different validity denominators and do not establish a general cost saving.

| Comparison | Case-equal planned loss difference | Family-equal difference | Status |
| --- | ---: | ---: | --- |
| M-N | -0.071445178 | -0.125014450 | Specified endpoints; primary hierarchy ambiguous |
| B-N | -0.000053724 | -0.000047008 | Specified secondary contrast |
| M-B | -0.071391454 | -0.124967442 | Exploratory incremental-material contrast |

| Case | N valid / 2 | M valid / 2 | M-N planned loss | Common-valid M-N raw relative-L2 difference |
| --- | ---: | ---: | ---: | ---: |
| `convdiff_high_pe` | 2 | 2 | +9.91e-13 | +9.91e-13 |
| `convdiff_low_pe` | 2 | 1 | +0.500000439 | +1.52e-6 |
| `heat_basic` | 1 | 2 | -0.500117427 | -2.46e-4 |
| `heat_high_freq` | 1 | 1 | -9.34e-8 | -1.87e-7 |
| `poisson_high_contrast_no_exact` | 2 | 2 | +1.88e-7 | +1.88e-7 |
| `poisson_variable_kappa` | 2 | 2 | 0 | 0 |
| `stokes_basic` | 0 | 1 | -0.499999354 | Undefined |

M/N have nine both-valid blocks, two M-only blocks, one N-only block, and two
neither-valid blocks. Their contributions to the all-block loss difference are
respectively -0.000017459, -0.142856245, +0.071428526, and 0. Common-valid
quality has nine paired draws across six cases, with a case-equal raw relative-L2
difference of -0.000040769. This selected quality endpoint is distinct from
the operational loss and is largely driven by one basic-heat draw.

The shortcut-resistant high-contrast case supplies no M-N gain. M and N have
identical errors in the variable-coefficient case. In exploratory M-B
comparison, the nine both-valid blocks contribute +0.000036884 to the
all-block loss, opposing M's aggregate operational advantage. Method material
therefore does not uniformly beat general background among delivered programs.

## Stokes: trace and single-field intervention

The valid M Stokes revision has original relative-L2 error 1.292116586e-6.
Its N counterpart returns all NaN values. The decision note suggests sampling
as the likely failure location, but unchanged-source instrumented replay shows
that all 10000 points are located in both programs. The divergence starts in
linear algebra, before sampling:

| Program | Factor backend | KSP reason | Finite solution-vector entries | Returned field |
| --- | --- | ---: | ---: | --- |
| Original N replay | PETSc default | -11 (`DIVERGED_PCSETUP_FAILED`) | 0/37507 | All NaN |
| Original M replay | MUMPS | 4 (`CONVERGED_ITS`) | 37507/37507 | Nonzero, finite; exactly original M |
| N with only MUMPS option added | MUMPS | 4 | 37507/37507 | Exactly original M, point for point |
| M with only MUMPS option removed | PETSc default | -11 | 0/37507 | All zero after program fallback |

The interventions change only `pc_factor_mat_solver_type` in the program AST.
They are post-hoc operator diagnostics with zero new model calls, not new agent
proposals or prospective deterministic baselines. No reference scoring is used
and original endpoint records are preserved. The N intervention establishes
local sufficiency of the backend option for recovery. The M intervention
reverses numerical convergence while preserving apparent finite-output validity
through its zero fallback. The screen's independent numerical endpoint would
still distinguish such a zero field from the target.

This gives a precise implementation boundary: a deterministic environment
configuration can reproduce this particular recovered solution. It does not
prove that the method card taught that option. The card does not mention MUMPS,
and M/N revisions differ in more than that option. The trace also shows why
an unexecuted decision note cannot establish the failure mechanism.

## What the material did not realize

Static inspection of the eleven delivered M programs finds one explicit
`getConvergedReason` call. Their refinement/time-step comparisons are described
in check plans but absent from the reviewed solver paths; a single finer
discretization is not an executed coarse/refined comparison. Static call
counts are not execution traces. One M high-contrast program is AST-identical
to its initial program. All original finite predictions are nonzero; zero
fallbacks exist in source but should not be assumed to have executed.

N has two length-terminated no-answer revisions and two runtime/output failures.
B has two length-terminated no-answer revisions and two outer-fenced responses.
M has two outer-fenced responses and one explanation-plus-fence response. The
four pure outer-fenced responses contain schema-valid Python proposals under
post-hoc format inspection, but none was extracted or run. They remain original
failures. Consequently, delivery-envelope differences complicate material-value
interpretation even though all arms use the same parser.

The evidence favors a narrower next hypothesis: useful material may need a
public failure signal, an applicable repair, and a check of the repaired
computation. Generic numerical advice and textual check plans alone do not
establish this chain. Testing it requires a prospectively matched executable-
check intervention and a same-information deterministic repair control on
unused cases. The present local program probes do not close that gap.
