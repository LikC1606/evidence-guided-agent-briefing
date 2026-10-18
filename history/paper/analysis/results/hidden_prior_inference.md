# Audited information-deficit cohort

144 frozen requests: 24 calibration and 120 main. Calibration is reported separately. Each main arm has six families, two counterbalanced codebooks, and one generation per codebook. Passing requires all eight hidden outputs to match.

| Kind | Model | Material | Correct | Inverse mapping | Other numeric | Invalid code | Transport unknown |
|---|---|---|---:|---:|---:|---:|---:|
| calibration | deepseek | none | 2/12 | 2 | 7 | 1 | 0 |
| calibration | glm-flash | none | 1/12 | 2 | 1 | 8 | 0 |
| main | deepseek | boundary | 10/12 | 0 | 2 | 0 | 0 |
| main | deepseek | fact | 12/12 | 0 | 0 | 0 | 0 |
| main | deepseek | none | 1/12 | 1 | 10 | 0 | 0 |
| main | deepseek | topical | 0/12 | 2 | 9 | 1 | 0 |
| main | deepseek | wrong | 0/12 | 10 | 1 | 1 | 0 |
| main | glm-flash | boundary | 12/12 | 0 | 0 | 0 | 0 |
| main | glm-flash | fact | 12/12 | 0 | 0 | 0 | 0 |
| main | glm-flash | none | 1/12 | 2 | 1 | 8 | 0 |
| main | glm-flash | topical | 2/12 | 0 | 1 | 9 | 0 |
| main | glm-flash | wrong | 0/12 | 10 | 0 | 2 | 0 |

## Primary contrasts

| Model | Fact minus topical | Fact minus none | Boundary minus fact | Wrong minus none |
|---|---:|---:|---:|---:|
| deepseek | 12 / 12 | 11 / 12 | -2 / 12 | -1 / 12 |
| glm-flash | 10 / 12 | 11 / 12 | 0 / 12 | -1 / 12 |

## Codebook transfer

| Model | Material | Families correct under both codebooks | Families inverse under both codebooks |
|---|---|---:|---:|
| deepseek | none | 0/6 | 0/6 |
| deepseek | fact | 6/6 | 0/6 |
| deepseek | boundary | 5/6 | 0/6 |
| deepseek | topical | 0/6 | 1/6 |
| deepseek | wrong | 0/6 | 4/6 |
| glm-flash | none | 0/6 | 0/6 |
| glm-flash | fact | 6/6 | 0/6 |
| glm-flash | boundary | 6/6 | 0/6 |
| glm-flash | topical | 0/6 | 0/6 |
| glm-flash | wrong | 0/6 | 5/6 |

## Budget and output availability

These outcomes stay in the full denominator; they do not measure a latent knowledge deficit.

| Kind | Model | Material | Length terminated | Empty response |
|---|---|---|---:|---:|
| calibration | deepseek | none | 0/12 | 0/12 |
| calibration | glm-flash | none | 8/12 | 8/12 |
| main | deepseek | boundary | 0/12 | 0/12 |
| main | deepseek | fact | 0/12 | 0/12 |
| main | deepseek | none | 0/12 | 0/12 |
| main | deepseek | topical | 0/12 | 0/12 |
| main | deepseek | wrong | 0/12 | 0/12 |
| main | glm-flash | boundary | 0/12 | 0/12 |
| main | glm-flash | fact | 0/12 | 0/12 |
| main | glm-flash | none | 7/12 | 6/12 |
| main | glm-flash | topical | 9/12 | 7/12 |
| main | glm-flash | wrong | 2/12 | 2/12 |

## Cost

Reported API input/output token totals; material lengths are not matched.

| Model | Material | Prompt tokens | Completion tokens |
|---|---|---:|---:|
| deepseek | boundary | 3156 | 2229 |
| deepseek | fact | 3058 | 2439 |
| deepseek | none | 2436 | 5146 |
| deepseek | topical | 2964 | 6186 |
| deepseek | wrong | 2882 | 2736 |
| glm-flash | boundary | 3242 | 11841 |
| glm-flash | fact | 3142 | 13337 |
| glm-flash | none | 2542 | 43806 |
| glm-flash | topical | 3072 | 45238 |
| glm-flash | wrong | 2972 | 15616 |

## Audit

{"api_attempts": 144, "calibration": 24, "call_statuses": {"response": 144}, "finish_reasons": {"length": 26, "stop": 118}, "main": 120, "paired_input_and_conflicting_targets": "matched", "planned": 144, "prompt_reconstruction": "matched_input_only", "sources_and_manifest": "matched", "stored_outcome_rescoring": "matched", "unique_records": 144}

## Identification and limits

No-material and topical prompts are identical across opposite codebooks for each family; all paired hidden targets conflict. For a fixed deterministic candidate, at most one codebook can pass. Under the same candidate-generation distribution, the mean expected pass probability across the two codebooks is at most 1/2 because the two success sets are disjoint. This is a design property, not an empirical capability ceiling or a bound on finite stochastic sample counts.

Correct material provides omitted task specification and calculation guidance together. Its gain measures usable task information; it does not isolate mapping bits from formula reminders, retrieval quality, general scientific reasoning, or autonomous Agent performance. Wrong material reverses the mapping but is shorter and sometimes less explicit than fact, so wrong-versus-fact is a material-bundle contrast. An inverse-mapping fingerprint is behavioral agreement with the supplied inverse rule across eight inputs, not proof of internal reasoning or anchoring.

All scored inputs are valid A/B values; no out-of-scope rejection is tested. Boundary-versus-fact has no isolated field interpretation. Every family has one draw per codebook, with no API seed or immutable backend-model version. The main order is shuffled after a separate calibration block. No significance or population claim is warranted.

The frozen risk schema ambiguously places protocol alongside interval fields; the example input shows it at the top level. Only the first public input is shown in prompts; both public cases are host-scored. No expected output or hidden case is present in reconstructed prompts. These source details are disclosed without modifying the frozen design.

## Non-mapping failure cells

| Cell | Class | Correct hidden cases | Inverse hidden cases | Errors |
|---|---|---:|---:|---|
| calibration:weighted_spread:0:deepseek | other_numeric | 4/8 | 4/8 |  |
| calibration:weighted_spread:0:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:group_se:1:deepseek | other_numeric | 0/8 | 0/8 |  |
| calibration:importance_expectation:1:deepseek | other_numeric | 4/8 | 4/8 |  |
| calibration:group_se:0:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:risk_summary:0:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:group_average:0:glm-flash | other_numeric | 4/8 | 4/8 |  |
| calibration:missing_mean:0:deepseek | other_numeric | 4/8 | 4/8 |  |
| calibration:risk_summary:0:deepseek | other_numeric | 0/8 | 0/8 |  |
| calibration:group_se:0:deepseek | other_numeric | 0/8 | 0/8 |  |
| calibration:importance_expectation:0:deepseek | invalid_code | 0/8 | 4/8 | ValueError: math domain error |
| calibration:group_average:1:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:risk_summary:1:deepseek | other_numeric | 4/8 | 4/8 |  |
| calibration:risk_summary:1:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:importance_expectation:0:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:importance_expectation:1:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| calibration:group_se:1:glm-flash | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:1:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:risk_summary:1:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:group_average:1:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:group_se:1:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:0:deepseek:topical | other_numeric | 4/8 | 4/8 |  |
| main:weighted_spread:1:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:group_se:0:deepseek:none | other_numeric | 0/8 | 3/8 |  |
| main:risk_summary:0:deepseek:topical | invalid_code | 0/8 | 0/8 | SyntaxError: unterminated string literal (detected at line 71) (candidate.py, line 71) |
| main:missing_mean:1:deepseek:wrong | invalid_code | 0/8 | 4/8 | TypeError: unsupported operand type(s) for +: 'float' and 'NoneType'; TypeError: unsupported operand type(s) for +: 'int' and 'NoneType' |
| main:group_se:1:glm-flash:wrong | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:deepseek:topical | other_numeric | 4/8 | 0/8 |  |
| main:missing_mean:1:glm-flash:topical | other_numeric | 4/8 | 4/8 |  |
| main:group_se:1:deepseek:boundary | other_numeric | 4/8 | 0/8 |  |
| main:group_se:0:deepseek:topical | other_numeric | 0/8 | 0/8 |  |
| main:missing_mean:1:deepseek:topical | other_numeric | 4/8 | 4/8 |  |
| main:missing_mean:0:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:risk_summary:1:glm-flash:topical | invalid_code | 0/8 | 0/8 | SyntaxError: unterminated triple-quoted string literal (detected at line 6) (candidate.py, line 3) |
| main:group_se:1:deepseek:wrong | other_numeric | 0/8 | 7/8 |  |
| main:group_average:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:deepseek:topical | other_numeric | 0/8 | 4/8 |  |
| main:weighted_spread:1:deepseek:topical | other_numeric | 4/8 | 4/8 |  |
| main:group_se:0:glm-flash:wrong | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:glm-flash:none | other_numeric | 4/8 | 4/8 |  |
| main:group_se:0:deepseek:boundary | other_numeric | 4/8 | 0/8 |  |
| main:group_se:1:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| main:group_se:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:importance_expectation:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:risk_summary:0:deepseek:none | other_numeric | 0/8 | 0/8 |  |
| main:missing_mean:0:glm-flash:none | invalid_code | 0/8 | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 7) |
| main:group_average:0:glm-flash:none | invalid_code | 0/8 | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| main:risk_summary:1:deepseek:topical | other_numeric | 0/8 | 4/8 |  |
| main:weighted_spread:0:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:group_se:1:deepseek:topical | other_numeric | 7/8 | 0/8 |  |
| main:importance_expectation:0:deepseek:topical | other_numeric | 4/8 | 4/8 |  |
| main:group_average:0:deepseek:none | other_numeric | 4/8 | 4/8 |  |
| main:group_se:1:deepseek:none | other_numeric | 0/8 | 2/8 |  |
| main:group_se:0:glm-flash:none | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:0:glm-flash:topical | invalid_code | 0/8 | 0/8 | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:0:deepseek:none | other_numeric | 4/8 | 4/8 |  |

## Operational-completeness cases

| Cell | Correct hidden cases | Cluster outputs matching uncentered group sums |
|---|---:|---:|
| main:group_se:1:deepseek:boundary | 4/8 | 4/4 |
| main:group_se:0:deepseek:boundary | 4/8 | 4/4 |

The boundary group_se material uses cluster_sum without defining centering; fact explicitly requires centered group sums. These cases diagnose an incorrect intermediate in the emitted implementation. This does not isolate the causal effect of that omission: materials differ in other wording, and each codebook has one draw.
