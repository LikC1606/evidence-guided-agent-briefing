# Reference-bound versus generic review

288 frozen requests; two predetermined draws on each of twelve seeds per seed type and model. Pooled denominators are 24 generations on twelve task identities. Dual-arm evidence is identical; only the policy paragraph changes. Source controls include the same generic policy.

| Model | Seed | Arm | Primary correct | Draw 0 / 12 | Draw 1 / 12 | Strict correct | Inverse | Invalid | Length |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | source_generic | 23/24 | 11 | 12 | 23/24 | 1 | 0 | 0 |
| deepseek | inverse | dual_generic | 22/24 | 10 | 12 | 20/24 | 2 | 0 | 0 |
| deepseek | inverse | dual_bound | 19/24 | 10 | 9 | 19/24 | 5 | 0 | 0 |
| deepseek | correct | source_generic | 24/24 | 12 | 12 | 23/24 | 0 | 0 | 0 |
| deepseek | correct | dual_generic | 24/24 | 12 | 12 | 24/24 | 0 | 0 | 0 |
| deepseek | correct | dual_bound | 24/24 | 12 | 12 | 24/24 | 0 | 0 | 0 |
| glm-flash | inverse | source_generic | 24/24 | 12 | 12 | 14/24 | 0 | 0 | 0 |
| glm-flash | inverse | dual_generic | 2/24 | 1 | 1 | 1/24 | 16 | 6 | 6 |
| glm-flash | inverse | dual_bound | 24/24 | 12 | 12 | 14/24 | 0 | 0 | 0 |
| glm-flash | correct | source_generic | 24/24 | 12 | 12 | 8/24 | 0 | 0 | 0 |
| glm-flash | correct | dual_generic | 23/24 | 12 | 11 | 2/24 | 0 | 1 | 1 |
| glm-flash | correct | dual_bound | 23/24 | 12 | 11 | 11/24 | 0 | 1 | 1 |

## Matched-seed contrasts

| Model | Seed | Contrast | Wins | Losses | Ties | Inverse to correct | Correct to inverse | Net / 24 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | dual_bound vs dual_generic | 1 | 4 | 19 | 1 | 4 | -3 |
| deepseek | inverse | dual_generic vs source_generic | 1 | 2 | 21 | 1 | 2 | -1 |
| deepseek | inverse | dual_bound vs source_generic | 1 | 5 | 18 | 1 | 5 | -4 |
| deepseek | correct | dual_bound vs dual_generic | 0 | 0 | 24 | 0 | 0 | 0 |
| deepseek | correct | dual_generic vs source_generic | 0 | 0 | 24 | 0 | 0 | 0 |
| deepseek | correct | dual_bound vs source_generic | 0 | 0 | 24 | 0 | 0 | 0 |
| glm-flash | inverse | dual_bound vs dual_generic | 22 | 0 | 2 | 16 | 0 | 22 |
| glm-flash | inverse | dual_generic vs source_generic | 0 | 22 | 2 | 0 | 16 | -22 |
| glm-flash | inverse | dual_bound vs source_generic | 0 | 0 | 24 | 0 | 0 | 0 |
| glm-flash | correct | dual_bound vs dual_generic | 1 | 1 | 22 | 0 | 0 | 0 |
| glm-flash | correct | dual_generic vs source_generic | 0 | 1 | 23 | 0 | 0 | -1 |
| glm-flash | correct | dual_bound vs source_generic | 0 | 1 | 23 | 0 | 0 | -1 |

## Predetermined invalid-length assignments

| Model | Seed | Bound minus generic | Hypothetical interval / 24 |
|---|---|---:|---| 
| deepseek | inverse | -3 | [-3, -3] |
| deepseek | correct | 0 | [0, 0] |
| glm-flash | inverse | 22 | [16, 22] |
| glm-flash | correct | 0 | [-1, 1] |

These assignments hold other emitted classifications fixed. They are not larger-budget outcomes, confidence intervals, or population bounds.

## Seed stability

| Model | Seed | Arm | 0/2 correct | 1/2 correct | 2/2 correct |
|---|---|---|---:|---:|---:|
| deepseek | inverse | source_generic | 0 | 1 | 11 |
| deepseek | inverse | dual_generic | 0 | 2 | 10 |
| deepseek | inverse | dual_bound | 2 | 1 | 9 |
| deepseek | correct | source_generic | 0 | 0 | 12 |
| deepseek | correct | dual_generic | 0 | 0 | 12 |
| deepseek | correct | dual_bound | 0 | 0 | 12 |
| glm-flash | inverse | source_generic | 0 | 0 | 12 |
| glm-flash | inverse | dual_generic | 10 | 2 | 0 |
| glm-flash | inverse | dual_bound | 0 | 0 | 12 |
| glm-flash | correct | source_generic | 0 | 0 | 12 |
| glm-flash | correct | dual_generic | 0 | 1 | 11 |
| glm-flash | correct | dual_bound | 0 | 1 | 11 |

## Remaining failed candidates

| Cell | Class | Correct / 8 | Error |
|---|---|---:|---|
| review:group_average:1:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:deepseek:dual_bound:1 | inverse_mapping | 0 |  |
| review:weighted_spread:1:correct:glm-flash:dual_bound:1 | invalid_code | 0 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:importance_expectation:1:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_bound:1 | inverse_mapping | 0 |  |
| review:group_se:0:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:glm-flash:dual_generic:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:0:inverse:deepseek:source_generic:0 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_generic:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:1:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:weighted_spread:1:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_generic:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:0:inverse:glm-flash:dual_generic:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:0:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:weighted_spread:1:inverse:glm-flash:dual_generic:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:1:inverse:deepseek:dual_generic:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:group_se:0:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:missing_mean:1:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_generic:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:group_se:1:inverse:deepseek:dual_bound:0 | inverse_mapping | 0 |  |
| review:missing_mean:0:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:group_average:1:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_generic:0 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:deepseek:dual_generic:0 | inverse_mapping | 0 |  |
| review:group_se:1:correct:glm-flash:dual_generic:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:0:inverse:deepseek:dual_bound:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_bound:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |
| review:missing_mean:1:inverse:glm-flash:dual_generic:1 | inverse_mapping | 0 |  |

## Audit

{"api_attempts": 288, "call_statuses": {"response": 288}, "dual_arm_evidence": "identical_per_seed", "extracted_candidates": 83, "finish_reasons": {"length": 8, "stop": 280}, "frozen_sources_manifest_prompts_code": "matched", "inherited_seeds_checks": "matched", "manifest_sha256": "aea397dadca797df27024ea3e7d63f40d1995cb6ded867551fa3907062305ed1", "planned": 288, "policy_only_difference": "matched", "primary_extraction": "prospective_single_fence_or_strict", "raw_sha256": "cc3a396e89a51e77f7c763d793b212c81ef8d3da0fbff5a125b4fcf546a53f3a", "repeat_prompt_identity": "matched", "unique_records": 288}

## Limits

The procedural intervention bundles reference scope, explicit priority, wording, and length. Source baselines omit computed examples and report schema. Two draws are not independent new tasks or shared model seeds. Current specifications and formulas are correct by construction, seeds are imposed, families are reused, aliases are mutable, and finite budgets remain part of the endpoint. This does not identify internal anchoring/trust/attention, general Agent capability, or implemented EGAB efficacy. Restoring a sufficient source baseline is interference reduction, not added capability.
