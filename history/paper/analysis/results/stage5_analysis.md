# Stage-5 prospective placement diagnostic

Execution records: 80/80; observed generations: 80; transport unknown: 0; 8 reused tasks; 8 perturbation families. One generation per cell, two models, fixed 4096-token ceiling, no feedback. Exact prompts and the protocol were frozen locally before generation. Tasks were sampled without consulting Stage-4 outcomes, but the intervention was motivated by those outcomes.

Before/after pairs move the identical advisory block across the final solution boundary. The local delimiter context and recency change together. Matched/wrong-library bodies differ in content and length. No effects of changing the budget, semantic relevance alone, or trajectory recovery are identified.

| Model | Arm | Original success / observed | Unknown | XML | Normalized success | Syntax | Length / empty | Known prompt / completion tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | base | 6/8 | 0 | 0 | 6 | 0 | 0/0 | 3277/649 |
| deepseek | matched_after | 2/8 | 0 | 4 | 5 | 4 | 0/0 | 4697/739 |
| deepseek | matched_before | 6/8 | 0 | 0 | 6 | 0 | 0/0 | 4697/455 |
| deepseek | mismatched_after | 4/8 | 0 | 2 | 5 | 2 | 0/0 | 4697/800 |
| deepseek | mismatched_before | 4/8 | 0 | 2 | 6 | 3 | 0/0 | 4697/598 |
| glm-flash | base | 4/8 | 0 | 0 | 4 | 0 | 3/3 | 3393/15949 |
| glm-flash | matched_after | 5/8 | 0 | 0 | 5 | 0 | 1/1 | 4781/11404 |
| glm-flash | matched_before | 6/8 | 0 | 0 | 6 | 0 | 2/2 | 4781/12720 |
| glm-flash | mismatched_after | 6/8 | 0 | 0 | 6 | 0 | 2/2 | 4781/15325 |
| glm-flash | mismatched_before | 6/8 | 0 | 0 | 6 | 0 | 2/2 | 4781/15238 |

Normalized scores remove only complete outer XML wrappers from the same candidate. Empty length outputs remain observed failures. Unknown means transport failure, not an incorrect answer. Known tokens include returned requests; they are not billed costs. Requests without observed usage: 0.

| Model | Contrast (left minus right) | Metric | Observed pairs | Wins / losses / ties | Difference | Full-cohort missingness bounds | Exact paired p |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | matched_placement | xml | 8 | 0/4/4 | -0.500 | [-0.500, -0.500] | 0.1250 |
| deepseek | matched_placement | original | 8 | 4/0/4 | +0.500 | [+0.500, +0.500] | 0.1250 |
| deepseek | matched_placement | normalized | 8 | 2/1/5 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | matched_placement | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_placement | xml | 8 | 2/2/4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_placement | original | 8 | 2/2/4 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_placement | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| deepseek | mismatched_placement | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_before_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_before_vs_base | original | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_before_vs_base | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_before_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_before_vs_base | xml | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | mismatched_before_vs_base | original | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | mismatched_before_vs_base | normalized | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | mismatched_before_vs_base | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_before | xml | 8 | 0/2/6 | -0.250 | [-0.250, -0.250] | 0.5000 |
| deepseek | matched_vs_mismatched_before | original | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| deepseek | matched_vs_mismatched_before | normalized | 8 | 1/1/6 | +0.000 | [+0.000, +0.000] | 1.0000 |
| deepseek | matched_vs_mismatched_before | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_placement | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_placement | original | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_placement | normalized | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | matched_placement | length | 8 | 1/0/7 | +0.125 | [+0.125, +0.125] | 1.0000 |
| glm-flash | mismatched_placement | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_placement | original | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_placement | normalized | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_placement | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_before_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_before_vs_base | original | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | matched_before_vs_base | normalized | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | matched_before_vs_base | length | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | mismatched_before_vs_base | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | mismatched_before_vs_base | original | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | mismatched_before_vs_base | normalized | 8 | 2/0/6 | +0.250 | [+0.250, +0.250] | 0.5000 |
| glm-flash | mismatched_before_vs_base | length | 8 | 0/1/7 | -0.125 | [-0.125, -0.125] | 1.0000 |
| glm-flash | matched_vs_mismatched_before | xml | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_before | original | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_before | normalized | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |
| glm-flash | matched_vs_mismatched_before | length | 8 | 0/0/8 | +0.000 | [+0.000, +0.000] | 1.0000 |

Primary contrasts are the two placement contrasts for XML occurrence and original correctness. Positive correctness differences favor before placement; negative XML differences mean fewer wrappers. All other contrasts are secondary. Exact paired tests are two-sided, exploratory and unadjusted. Missingness bounds are not confidence intervals. A nonsignificant contrast is not evidence of equivalence. One sample per cell and eight reused tasks limit both precision and generalization; no pooling with earlier stages.
