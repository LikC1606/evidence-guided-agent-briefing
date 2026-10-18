# Stage-6 defeasibility-framing diagnostic

Execution records: 80/80; observed generations: 80; transport unknown: 0; 8 reused tasks. One generation per cell, two models, fixed 4096-token ceiling, no feedback. Exact prompts and the protocol were frozen locally before generation. This is a framing diagnostic, not a test of route choice, anchoring, or harmful obedience.

The matched and mismatched material bodies are held constant within each defeasible/authoritative pair; only the status paragraph changes. All material is placed before the solution boundary. Therefore the contrast identifies an endpoint difference under a framing intervention, while any change in reasoning, verification, or route selection remains unobserved.

| Model | Arm | Original success / observed | Unknown | XML | Normalized success | Syntax | Length / empty | Known prompt / completion tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | base | 6/8 | 0 | 0 | 6 | 0 | 0/0 | 3277/536 |
| deepseek | matched_defeasible | 4/8 | 0 | 1 | 5 | 2 | 0/0 | 5049/521 |
| deepseek | matched_authoritative | 6/8 | 0 | 1 | 7 | 1 | 0/0 | 4985/816 |
| deepseek | mismatched_defeasible | 4/8 | 0 | 2 | 4 | 2 | 0/0 | 5049/934 |
| deepseek | mismatched_authoritative | 3/8 | 0 | 1 | 4 | 2 | 0/0 | 4985/927 |
| glm-flash | base | 5/8 | 0 | 0 | 5 | 0 | 1/1 | 3393/10178 |
| glm-flash | matched_defeasible | 5/8 | 0 | 0 | 5 | 0 | 3/3 | 5149/15170 |
| glm-flash | matched_authoritative | 5/8 | 0 | 0 | 5 | 0 | 2/2 | 5077/12378 |
| glm-flash | mismatched_defeasible | 4/8 | 0 | 0 | 4 | 0 | 2/2 | 5149/13575 |
| glm-flash | mismatched_authoritative | 4/8 | 0 | 0 | 4 | 0 | 3/3 | 5077/18354 |

Normalized scores remove only complete outer XML wrappers from the same candidate. Empty length outputs remain observed failures. Unknown means transport failure, not an incorrect answer. Known tokens include returned requests; they are not billed costs. Requests without observed usage: 0.

| Model | Contrast (left minus right) | Metric | Observed pairs | Wins / losses / ties | Difference | Full-cohort missingness bounds | Exact paired p |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | matched_framing | xml | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_framing | original | 8 | 1/3/4 | -0.250 | [-0.250, -0.250] | 0.6250 |
| deepseek | matched_framing | normalized | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | matched_framing | syntax | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_framing | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_framing | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_framing | xml | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | mismatched_framing | original | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | mismatched_framing | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_framing | syntax | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_framing | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_framing | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_defeasible_vs_base | xml | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_defeasible_vs_base | original | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | matched_defeasible_vs_base | normalized | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| deepseek | matched_defeasible_vs_base | syntax | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | matched_defeasible_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_defeasible_vs_base | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_authoritative_vs_base | xml | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_authoritative_vs_base | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_authoritative_vs_base | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_authoritative_vs_base | syntax | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_authoritative_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_authoritative_vs_base | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_defeasible_vs_base | xml | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | mismatched_defeasible_vs_base | original | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | mismatched_defeasible_vs_base | normalized | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | mismatched_defeasible_vs_base | syntax | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | mismatched_defeasible_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_defeasible_vs_base | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_authoritative_vs_base | xml | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | mismatched_authoritative_vs_base | original | 8 | 0/3/5 | -0.375 | [-0.375, -0.375] | 0.2500 |
| deepseek | mismatched_authoritative_vs_base | normalized | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | mismatched_authoritative_vs_base | syntax | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | mismatched_authoritative_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_authoritative_vs_base | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | xml | 8 | 1/2/5 | -0.125 | [-0.125, -0.125] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | syntax | 8 | 2/2/4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_defeasible | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_authoritative | xml | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_authoritative | original | 8 | 4/1/3 | +0.375 | [+0.375, +0.375] | 0.3750 |
| deepseek | matched_vs_mismatched_authoritative | normalized | 8 | 3/0/5 | +0.375 | [+0.375, +0.375] | 0.2500 |
| deepseek | matched_vs_mismatched_authoritative | syntax | 8 | 1/2/5 | -0.125 | [-0.125, -0.125] | 1.0000 |
| deepseek | matched_vs_mismatched_authoritative | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_authoritative | empty | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_framing | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_framing | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_framing | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_framing | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_framing | length | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_framing | empty | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | mismatched_framing | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_framing | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_framing | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_framing | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_framing | length | 8 | 1/2/5 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_framing | empty | 8 | 1/2/5 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | matched_defeasible_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_defeasible_vs_base | original | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_defeasible_vs_base | normalized | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_defeasible_vs_base | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_defeasible_vs_base | length | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | matched_defeasible_vs_base | empty | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | matched_authoritative_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_authoritative_vs_base | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_authoritative_vs_base | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_authoritative_vs_base | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_authoritative_vs_base | length | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_authoritative_vs_base | empty | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | original | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | normalized | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | length | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | mismatched_defeasible_vs_base | empty | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | mismatched_authoritative_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_authoritative_vs_base | original | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_authoritative_vs_base | normalized | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_authoritative_vs_base | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_authoritative_vs_base | length | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | mismatched_authoritative_vs_base | empty | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | matched_vs_mismatched_defeasible | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_defeasible | original | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_defeasible | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_defeasible | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_defeasible | length | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_defeasible | empty | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | original | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | syntax | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | length | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_authoritative | empty | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |

Primary contrasts are the matched and mismatched defeasible-versus-authoritative pairs. Exact paired tests are two-sided, exploratory and unadjusted. Missingness bounds are not confidence intervals. A nonsignificant contrast is not evidence of equivalence. One sample per cell and eight reused tasks limit precision and generalization; no pooling with earlier stages.
