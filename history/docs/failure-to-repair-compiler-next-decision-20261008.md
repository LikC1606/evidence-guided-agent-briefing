# Next decision from the frozen prospective probe

The existing 24-request Stokes factorial is the closest available prospective
test of the repair-operator hypothesis. It compares no prior (`N`), an
executable backend action (`B`), diagnosis without the action (`D`), and a
complete action plus applicability and acceptance checks (`R`). The campaign is
already complete; this note changes no denominator and makes no new requests.

## Observed result

| Arm | Validated recovery | Planned | Length termination |
|---|---:|---:|---:|
| N | 0 | 6 | 5 |
| B | 6 | 6 | 0 |
| D | 0 | 6 | 6 |
| R | 5 | 6 | 1 |

The action card is operationally sufficient on this single Stokes task. The
complete operator nearly matches it but loses one request to output truncation.
The diagnosis-only card does not provide a usable repair under the fixed token
budget. This supports a narrow claim: once the failure signature is known, an
executable, environment-bound edit is more useful than an unresolved causal
description.

It does not yet support the stronger claim that the full compiler is better than
an action hint. In this cohort, `B` is the best arm on validated recovery, and
`R` adds contract and abstention content at a measurable verbosity cost. The
scientific value of `R` therefore lies in safety and mismatch behavior, which
the current matched Stokes state does not identify.

## Revised contribution

The paper should present the work as a **failure-evidence and repair-contract
evaluation framework**, with a demonstrated local repair and a prospective
single-task probe. The central empirical claim is:

> A prior becomes operationally useful when it binds an observed failure
> signature to a legal minimal edit; however, the same prior must be evaluated
> with independent provenance checks and mismatch/over-edit endpoints because
> output-only success can be false recovery and actionable hints can damage
> already-valid candidates.

This is a defensible systems or empirical-methods contribution at modest venue
tiers. It should not claim general agent improvement, cross-task transfer, or a
verified compiler advantage until a mismatch cohort is run.

## Highest-value next experiment

Use the existing frozen task machinery to add only two states per failure family:

1. **matched**: the signature and environment satisfy the operator gate;
2. **mismatched**: the same edit is unavailable or the signature is absent.

Compare `N`, `RAW` (signature plus edit), and `COMPILED` (signature, gate, edit,
acceptance, fallback, abstention). Give every arm the same runner-side checks.
Primary endpoints are contract completeness, correct abstention on mismatches,
and harmful edits on initially valid candidates. Validated numerical recovery is
secondary. Stop expanding if `COMPILED` does not improve mismatch abstention
without increasing harmful edits.

The current code and artifacts already provide the required ingredients:

- `artifacts/pde-stokes-prior-factorial-20261008/analysis.json`
- `artifacts/pde-failure-conditioned-prior-20261008/backend_intervention.json`
- `artifacts/failure-to-repair-compiler-audit-20261008/repair_operator_ledger.json`
