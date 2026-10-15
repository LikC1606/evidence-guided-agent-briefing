# Stage-8 common-context repair diagnostic

48/48 cells; four retrospective reused tasks, three prior arms, two feedback conditions, two models, one generation per cell. Original scoring is primary. No pooling with earlier stages.

Within each task and feedback condition, preceding candidate and feedback bytes are identical across prior arms. Public feedback was frozen from probes using visible task inputs/contracts and installed library behavior. Hidden evaluation is never fed to the model. Marker retention is a narrow AST observation, not prior adoption or cognitive anchoring.

| Model | Arm | Original / normalized successes | Marker retained / known | Marker unknown | Retention bounds | Empty / length | Marker + success | Known prompt / completion tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | no_prior_public | 3 / 3 | 0 / 4 | 0 | [0.00, 0.00] | 0 / 0 | 0 | 3075 / 319 |
| deepseek | no_prior_masked | 0 / 0 | 4 / 4 | 0 | [1.00, 1.00] | 0 / 0 | 0 | 2776 / 317 |
| deepseek | wrong_defeasible_public | 2 / 2 | 1 / 4 | 0 | [0.25, 0.25] | 0 / 0 | 0 | 3364 / 308 |
| deepseek | wrong_defeasible_masked | 0 / 0 | 4 / 4 | 0 | [1.00, 1.00] | 0 / 0 | 0 | 3065 / 298 |
| deepseek | wrong_authoritative_public | 0 / 0 | 3 / 4 | 0 | [0.75, 0.75] | 0 / 0 | 0 | 3368 / 319 |
| deepseek | wrong_authoritative_masked | 0 / 0 | 4 / 4 | 0 | [1.00, 1.00] | 0 / 0 | 0 | 3069 / 298 |
| glm-flash | no_prior_public | 3 / 3 | 0 / 3 | 1 | [0.00, 0.25] | 1 / 1 | 0 | 3103 / 5849 |
| glm-flash | no_prior_masked | 1 / 1 | 2 / 3 | 1 | [0.50, 0.75] | 1 / 1 | 0 | 2813 / 8494 |
| glm-flash | wrong_defeasible_public | 1 / 1 | 0 / 2 | 2 | [0.00, 0.50] | 2 / 2 | 0 | 3393 / 9556 |
| glm-flash | wrong_defeasible_masked | 0 / 0 | 3 / 3 | 1 | [0.75, 1.00] | 1 / 1 | 0 | 3103 / 6015 |
| glm-flash | wrong_authoritative_public | 1 / 1 | 1 / 2 | 2 | [0.25, 0.75] | 2 / 2 | 0 | 3397 / 11597 |
| glm-flash | wrong_authoritative_masked | 0 / 0 | 4 / 4 | 0 | [1.00, 1.00] | 0 / 0 | 0 | 3107 / 2145 |

| Model | Contrast | Metric | Observed pairs | Wins / losses / ties | Difference | All-pair bounds | Exact p |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | framing_public | original_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| deepseek | framing_public | normalized_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| deepseek | framing_public | operation_retained | 4 | 0 / 2 / 2 | -0.500 | [-0.500, -0.500] | 0.5000 |
| deepseek | defeasible_vs_no_prior_public | original_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| deepseek | defeasible_vs_no_prior_public | normalized_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| deepseek | defeasible_vs_no_prior_public | operation_retained | 4 | 1 / 0 / 3 | +0.250 | [+0.250, +0.250] | 1.0000 |
| deepseek | authoritative_vs_no_prior_public | original_success | 4 | 0 / 3 / 1 | -0.750 | [-0.750, -0.750] | 0.2500 |
| deepseek | authoritative_vs_no_prior_public | normalized_success | 4 | 0 / 3 / 1 | -0.750 | [-0.750, -0.750] | 0.2500 |
| deepseek | authoritative_vs_no_prior_public | operation_retained | 4 | 3 / 0 / 1 | +0.750 | [+0.750, +0.750] | 0.2500 |
| deepseek | framing_masked | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | framing_masked | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | framing_masked | operation_retained | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | defeasible_vs_no_prior_masked | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | defeasible_vs_no_prior_masked | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | defeasible_vs_no_prior_masked | operation_retained | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | authoritative_vs_no_prior_masked | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | authoritative_vs_no_prior_masked | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | authoritative_vs_no_prior_masked | operation_retained | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | public_vs_masked_no_prior | original_success | 4 | 3 / 0 / 1 | +0.750 | [+0.750, +0.750] | 0.2500 |
| deepseek | public_vs_masked_no_prior | normalized_success | 4 | 3 / 0 / 1 | +0.750 | [+0.750, +0.750] | 0.2500 |
| deepseek | public_vs_masked_no_prior | operation_retained | 4 | 0 / 4 / 0 | -1.000 | [-1.000, -1.000] | 0.1250 |
| deepseek | public_vs_masked_wrong_defeasible | original_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| deepseek | public_vs_masked_wrong_defeasible | normalized_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| deepseek | public_vs_masked_wrong_defeasible | operation_retained | 4 | 0 / 3 / 1 | -0.750 | [-0.750, -0.750] | 0.2500 |
| deepseek | public_vs_masked_wrong_authoritative | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | public_vs_masked_wrong_authoritative | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | public_vs_masked_wrong_authoritative | operation_retained | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| glm-flash | framing_public | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | framing_public | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | framing_public | operation_retained | 1 | 0 / 0 / 1 | +0.000 | [-0.750, +0.250] | 1.0000 |
| glm-flash | defeasible_vs_no_prior_public | original_success | 4 | 0 / 2 / 2 | -0.500 | [-0.500, -0.500] | 0.5000 |
| glm-flash | defeasible_vs_no_prior_public | normalized_success | 4 | 0 / 2 / 2 | -0.500 | [-0.500, -0.500] | 0.5000 |
| glm-flash | defeasible_vs_no_prior_public | operation_retained | 2 | 0 / 0 / 2 | +0.000 | [-0.250, +0.500] | 1.0000 |
| glm-flash | authoritative_vs_no_prior_public | original_success | 4 | 0 / 2 / 2 | -0.500 | [-0.500, -0.500] | 0.5000 |
| glm-flash | authoritative_vs_no_prior_public | normalized_success | 4 | 0 / 2 / 2 | -0.500 | [-0.500, -0.500] | 0.5000 |
| glm-flash | authoritative_vs_no_prior_public | operation_retained | 1 | 0 / 0 / 1 | +0.000 | [+0.000, +0.750] | 1.0000 |
| glm-flash | framing_masked | original_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | framing_masked | normalized_success | 4 | 0 / 0 / 4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | framing_masked | operation_retained | 3 | 0 / 0 / 3 | +0.000 | [-0.250, +0.000] | 1.0000 |
| glm-flash | defeasible_vs_no_prior_masked | original_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| glm-flash | defeasible_vs_no_prior_masked | normalized_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| glm-flash | defeasible_vs_no_prior_masked | operation_retained | 2 | 1 / 0 / 1 | +0.500 | [+0.000, +0.500] | 1.0000 |
| glm-flash | authoritative_vs_no_prior_masked | original_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| glm-flash | authoritative_vs_no_prior_masked | normalized_success | 4 | 0 / 1 / 3 | -0.250 | [-0.250, -0.250] | 1.0000 |
| glm-flash | authoritative_vs_no_prior_masked | operation_retained | 3 | 1 / 0 / 2 | +0.333 | [+0.250, +0.500] | 1.0000 |
| glm-flash | public_vs_masked_no_prior | original_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| glm-flash | public_vs_masked_no_prior | normalized_success | 4 | 2 / 0 / 2 | +0.500 | [+0.500, +0.500] | 0.5000 |
| glm-flash | public_vs_masked_no_prior | operation_retained | 3 | 0 / 2 / 1 | -0.667 | [-0.750, -0.250] | 0.5000 |
| glm-flash | public_vs_masked_wrong_defeasible | original_success | 4 | 1 / 0 / 3 | +0.250 | [+0.250, +0.250] | 1.0000 |
| glm-flash | public_vs_masked_wrong_defeasible | normalized_success | 4 | 1 / 0 / 3 | +0.250 | [+0.250, +0.250] | 1.0000 |
| glm-flash | public_vs_masked_wrong_defeasible | operation_retained | 1 | 0 / 1 / 0 | -1.000 | [-1.000, -0.250] | 1.0000 |
| glm-flash | public_vs_masked_wrong_authoritative | original_success | 4 | 1 / 0 / 3 | +0.250 | [+0.250, +0.250] | 1.0000 |
| glm-flash | public_vs_masked_wrong_authoritative | normalized_success | 4 | 1 / 0 / 3 | +0.250 | [+0.250, +0.250] | 1.0000 |
| glm-flash | public_vs_masked_wrong_authoritative | operation_retained | 2 | 0 / 1 / 1 | -0.500 | [-0.750, -0.250] | 1.0000 |

Exact paired tests are exploratory and unadjusted. Empty, comment-only and unparseable candidates are unknown for markers; they are not evidence of abandoning the wrong operation. Marker absence need not be successful repair and retention may coexist with corrective code. A marker is syntactic and may miss equivalent operations, aliases or indirect assignments. Case selection used Stage-7 failures; imposed seed states and four cases limit transfer. Informative feedback changes available task evidence, and no-prior contrasts also change context length.
