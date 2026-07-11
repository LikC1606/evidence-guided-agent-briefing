# Agent Brief

This brief is compiled from reviewed evidence and task context.
Machine-readable route policy: `policy_ir.json`.

## Decision Protocol

- **Candidate `candidate-001`:** Candidate rule grounded in reviewed evidence: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021: First diagnose each formula from public data, then assign the narrowest plausible polynomial, product, ratio, rational, trigonometric, separable, exp_log, or ode_polynomial family; use public validation rather than training fit to choose among plausible structures.
  - Evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
- **Guard `guard-001`:** Guard check grounded in reviewed evidence: E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
  - Evidence IDs: E_AIF_2019
  - On fail: `require_exception`
- **Guard `guard-002`:** Guard check grounded in reviewed evidence: E_SINDY_2016: An overbroad or poorly matched candidate library can obscure a sparse governing model; keep selected terms small and interpretable.
  - Evidence IDs: E_SINDY_2016
  - On fail: `require_exception`
- **Guard `guard-003`:** Guard check grounded in reviewed evidence: E_SRBENCH_2021: Performance differs across problem regimes, so a family that succeeds on some formulas should not be copied to all formulas.
  - Evidence IDs: E_SRBENCH_2021
  - On fail: `require_exception`
- **Guard `guard-004`:** Guard check grounded in reviewed evidence: E_SRBENCH_2021: After round-one public validation feedback, retain improving assignments, pivot non-improving formulas to the next structurally distinct family, and avoid making a universal-family assumption across diverse formulas.
  - Evidence IDs: E_SRBENCH_2021
  - On fail: `retain_incumbent`
- **Selection `select-001`:** Selection rule grounded in reviewed evidence: E_SRBENCH_2021 evaluates predictive quality together with model complexity; here the frozen private solved rule and best-so-far solved-count AUC instantiate that joint concern.
  - Evidence IDs: E_SRBENCH_2021
- **Incumbent `retain-001`:** Incumbent rule grounded in reviewed evidence: E_SRBENCH_2021: After round-one public validation feedback, retain improving assignments, pivot non-improving formulas to the next structurally distinct family, and avoid making a universal-family assumption across diverse formulas.
  - Evidence IDs: E_SRBENCH_2021
- **Pivot `pivot-001`:** Pivot rule grounded in reviewed evidence: E_SRBENCH_2021: After round-one public validation feedback, retain improving assignments, pivot non-improving formulas to the next structurally distinct family, and avoid making a universal-family assumption across diverse formulas.
  - Evidence IDs: E_SRBENCH_2021
- **Uncertainty `uncertain-001`:** Uncertainty rule grounded in reviewed evidence: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.
  - Evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021

## Task objective

- Choose bounded symbolic feature families and structures that recover compact expressions from public train and validation data and generalize to shifted unlabeled inputs.

## Task context

- `benchmark`: anonymous external symbolic discovery
- `metric`: best-so-far hidden solved-count AUC under frozen public-validation feedback
- `budget`: Not specified; preserve the downstream budget contract.
- `task_regime`: non-LM symbolic regression and low-order dynamical-system discovery
- `allowed_edits`: ["strategy.json"]
- `forbidden_edits`: ["public data", "private data", "executor", "scorer", "arm artifacts", "run budget"]
- `resource_limits`: {"maximum_expression_complexity": 120, "maximum_rounds": 4, "maximum_selected_terms": 8}
- `success_rule`: A problem is solved only when private NMSE is at most 1e-6 and expression complexity is at most 120.

## Preferred route

- `route-001`: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021: First diagnose each formula from public data, then assign the narrowest plausible polynomial, product, ratio, rational, trigonometric, separable, exp_log, or ode_polynomial family; use public validation rather than training fit to choose among plausible structures.
  - Supporting evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget

## Evidence-to-context fit

- Evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
- E_AIF_2019 supports looking for symmetry, separability, compositionality, and related simplifying structure before broad symbolic search.
- E_SINDY_2016 supports sparse selection from a bounded candidate library for parsimonious low-order dynamics.
- E_SRBENCH_2021 supports evaluating symbolic methods across diverse problem regimes with both error and complexity in view rather than assuming one method dominates.
- E_AIF_2019 and E_SINDY_2016 support the general principle of matching a structured candidate library to observable function structure; the mapping to the frozen executor families is an engineering operationalization for this task.

## Allowed alternatives

- `route-002`: E_SINDY_2016: For low-order additive or dynamical patterns, start with polynomial or ode_polynomial, identity transforms, fitted constants, and a small term budget; use product only when interactions are visibly necessary.
  - Supporting evidence IDs: E_SINDY_2016
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
- `route-003`: E_AIF_2019: For multiplicative or quotient structure, compare product and ratio before broader rational search; use rational only when shifted-denominator behavior is supported by public validation.
  - Supporting evidence IDs: E_AIF_2019
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
- `route-004`: E_AIF_2019: For periodic, composed, or factorized residual structure, compare trigonometric, separable, and exp_log routes, preferring the narrowest family whose public validation error improves.
  - Supporting evidence IDs: E_AIF_2019
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget

## Metric and baseline contract

- Apply the selection rule declared in the Decision Protocol.
- The fixed three-term low-order polynomial starter is a generic anchor, not evidence that polynomial is universally preferred.
- Compare every route under the same term, complexity, round, and public-data contract.

## Known failure modes and risk controls

- Apply the ordered guards declared in the Decision Protocol.

## Claim restrictions

- No source establishes that the verified policy arm will outperform evidence-matched prose on this benchmark; only the predeclared comparable experiment can establish an endpoint effect.
- Do not infer selected formula identities, true expressions, private calibration outcomes, or hidden labels from this evidence package.
