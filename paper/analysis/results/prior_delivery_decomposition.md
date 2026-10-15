# Paired output accounting

Post-hoc analysis of two completed cohorts. No new calls, repairs, extraction changes or rescoring. Cohorts are kept separate; denominators are generations on reused identities.

For each matched separate-call pair, the current-correct count difference equals the numerical contribution plus the invalid-output contribution plus the transport-unknown contribution. These are outcome-category contributions, not causal mechanisms or within-run transitions. No complete-case subset is used.

| Cohort | Model | Seed | Contrast | Baseline current | Intervention current | Numerical wins/losses | Invalid wins/losses | Net / 24 | Length assignments |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| components | deepseek | correct | added_report | 24 | 24 | 0/0 | 0/0 | 0 | [0,0] |
| components | deepseek | correct | acceptance | 24 | 24 | 0/0 | 0/0 | 0 | [0,0] |
| components | deepseek | correct | acceptance_vs_source | 24 | 24 | 0/0 | 0/0 | 0 | [0,0] |
| components | deepseek | correct | scope | 24 | 24 | 0/0 | 0/0 | 0 | [0,0] |
| components | deepseek | inverse | added_report | 22 | 17 | 2/7 | 0/0 | -5 | [-5,-5] |
| components | deepseek | inverse | acceptance | 17 | 21 | 4/0 | 0/0 | 4 | [4,4] |
| components | deepseek | inverse | acceptance_vs_source | 22 | 21 | 2/3 | 0/0 | -1 | [-1,-1] |
| components | deepseek | inverse | scope | 17 | 19 | 5/3 | 0/0 | 2 | [2,2] |
| components | glm-flash | correct | added_report | 23 | 24 | 0/0 | 1/0 | 1 | [1,1] |
| components | glm-flash | correct | acceptance | 24 | 23 | 0/0 | 0/1 | -1 | [-1,0] |
| components | glm-flash | correct | acceptance_vs_source | 23 | 23 | 0/0 | 1/1 | 0 | [0,1] |
| components | glm-flash | correct | scope | 24 | 24 | 0/0 | 0/0 | 0 | [0,0] |
| components | glm-flash | inverse | added_report | 21 | 0 | 0/19 | 0/2 | -21 | [-22,-18] |
| components | glm-flash | inverse | acceptance | 0 | 12 | 10/0 | 2/0 | 12 | [9,20] |
| components | glm-flash | inverse | acceptance_vs_source | 21 | 12 | 1/3 | 0/7 | -9 | [-10,-1] |
| components | glm-flash | inverse | scope | 0 | 2 | 2/0 | 0/0 | 2 | [-1,8] |
| destinations | deepseek | inverse | added_report | 22 | 18 | 1/5 | 0/0 | -4 | [-4,-4] |
| destinations | deepseek | inverse | acceptance | 18 | 20 | 3/1 | 0/0 | 2 | [2,2] |
| destinations | deepseek | inverse | acceptance_vs_source | 22 | 20 | 1/3 | 0/0 | -2 | [-2,-2] |
| destinations | deepseek | single | added_report | 23 | 24 | 0/0 | 1/0 | 1 | [1,1] |
| destinations | deepseek | single | acceptance | 24 | 23 | 0/1 | 0/0 | -1 | [-1,-1] |
| destinations | deepseek | single | acceptance_vs_source | 23 | 23 | 0/1 | 1/0 | 0 | [0,0] |
| destinations | glm-flash | inverse | added_report | 24 | 0 | 0/21 | 0/3 | -24 | [-24,-21] |
| destinations | glm-flash | inverse | acceptance | 0 | 18 | 15/0 | 3/0 | 18 | [15,21] |
| destinations | glm-flash | inverse | acceptance_vs_source | 24 | 18 | 0/3 | 0/3 | -6 | [-6,-3] |
| destinations | glm-flash | single | added_report | 15 | 1 | 0/3 | 0/11 | -14 | [-23,5] |
| destinations | glm-flash | single | acceptance | 1 | 15 | 3/0 | 11/0 | 14 | [-5,23] |
| destinations | glm-flash | single | acceptance_vs_source | 15 | 15 | 0/0 | 4/4 | 0 | [-9,9] |

Primary and strict scores, pooled and per-draw contrasts are provided in the JSON and CSV. Strict outcomes use the already frozen strict classification; they are interface diagnostics, not a second efficacy estimate.

Length assignments change only invalid length endpoints; all other classifications are held fixed. They are neither confidence intervals nor larger-budget outcomes. A positive numerical contribution does not identify numerical reasoning as the cause. Invalid-to-current differences indicate changed delivered outputs, not latent model ability. Matching does not share API randomness. Candidate states bundle code, correction burden, report observations and status.
