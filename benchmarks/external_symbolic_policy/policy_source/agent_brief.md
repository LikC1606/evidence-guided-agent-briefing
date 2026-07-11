# Agent Brief

This brief is compiled from the reviewed memo and task context. It is an execution guide, not a literature survey.
Machine-readable route policy: `policy_ir.json`.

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

- E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021: First diagnose each formula from public data, then assign the narrowest plausible polynomial, product, ratio, rational, trigonometric, separable, exp_log, or ode_polynomial family; use public validation rather than training fit to choose among plausible structures.
  - Supporting evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
  - Metric/success guard: best-so-far hidden solved-count AUC under frozen public-validation feedback; A problem is solved only when private NMSE is at most 1e-6 and expression complexity is at most 120.
  - Context fit: anonymous external symbolic discovery; non-LM symbolic regression and low-order dynamical-system discovery
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
  - Claim boundary: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.

## Evidence-to-context fit

- Evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
- E_AIF_2019 supports looking for symmetry, separability, compositionality, and related simplifying structure before broad symbolic search.
- E_SINDY_2016 supports sparse selection from a bounded candidate library for parsimonious low-order dynamics.
- E_SRBENCH_2021 supports evaluating symbolic methods across diverse problem regimes with both error and complexity in view rather than assuming one method dominates.
- E_AIF_2019 and E_SINDY_2016 support the general principle of matching a structured candidate library to observable function structure; the mapping to the frozen executor families is an engineering operationalization for this task.

## Allowed alternatives

- E_SINDY_2016: For low-order additive or dynamical patterns, start with polynomial or ode_polynomial, identity transforms, fitted constants, and a small term budget; use product only when interactions are visibly necessary.
  - Supporting evidence IDs: E_SINDY_2016
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
  - Metric/success guard: best-so-far hidden solved-count AUC under frozen public-validation feedback; A problem is solved only when private NMSE is at most 1e-6 and expression complexity is at most 120.
  - Context fit: anonymous external symbolic discovery; non-LM symbolic regression and low-order dynamical-system discovery
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
  - Claim boundary: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.
- E_AIF_2019: For multiplicative or quotient structure, compare product and ratio before broader rational search; use rational only when shifted-denominator behavior is supported by public validation.
  - Supporting evidence IDs: E_AIF_2019
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
  - Metric/success guard: best-so-far hidden solved-count AUC under frozen public-validation feedback; A problem is solved only when private NMSE is at most 1e-6 and expression complexity is at most 120.
  - Context fit: anonymous external symbolic discovery; non-LM symbolic regression and low-order dynamical-system discovery
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
  - Claim boundary: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.
- E_AIF_2019: For periodic, composed, or factorized residual structure, compare trigonometric, separable, and exp_log routes, preferring the narrowest family whose public validation error improves.
  - Supporting evidence IDs: E_AIF_2019
  - Allowed edit surface: strategy.json
  - Do not edit: public data, private data, executor, scorer, arm artifacts, run budget
  - Metric/success guard: best-so-far hidden solved-count AUC under frozen public-validation feedback; A problem is solved only when private NMSE is at most 1e-6 and expression complexity is at most 120.
  - Context fit: anonymous external symbolic discovery; non-LM symbolic regression and low-order dynamical-system discovery
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
  - Claim boundary: E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.

## Metric and baseline contract

- E_SRBENCH_2021 evaluates predictive quality together with model complexity; here the frozen private solved rule and best-so-far solved-count AUC instantiate that joint concern.
- Public validation NMSE is diagnostic feedback only; hidden solved status remains private and must not be inferred from training fit.
- The fixed three-term low-order polynomial starter is a generic anchor, not evidence that polynomial is universally preferred.
- Compare every route under the same term, complexity, round, and public-data contract.

## Known failure modes and risk controls

- E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
- E_SINDY_2016: An overbroad or poorly matched candidate library can obscure a sparse governing model; keep selected terms small and interpretable.
- E_SRBENCH_2021: Performance differs across problem regimes, so a family that succeeds on some formulas should not be copied to all formulas.
- A low training error with weak public validation indicates extrapolation or structural mismatch; pivot the affected formula rather than increasing every formula's search scope.
- Invalid or non-finite expressions indicate a domain-sensitive feature mismatch; move to a safer family or remove the risky transform on the next round.
- The papers motivate structural diagnostics and sparse libraries but do not prove that any frozen executor family will solve a particular anonymous formula.
- Public validation can still favor a spurious approximation under domain shift; preserve narrow alternatives and use round-to-round feedback conservatively.

## Claim restrictions

- Evidence IDs: E_AIF_2019, E_SINDY_2016, E_SRBENCH_2021
- E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.
- No source establishes that the verified policy arm will outperform evidence-matched prose on this benchmark; only the predeclared comparable experiment can establish an endpoint effect.
- Do not infer selected formula identities, true expressions, private calibration outcomes, or hidden labels from this evidence package.

## Round policy

- Start with the preferred route only if its assumptions match the task context and resource limits.
- Use the smallest reversible patch that tests one mechanism.
- If a candidate fails, diagnose whether to refine, repair, pivot, or abandon the route.
- Do not treat searched evidence or reviewed memo text as endpoint proof; endpoint claims require comparable downstream runs.
