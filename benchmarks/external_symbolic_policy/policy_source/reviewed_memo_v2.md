# Reviewed Memo v2

## Task objective

- Select a compact, valid strategy for each anonymous formula using only public train data, public validation data, and prior public feedback; maximize best-so-far solved-count AUC without changing the frozen evaluator or budget.

## Recommended route candidates

- E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021: First diagnose each formula from public data, then assign the narrowest plausible polynomial, product, ratio, rational, trigonometric, separable, exp_log, or ode_polynomial family; use public validation rather than training fit to choose among plausible structures.
- E_SINDY_2016: For low-order additive or dynamical patterns, start with polynomial or ode_polynomial, identity transforms, fitted constants, and a small term budget; use product only when interactions are visibly necessary.
- E_AIF_2019: For multiplicative or quotient structure, compare product and ratio before broader rational search; use rational only when shifted-denominator behavior is supported by public validation.
- E_AIF_2019: For periodic, composed, or factorized residual structure, compare trigonometric, separable, and exp_log routes, preferring the narrowest family whose public validation error improves.
- E_SRBENCH_2021: After round-one public validation feedback, retain improving assignments, pivot non-improving formulas to the next structurally distinct family, and avoid making a universal-family assumption across diverse formulas.

## Route evidence

- E_AIF_2019 supports looking for symmetry, separability, compositionality, and related simplifying structure before broad symbolic search.
- E_SINDY_2016 supports sparse selection from a bounded candidate library for parsimonious low-order dynamics.
- E_SRBENCH_2021 supports evaluating symbolic methods across diverse problem regimes with both error and complexity in view rather than assuming one method dominates.
- E_AIF_2019 and E_SINDY_2016 support the general principle of matching a structured candidate library to observable function structure; the mapping to the frozen executor families is an engineering operationalization for this task.

## Metric evidence

- E_SRBENCH_2021 evaluates predictive quality together with model complexity; here the frozen private solved rule and best-so-far solved-count AUC instantiate that joint concern.
- Public validation NMSE is diagnostic feedback only; hidden solved status remains private and must not be inferred from training fit.

## Baseline evidence

- The fixed three-term low-order polynomial starter is a generic anchor, not evidence that polynomial is universally preferred.
- Compare every route under the same term, complexity, round, and public-data contract.

## Failure-mode evidence

- E_AIF_2019: A broad search can waste budget when exploitable structure has not been diagnosed; prefer a narrow structural hypothesis first.
- E_SINDY_2016: An overbroad or poorly matched candidate library can obscure a sparse governing model; keep selected terms small and interpretable.
- E_SRBENCH_2021: Performance differs across problem regimes, so a family that succeeds on some formulas should not be copied to all formulas.
- A low training error with weak public validation indicates extrapolation or structural mismatch; pivot the affected formula rather than increasing every formula's search scope.
- Invalid or non-finite expressions indicate a domain-sensitive feature mismatch; move to a safer family or remove the risky transform on the next round.

## Open risks and uncertainties

- The papers motivate structural diagnostics and sparse libraries but do not prove that any frozen executor family will solve a particular anonymous formula.
- Public validation can still favor a spurious approximation under domain shift; preserve narrow alternatives and use round-to-round feedback conservatively.

## Claim-boundary evidence

- E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021 support route design principles, not endpoint superiority for EGAB.
- No source establishes that the verified policy arm will outperform evidence-matched prose on this benchmark; only the predeclared comparable experiment can establish an endpoint effect.
- Do not infer selected formula identities, true expressions, private calibration outcomes, or hidden labels from this evidence package.
