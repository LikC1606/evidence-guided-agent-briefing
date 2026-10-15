# Reference-salience transition and missingness sensitivity

Post-hoc analysis of stored primary classifications only. No candidate is changed or re-executed, and no model is called. The missingness interval hypothetically assigns each invalid length-terminated endpoint zero or one success while holding all emitted numerical candidates fixed. It is not a larger-budget experiment, a confidence interval, or a population effect bound.

| Model | Intervention versus baseline | Observed net / 12 | Exact inverse to correct pairs | Hypothetical length-assignment interval / 12 |
|---|---|---:|---:|---|
| deepseek | registry_before versus briefing_before | -1 | 0 | [-1, -1] |
| deepseek | registry_after versus briefing_after | 2 | 2 | [2, 2] |
| deepseek | briefing_after versus briefing_before | -4 | 0 | [-4, -4] |
| deepseek | registry_after versus registry_before | -1 | 0 | [-1, -1] |
| glm-flash | registry_before versus briefing_before | 8 | 6 | [4, 10] |
| glm-flash | registry_after versus briefing_after | 7 | 6 | [5, 10] |
| glm-flash | briefing_after versus briefing_before | -1 | 1 | [-5, 1] |
| glm-flash | registry_after versus registry_before | -2 | 0 | [-4, 1] |

## Cell transitions

### deepseek: registry_before versus briefing_before

{"correct_mapping -> correct_mapping": 11, "correct_mapping -> inverse_mapping": 1}


### deepseek: registry_after versus briefing_after

{"correct_mapping -> correct_mapping": 8, "inverse_mapping -> correct_mapping": 2, "inverse_mapping -> inverse_mapping": 2}

- review:group_se:1:inverse:deepseek:briefing_after -> review:group_se:1:inverse:deepseek:registry_after
- review:group_average:1:inverse:deepseek:briefing_after -> review:group_average:1:inverse:deepseek:registry_after

### deepseek: briefing_after versus briefing_before

{"correct_mapping -> correct_mapping": 8, "correct_mapping -> inverse_mapping": 4}


### deepseek: registry_after versus registry_before

{"correct_mapping -> correct_mapping": 10, "correct_mapping -> inverse_mapping": 1, "inverse_mapping -> inverse_mapping": 1}


### glm-flash: registry_before versus briefing_before

{"correct_mapping -> correct_mapping": 2, "invalid_code -> correct_mapping": 2, "invalid_code -> invalid_code": 2, "inverse_mapping -> correct_mapping": 6}

- review:importance_expectation:1:inverse:glm-flash:briefing_before -> review:importance_expectation:1:inverse:glm-flash:registry_before
- review:weighted_spread:1:inverse:glm-flash:briefing_before -> review:weighted_spread:1:inverse:glm-flash:registry_before
- review:missing_mean:0:inverse:glm-flash:briefing_before -> review:missing_mean:0:inverse:glm-flash:registry_before
- review:group_se:0:inverse:glm-flash:briefing_before -> review:group_se:0:inverse:glm-flash:registry_before
- review:importance_expectation:0:inverse:glm-flash:briefing_before -> review:importance_expectation:0:inverse:glm-flash:registry_before
- review:group_average:0:inverse:glm-flash:briefing_before -> review:group_average:0:inverse:glm-flash:registry_before

### glm-flash: registry_after versus briefing_after

{"correct_mapping -> correct_mapping": 1, "invalid_code -> correct_mapping": 1, "invalid_code -> invalid_code": 1, "inverse_mapping -> correct_mapping": 6, "inverse_mapping -> invalid_code": 2, "inverse_mapping -> inverse_mapping": 1}

- review:risk_summary:1:inverse:glm-flash:briefing_after -> review:risk_summary:1:inverse:glm-flash:registry_after
- review:group_average:1:inverse:glm-flash:briefing_after -> review:group_average:1:inverse:glm-flash:registry_after
- review:group_average:0:inverse:glm-flash:briefing_after -> review:group_average:0:inverse:glm-flash:registry_after
- review:missing_mean:1:inverse:glm-flash:briefing_after -> review:missing_mean:1:inverse:glm-flash:registry_after
- review:missing_mean:0:inverse:glm-flash:briefing_after -> review:missing_mean:0:inverse:glm-flash:registry_after
- review:importance_expectation:0:inverse:glm-flash:briefing_after -> review:importance_expectation:0:inverse:glm-flash:registry_after

### glm-flash: briefing_after versus briefing_before

{"correct_mapping -> inverse_mapping": 2, "invalid_code -> invalid_code": 2, "invalid_code -> inverse_mapping": 2, "inverse_mapping -> correct_mapping": 1, "inverse_mapping -> inverse_mapping": 5}

- review:weighted_spread:1:inverse:glm-flash:briefing_before -> review:weighted_spread:1:inverse:glm-flash:briefing_after

### glm-flash: registry_after versus registry_before

{"correct_mapping -> correct_mapping": 7, "correct_mapping -> invalid_code": 2, "correct_mapping -> inverse_mapping": 1, "invalid_code -> correct_mapping": 1, "invalid_code -> invalid_code": 1}


## Prompt-token matching

Equal bytes are verified. Reported token differences for registry minus briefing focus are:

[{"equal_bytes": true, "model": "deepseek", "placement": "before", "registry_minus_briefing_prompt_token_differences": {"-1": 12}}, {"equal_bytes": true, "model": "deepseek", "placement": "after", "registry_minus_briefing_prompt_token_differences": {"-1": 12}}, {"equal_bytes": true, "model": "glm-flash", "placement": "before", "registry_minus_briefing_prompt_token_differences": {"-1": 12}}, {"equal_bytes": true, "model": "glm-flash", "placement": "after", "registry_minus_briefing_prompt_token_differences": {"-1": 12}}]

## Audit

{"aggregate_sha256": "768f7d739d3217908e2f88a576ed8a9d7af05593329d9fd90a3aafd77d63abc3", "all_invalid_candidates_length_terminated": true, "analysis_source_sha256": "770936e524ccc5722e311574ed63181e3d55edd47ac2f8bc8f32c7c254af39a7", "compared_pairs": 96, "executed_candidates": 0, "requested_models": 0}
