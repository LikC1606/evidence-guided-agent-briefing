# Cross-family PDE prior-material screen

**Version:** v0.1  
**Freeze rule:** all task rows, public case views, API guide, oracle fields,
support rule, materials, budgets, and analysis fields are frozen before the
first model request.  
**Purpose:** test whether applicability-aware numerical-method material changes
an executable solver revision and its independent numerical endpoint across
PDE families. This is a hardened PDEAgent-Bench-derived study, not an
unmodified official benchmark result.

## Question and estimand

For a fixed initial generated solver and identical public execution feedback,
does method material with an applicability condition (M) improve the final
fixed-reference relative-L2 endpoint over no optional material (N), and does a
generic domain background brief (B) explain the change? The primary comparison
is paired `M - N` among delivered, finite, fixed-support-valid revisions. The
planned-request endpoint also reports validity and delivery loss for all cells.
The seven cases are related benchmark instances, not seven independent
scientific discoveries; family-collapsed summaries are mandatory.

## Cases and task surface

The frozen cohort contains seven DOLFINx cases from the pinned PDEAgent-Bench
commit `0ba9853f82a78196796fa4eeaf0951eb4c000a00`:

| Family | Case | Role |
| --- | --- | --- |
| Poisson | `poisson_variable_kappa` | variable coefficient, manufactured reference |
| Poisson | `poisson_high_contrast_no_exact` | high coefficient contrast, no exact solution exposed |
| Heat | `heat_basic` | transient backward-Euler case |
| Heat | `heat_high_freq` | transient high-frequency case |
| Convection-diffusion | `convdiff_low_pe` | low-Peclet control |
| Convection-diffusion | `convdiff_high_pe` | high-Peclet stabilization case |
| Stokes | `stokes_basic` | mixed velocity-pressure case |

The agent sees the official public case view: equation type, coefficients,
source or initial terms, boundary conditions, domain, output grid, and allowed
knob descriptions. It never sees reference arrays, oracle meshes or solver
settings, calibration errors, thresholds, hidden labels, or evaluator code.
The same DOLFINx 0.10.0 API guide is supplied to every arm. The guide is
common context, not a treatment.

## Arms and material

Each case has two independent N initial draws. Each initial N program is copied
verbatim into three revision cells: N, B, and M. Each revision receives the
same initial source, the same public execution result, and the same one-request
revision budget. Invalid initial programs remain in the denominator and still
receive a branch request with an archived failure message.

- **N:** task view and common API guide only.
- **B:** N plus a fixed general finite-element background card: weak forms,
  boundary enforcement, discretization, convergence, and residual checks.
- **M:** B plus a fixed case-specific method card derived from public numerical
  method documentation. Each card states an applicability condition, a rival or
  fallback route, and a public check that can trigger a reversible update. M
  contains no reference values, hidden solver settings, or target solution.

The cards are frozen in `task_bundle/materials.json`. Their role is an
intervention on method choice and recovery, not a claim that the source papers
invented the card or that a model internally trusted it.

## Request and execution contract

Use `deepseek-flash` at `http://47.114.62.223/v1`, temperature 0.6, streaming
responses, maximum 32768 tokens, one HTTP attempt per request, no content retry,
no JSON repair, and no output expansion. The request returns one strict JSON
object containing Python source and a short decision note. Raw SSE, response
model, usage, finish reason, request hash, and response hash are archived.
Each generated program is run once with the official public wrapper in a
Bubblewrap-isolated DOLFINx 0.10.0 environment, one CPU, 300-second solver
timeout, 8-GiB address-space limit, 64-MiB per-file temporary-file limit, and
no network. Accepted prediction files are limited to 1 MB. The child sees only its case view, generated file,
runtime, and a temporary output directory; it cannot read the oracle bundle,
thresholds, API key, or parent checkout.

The public run result reports syntax/launch validity, finite output coverage,
runtime, and byte-capped stdout/stderr. The revision prompt includes those
public observations and the initial program, never the reference field,
accuracy threshold, or relative-L2 score. All numerical endpoint scoring occurs
after every initial and revision request has completed. There is no reference-
score feedback, incumbent selection, best-response selection, or generated-code
repair by the operator.

## Endpoint and validity

The primary endpoint uses the frozen oracle reference support. Every reference
finite point is required to have a finite candidate value with exactly the
prescribed shape. Relative L2 is evaluated over all required points. Candidate
NaN/Inf or missing points are invalid; reference exterior NaN, if any, is
excluded. The original upstream mask-based metric is retained only as a
diagnostic and cannot determine validity.

For each cell retain: planned request, response delivery, program validity,
finite-support validity, runtime, endpoint error, solver choices, public
feedback, token usage, and exact hashes. A failed request or invalid program
has no imputed numerical error but remains in planned denominators. Operational
loss is fixed to `min(relative_L2, 1)` for valid programs and 1 for invalid
programs; it measures value relative to a zero-field failure baseline and does
not equate an invalid artifact with an actual zero-field submission.
Common-valid quality and planned-request operational utility are reported
separately. Marginally equal delivery rates do not establish equal survivor
membership.

## Analysis fixed before requests

Primary: planned-request operational-loss `M - N`, lower is better, with
family-level means and all seven case rows. Common-valid relative-L2 `M - N`
is a descriptive artifact-quality endpoint with its distinct denominator.
Secondary: `B - N`, first-action method choice,
revision validity, fixed-support coverage, runtime, token cost, and whether the
card's named check appears in the program or revision note. No significance
test is used for the two draws per case. No population confidence interval
is computed from related cases. No case is removed
because a material wins or loses. If fewer than four cases have a common-valid
M/N pair, the artifact-quality endpoint is `INSUFFICIENT_COMMON_VALID_CASES`;
the planned loss endpoint still retains every revision request.

Manufactured problems have formula-valued boundary conditions. Formula
extrapolation into the interior can sometimes reconstruct the reference field
without a numerical solve. All prompts require an actual DOLFINx numerical
solver; an output endpoint alone does not prove that requirement. Code is
retained for a separate method audit, and no performance claim is promoted to
numerical-method selection without evidence that the computed field came from
the numerical solve. The no-exact high-contrast case is retained separately as
the strongest shortcut-resistant task; this limitation is not hidden by a
seven-case mean.

The study can support only a finite cross-family observation: applicability
material changed, preserved, or harmed solver revisions under this fixed API,
model, and seven-case cohort. It cannot support a universal prior selector,
internal-attention mechanism, or general EGAB efficacy claim.
