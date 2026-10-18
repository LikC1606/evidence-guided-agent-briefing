# Local method-transfer consequences

Extracted from the existing audited outputs without rerunning programs. These are method consequences, not agent or prior effectiveness results.

| Pair | Source succeeds in inapplicable regime | Fallback succeeds | Quantified consequence |
|---|---:|---:|---|
| matrix_rank | 0/3 | 3/3 | 1 execution failures; median finite max coefficient error 0.735774 against 1e-6 tolerance |
| matrix_condition | 0/3 | 3/3 | 0 execution failures; median finite max coefficient error 0.0148977 against 1e-6 tolerance |
| unit_mean | 0/3 | 3/3 | median row/unit SE ratio 0.4695; this is estimator disagreement, not coverage |
| unit_slope | 0/3 | 3/3 | median row/unit SE ratio 1.4839; this is estimator disagreement, not coverage |
| new_unit_validation | 0/3 | 3/3 | source MSE arithmetic correct 3/3, source partition admissible 0/3; deployment risk unmeasured |
| future_validation | 0/3 | 3/3 | source MSE arithmetic correct 3/3, source partition admissible 0/3; deployment risk unmeasured |

The rank-deficient objective requires minimum norm, not only a low residual. The uncertainty targets hold the estimate fixed while changing the mandated independent-unit uncertainty calculation. Validation can return arithmetically correct MSE for an inadmissible partition; compliance does not prove improved future prediction.

The six development pairs remain synthetic, the injected candidate errors simple, and the fallback already available in every arm. A ceiling in no-source context would narrow the hypothesis rather than establish prior benefit.
