# Failure-conditioned PDE prior mechanism probe

**Version:** v0.1, development mechanism study

This probe tests a narrower claim than the cross-family PDE screen: whether a
prior that binds a visible failure signature to a reversible repair and an
independent check is more useful during recovery than descriptive background.
It is conditional on five natural failed initial states already recorded in the
2026-10-07 PDE screen. It is not an independent-task replication and cannot be
pooled with that screen as a new estimate of general efficacy.

## Frozen recovery states

The initial program, public execution feedback, task view, API guide, runtime,
and evaluator are copied byte-for-byte from
`artifacts/pde-prior-cross-family-screen-20261007/` before new requests. The
five states are:

| Case | Public failure signature | Intended decision uncertainty |
|---|---|---|
| `convdiff_low_pe`, draw 0 | `dirichletbc` incompatible-argument error | current DOLFINx boundary-condition constructor |
| `heat_high_freq`, draw 0 | scalar `Constant.value[0]` index error | scalar versus vector API assignment |
| `poisson_variable_kappa`, draw 1 | point-collision array type/contiguity error | public-grid sampling representation |
| `stokes_basic`, draw 0 | output shape is correct but all 10,000 values are non-finite | solver/output verification and sampling coverage |
| `stokes_basic`, draw 1 | output shape is correct but all 10,000 values are non-finite | solver/output verification and sampling coverage |

These states were selected by the pre-existing public failure record, before
the new prior texts or new responses. Selection is therefore conditional and
developmental; it does not estimate failure prevalence.

## Arms and estimand

Each state receives one revision request in four arms, with the exact same
initial source and feedback:

- **N:** no optional prior;
- **D:** equal-length general finite-element background;
- **A:** failure-conditioned action card containing `if visible signature →
  repair → public check`, while preserving the legal solver space;
- **S:** an actionable high-Péclet transport card from a different PDE regime,
  used as a stale/mismatched prior control.

There are 20 planned requests. The primary endpoint is recovery delivery over
the planned denominator. Secondary endpoints are fixed-support validity,
relative-L2 error, action/check realization, runtime, and reported token use.
The main contrast is A−N; D−N tests descriptive background and S−N tests
mismatched action pressure. A missing or invalid field is not assigned a
numerical score. No request is retried, repaired, or selected using the hidden
reference.

The A card is frozen before requests and does not contain reference values,
accuracy thresholds, evaluator code, or a target field. It only maps public
failure observations to supported API repairs and requires a finite-output and
convergence check. The S card is held fixed across all five states and describes
SUPG/Péclet reasoning, which is applicable to convection-diffusion but stale for
the heat, Poisson, and Stokes states.

## Local headroom gate

Before opening the endpoint or calling the model, an operator-written patch is
run once for each state through the same isolated wrapper. The patch only tests
that the recorded failures have a reachable finite solution; its output is a
headroom diagnostic, not an agent arm. If the explicit API repairs do not recover
the three API-error states, the new model cohort is stopped. Stokes patches are
retained as a separate output-coverage diagnostic because their failure is a
sampling/solver interaction rather than a single constructor typo.

## Claim boundary

The result can support only a conditional observation about recovery from these
five recorded states under the frozen DOLFINx service and model. It cannot show
that actionable priors improve fresh PDE solving, generalize across PDE families,
or constitute an EGAB system advantage. Any positive A−N result must be reported
alongside the deterministic headroom, stale-card harm, delivery failures, and
the prior cross-family screen.
