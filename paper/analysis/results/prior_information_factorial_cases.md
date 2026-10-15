# Operational interpretation cases

Post-hoc diagnostics of six DeepSeek mapping-only failures. Formula-containing both candidates passed the corresponding cells, but were independent generations. Matching an error formula is evidence about emitted code and outputs, not a causal mediation result.

| Cell | Output fingerprint | Branch cases matching fingerprint | Correct hidden cases |
|---|---|---:|---:|
| main:weighted_spread:0:deepseek:mapping_only | Q/(1-W2/W^2), missing a W normalization | 4/4 | 4/8 |
| main:weighted_spread:1:deepseek:mapping_only | Q/(N-1), using observation count as the case-weight denominator | 4/4 | 4/8 |
| main:importance_expectation:0:deepseek:mapping_only | self-normalized weighted mean in the normalized-density-ratio branch | 4/4 | 4/8 |
| main:importance_expectation:1:deepseek:mapping_only | raw weighted sum without division by N in the normalized-density-ratio branch | 4/4 | 4/8 |
| main:group_se:0:deepseek:mapping_only | standard error of the unweighted group-mean average instead of the observation mean | 4/4 | 7/8 |
| main:group_se:1:deepseek:mapping_only | runtime TypeError: len() called on an integer group size | 4/4 | 4/8 |

The mapping-only names are not full numerical contracts: fixed case weights do not state a denominator, normalized density ratios can be confused with normalized sample weights, and cluster independence does not specify every aggregation/correction detail. Formula definitions resolve these details together with adding calculation instructions. Their observed value cannot be attributed exclusively to novel method knowledge.

GLM mapping-only failures were both group_se empty length terminations. Both passed those two cells, so its incremental formula contrast is output availability under the frozen budget, with no incorrect emitted calculation to diagnose.

Formula-only DeepSeek had 7/12 correct mappings and 11/12 target-compatible candidates, including two independently generated correct group_se candidates under identical prompts but opposite scoring conventions. This does not contradict the 1/2 bound on average expected success under an identical generation distribution; finite draws can exceed it. Paired empirical success alone cannot establish acquisition of unavailable mapping information.
