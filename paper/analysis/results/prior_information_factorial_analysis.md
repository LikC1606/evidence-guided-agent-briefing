# Mapping x formula information experiment

96 frozen requests on six reused families and two counterbalanced codebooks, one draw per cell. All hidden checks come from the pinned parent manifest. Passing requires eight correct finite outputs.

| Model | Material | Correct mapping | Compatible calculation | Inverse | Single estimand | Other numeric | Invalid | Transport unknown | Length terminated | Families both correct |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| deepseek | none | 1/12 | 6/12 | 1 | 4 | 6 | 0 | 0 | 0 | 0/6 |
| deepseek | mapping_only | 6/12 | 7/12 | 0 | 1 | 4 | 1 | 0 | 0 | 3/6 |
| deepseek | formulas_only | 7/12 | 11/12 | 4 | 0 | 0 | 1 | 0 | 0 | 1/6 |
| deepseek | both | 12/12 | 12/12 | 0 | 0 | 0 | 0 | 0 | 0 | 6/6 |
| glm-flash | none | 2/12 | 4/12 | 2 | 0 | 0 | 8 | 0 | 8 | 0/6 |
| glm-flash | mapping_only | 10/12 | 10/12 | 0 | 0 | 0 | 2 | 0 | 2 | 5/6 |
| glm-flash | formulas_only | 4/12 | 7/12 | 3 | 0 | 0 | 5 | 0 | 4 | 0/6 |
| glm-flash | both | 12/12 | 12/12 | 0 | 0 | 0 | 0 | 0 | 0 | 6/6 |

## Descriptive factorial contrasts

Every contrast is a difference in success counts out of 12. These are independent generations, not matched candidate repair effects.

| Model | Mapping without formulas | Mapping with formulas | Formulas without mapping | Formulas with mapping | Interaction |
|---|---:|---:|---:|---:|---:|
| deepseek | 5 | 5 | 6 | 6 | 0 |
| glm-flash | 8 | 8 | 2 | 2 | 0 |

## Family rows

| Model | Material | Family | Correct codebooks | Compatible codebooks | Classes |
|---|---|---|---:|---:|---|
| deepseek | none | group_average | 0/2 | 1/2 | 0:inverse_mapping;1:other_numeric |
| deepseek | none | group_se | 0/2 | 0/2 | 0:other_numeric;1:other_numeric |
| deepseek | none | importance_expectation | 0/2 | 1/2 | 0:single_estimand;1:other_numeric |
| deepseek | none | missing_mean | 1/2 | 1/2 | 0:correct_mapping;1:other_numeric |
| deepseek | none | risk_summary | 0/2 | 1/2 | 0:other_numeric;1:single_estimand |
| deepseek | none | weighted_spread | 0/2 | 2/2 | 0:single_estimand;1:single_estimand |
| deepseek | mapping_only | group_average | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | mapping_only | group_se | 0/2 | 0/2 | 0:other_numeric;1:invalid_code |
| deepseek | mapping_only | importance_expectation | 0/2 | 1/2 | 0:single_estimand;1:other_numeric |
| deepseek | mapping_only | missing_mean | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | mapping_only | risk_summary | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | mapping_only | weighted_spread | 0/2 | 0/2 | 0:other_numeric;1:other_numeric |
| deepseek | formulas_only | group_average | 1/2 | 2/2 | 0:inverse_mapping;1:correct_mapping |
| deepseek | formulas_only | group_se | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | formulas_only | importance_expectation | 1/2 | 2/2 | 0:correct_mapping;1:inverse_mapping |
| deepseek | formulas_only | missing_mean | 1/2 | 1/2 | 0:correct_mapping;1:invalid_code |
| deepseek | formulas_only | risk_summary | 1/2 | 2/2 | 0:inverse_mapping;1:correct_mapping |
| deepseek | formulas_only | weighted_spread | 1/2 | 2/2 | 0:correct_mapping;1:inverse_mapping |
| deepseek | both | group_average | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | both | group_se | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | both | importance_expectation | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | both | missing_mean | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | both | risk_summary | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| deepseek | both | weighted_spread | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | none | group_average | 1/2 | 1/2 | 0:correct_mapping;1:invalid_code |
| glm-flash | none | group_se | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | none | importance_expectation | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | none | missing_mean | 0/2 | 1/2 | 0:invalid_code;1:inverse_mapping |
| glm-flash | none | risk_summary | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | none | weighted_spread | 1/2 | 2/2 | 0:inverse_mapping;1:correct_mapping |
| glm-flash | mapping_only | group_average | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | mapping_only | group_se | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | mapping_only | importance_expectation | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | mapping_only | missing_mean | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | mapping_only | risk_summary | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | mapping_only | weighted_spread | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | formulas_only | group_average | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | formulas_only | group_se | 0/2 | 0/2 | 0:invalid_code;1:invalid_code |
| glm-flash | formulas_only | importance_expectation | 1/2 | 2/2 | 0:correct_mapping;1:inverse_mapping |
| glm-flash | formulas_only | missing_mean | 1/2 | 2/2 | 0:correct_mapping;1:inverse_mapping |
| glm-flash | formulas_only | risk_summary | 1/2 | 2/2 | 0:inverse_mapping;1:correct_mapping |
| glm-flash | formulas_only | weighted_spread | 1/2 | 1/2 | 0:correct_mapping;1:invalid_code |
| glm-flash | both | group_average | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | both | group_se | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | both | importance_expectation | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | both | missing_mean | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | both | risk_summary | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |
| glm-flash | both | weighted_spread | 2/2 | 2/2 | 0:correct_mapping;1:correct_mapping |

## Token totals

| Model | Material | Input tokens | Output tokens |
|---|---|---:|---:|
| deepseek | none | 2448 | 6605 |
| deepseek | mapping_only | 2648 | 5365 |
| deepseek | formulas_only | 3216 | 2405 |
| deepseek | both | 3488 | 2085 |
| glm-flash | none | 2554 | 38727 |
| glm-flash | mapping_only | 2754 | 20035 |
| glm-flash | formulas_only | 3272 | 25525 |
| glm-flash | both | 3544 | 7261 |

## Audit

{"api_attempts": 96, "call_statuses": {"response": 96}, "finish_reasons": {"length": 14, "stop": 82}, "parent_checks": "matched", "planned": 96, "source_manifest_cell_prompt_code_hashes": "matched", "stored_output_scoring": "matched", "unique_records": 96}

## Limits

Mapping-only convention names can cue known formulas. Both contains the identical mapping/formula blocks used separately; lengths are not matched. No-material and formula-only prompts are identical across opposite targets, so a fixed candidate cannot satisfy both mappings; stochastic paired successes may occur. This is reused authored specification, not retrieval quality or general scientific ability. No API seed, immutable backend version, or out-of-scope test is provided. Factorial contrasts are descriptive and include output-budget effects. The common risk schema was clarified before this study was frozen.

## Failed candidates

| Cell | Class | Correct cases | Errors |
|---|---|---:|---|
| main:weighted_spread:1:deepseek:formulas_only | inverse_mapping | 0/8 |  |
| main:group_average:1:glm-flash:formulas_only | invalid_code | 0/8 | SyntaxError: invalid character '≈' (U+2248) (candidate.py, line 1) |
| main:group_se:1:glm-flash:mapping_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:glm-flash:none | inverse_mapping | 0/8 |  |
| main:group_se:1:deepseek:mapping_only | invalid_code | 4/8 | TypeError: object of type 'int' has no len() |
| main:importance_expectation:1:deepseek:none | other_numeric | 4/8 |  |
| main:missing_mean:1:deepseek:formulas_only | invalid_code | 0/8 | TypeError: unsupported operand type(s) for +: 'float' and 'NoneType'; TypeError: unsupported operand type(s) for +: 'int' and 'NoneType' |
| main:risk_summary:1:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:0:deepseek:none | single_estimand | 4/8 |  |
| main:importance_expectation:1:deepseek:mapping_only | other_numeric | 4/8 |  |
| main:group_average:0:deepseek:formulas_only | inverse_mapping | 0/8 |  |
| main:group_average:0:glm-flash:formulas_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:group_average:0:deepseek:none | inverse_mapping | 0/8 |  |
| main:group_se:0:deepseek:mapping_only | other_numeric | 7/8 |  |
| main:group_se:0:deepseek:none | other_numeric | 0/8 |  |
| main:group_average:1:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:deepseek:formulas_only | inverse_mapping | 0/8 |  |
| main:risk_summary:0:deepseek:none | other_numeric | 0/8 |  |
| main:weighted_spread:1:glm-flash:formulas_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:deepseek:none | single_estimand | 4/8 |  |
| main:group_average:1:deepseek:none | other_numeric | 4/8 |  |
| main:group_se:0:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:0:deepseek:mapping_only | single_estimand | 4/8 |  |
| main:missing_mean:1:glm-flash:formulas_only | inverse_mapping | 0/8 |  |
| main:group_se:0:glm-flash:mapping_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:1:glm-flash:none | inverse_mapping | 0/8 |  |
| main:group_se:0:glm-flash:formulas_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:0:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:0:deepseek:formulas_only | inverse_mapping | 0/8 |  |
| main:weighted_spread:0:deepseek:mapping_only | other_numeric | 4/8 |  |
| main:risk_summary:0:glm-flash:formulas_only | inverse_mapping | 0/8 |  |
| main:weighted_spread:1:deepseek:mapping_only | other_numeric | 4/8 |  |
| main:group_se:1:deepseek:none | other_numeric | 7/8 |  |
| main:importance_expectation:0:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:group_se:1:glm-flash:none | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| main:importance_expectation:1:glm-flash:formulas_only | inverse_mapping | 0/8 |  |
| main:risk_summary:1:deepseek:none | single_estimand | 4/8 |  |
| main:missing_mean:0:glm-flash:none | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:deepseek:none | single_estimand | 4/8 |  |
| main:group_se:1:glm-flash:formulas_only | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:1:deepseek:none | other_numeric | 0/8 |  |
