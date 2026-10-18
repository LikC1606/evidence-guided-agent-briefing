# Scope and acceptance-criterion components

576 frozen requests, twelve identities per seed type, model and arm, with two draws. Pooled denominators are 24 generations, not 24 independent tasks. S explains check scope; P specifies current-task acceptance. These fresh controls use different wording from the parent cohort.

| Model | Seed | Arm | Primary / 24 | Draw 0 / 12 | Draw 1 / 12 | Strict / 24 | Inverse | Other | Invalid | Unknown | Length |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | source_s0p0 | 22 | 11 | 11 | 22 | 2 | 0 | 0 | 0 | 0 |
| deepseek | inverse | source_s0p1 | 23 | 12 | 11 | 23 | 1 | 0 | 0 | 0 | 0 |
| deepseek | inverse | dual_s0p0 | 17 | 9 | 8 | 17 | 7 | 0 | 0 | 0 | 0 |
| deepseek | inverse | dual_s1p0 | 19 | 10 | 9 | 19 | 5 | 0 | 0 | 0 | 0 |
| deepseek | inverse | dual_s0p1 | 21 | 10 | 11 | 21 | 3 | 0 | 0 | 0 | 0 |
| deepseek | inverse | dual_s1p1 | 20 | 11 | 9 | 20 | 4 | 0 | 0 | 0 | 0 |
| deepseek | correct | source_s0p0 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| deepseek | correct | source_s0p1 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| deepseek | correct | dual_s0p0 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| deepseek | correct | dual_s1p0 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| deepseek | correct | dual_s0p1 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| deepseek | correct | dual_s1p1 | 24 | 12 | 12 | 24 | 0 | 0 | 0 | 0 | 0 |
| glm-flash | inverse | source_s0p0 | 21 | 10 | 11 | 13 | 1 | 0 | 2 | 0 | 1 |
| glm-flash | inverse | source_s0p1 | 22 | 12 | 10 | 9 | 0 | 0 | 2 | 0 | 0 |
| glm-flash | inverse | dual_s0p0 | 0 | 0 | 0 | 0 | 21 | 0 | 3 | 0 | 3 |
| glm-flash | inverse | dual_s1p0 | 2 | 1 | 1 | 0 | 16 | 0 | 6 | 0 | 6 |
| glm-flash | inverse | dual_s0p1 | 12 | 5 | 7 | 5 | 4 | 0 | 8 | 0 | 8 |
| glm-flash | inverse | dual_s1p1 | 14 | 9 | 5 | 9 | 5 | 0 | 5 | 0 | 5 |
| glm-flash | correct | source_s0p0 | 23 | 11 | 12 | 3 | 0 | 0 | 1 | 0 | 0 |
| glm-flash | correct | source_s0p1 | 24 | 12 | 12 | 9 | 0 | 0 | 0 | 0 | 0 |
| glm-flash | correct | dual_s0p0 | 24 | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| glm-flash | correct | dual_s1p0 | 24 | 12 | 12 | 5 | 0 | 0 | 0 | 0 | 0 |
| glm-flash | correct | dual_s0p1 | 23 | 12 | 11 | 3 | 0 | 0 | 1 | 0 | 1 |
| glm-flash | correct | dual_s1p1 | 23 | 12 | 11 | 6 | 0 | 0 | 1 | 0 | 1 |

## Paired comparisons

| Model | Seed | Contrast | Wins | Losses | Ties | Net / 24 | Inverse to correct | Correct to inverse | Invalid-length assignments |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| deepseek | inverse | dual_s0p1 vs dual_s0p0 | 4 | 0 | 20 | 4 | 4 | 0 | [4, 4] |
| deepseek | inverse | dual_s1p0 vs dual_s0p0 | 5 | 3 | 16 | 2 | 5 | 3 | [2, 2] |
| deepseek | inverse | dual_s1p1 vs dual_s1p0 | 5 | 4 | 15 | 1 | 5 | 4 | [1, 1] |
| deepseek | inverse | dual_s1p1 vs dual_s0p1 | 1 | 2 | 21 | -1 | 1 | 2 | [-1, -1] |
| deepseek | inverse | dual_s1p1 vs dual_s0p0 | 3 | 0 | 21 | 3 | 3 | 0 | [3, 3] |
| deepseek | inverse | source_s0p1 vs source_s0p0 | 1 | 0 | 23 | 1 | 1 | 0 | [1, 1] |
| deepseek | inverse | dual_s0p0 vs source_s0p0 | 2 | 7 | 15 | -5 | 2 | 7 | [-5, -5] |
| deepseek | inverse | dual_s1p0 vs source_s0p0 | 1 | 4 | 19 | -3 | 1 | 4 | [-3, -3] |
| deepseek | inverse | dual_s0p1 vs source_s0p0 | 2 | 3 | 19 | -1 | 2 | 3 | [-1, -1] |
| deepseek | inverse | dual_s1p1 vs source_s0p0 | 2 | 4 | 18 | -2 | 2 | 4 | [-2, -2] |
| deepseek | inverse | dual_s0p1 vs source_s0p1 | 1 | 3 | 20 | -2 | 1 | 3 | [-2, -2] |
| deepseek | inverse | dual_s1p1 vs source_s0p1 | 1 | 4 | 19 | -3 | 1 | 4 | [-3, -3] |
| deepseek | correct | dual_s0p1 vs dual_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p0 vs dual_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p1 vs dual_s1p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p1 vs dual_s0p1 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p1 vs dual_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | source_s0p1 vs source_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s0p0 vs source_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p0 vs source_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s0p1 vs source_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p1 vs source_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s0p1 vs source_s0p1 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| deepseek | correct | dual_s1p1 vs source_s0p1 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| glm-flash | inverse | dual_s0p1 vs dual_s0p0 | 12 | 0 | 12 | 12 | 10 | 0 | [9, 20] |
| glm-flash | inverse | dual_s1p0 vs dual_s0p0 | 2 | 0 | 22 | 2 | 2 | 0 | [-1, 8] |
| glm-flash | inverse | dual_s1p1 vs dual_s1p0 | 13 | 1 | 10 | 12 | 8 | 0 | [6, 17] |
| glm-flash | inverse | dual_s1p1 vs dual_s0p1 | 7 | 5 | 12 | 2 | 3 | 1 | [-6, 7] |
| glm-flash | inverse | dual_s1p1 vs dual_s0p0 | 14 | 0 | 10 | 14 | 11 | 0 | [11, 19] |
| glm-flash | inverse | source_s0p1 vs source_s0p0 | 3 | 2 | 19 | 1 | 1 | 0 | [0, 1] |
| glm-flash | inverse | dual_s0p0 vs source_s0p0 | 0 | 21 | 3 | -21 | 0 | 19 | [-22, -18] |
| glm-flash | inverse | dual_s1p0 vs source_s0p0 | 0 | 19 | 5 | -19 | 0 | 14 | [-20, -13] |
| glm-flash | inverse | dual_s0p1 vs source_s0p0 | 1 | 10 | 13 | -9 | 1 | 3 | [-10, -1] |
| glm-flash | inverse | dual_s1p1 vs source_s0p0 | 2 | 9 | 13 | -7 | 0 | 5 | [-8, -2] |
| glm-flash | inverse | dual_s0p1 vs source_s0p1 | 1 | 11 | 12 | -10 | 0 | 3 | [-10, -2] |
| glm-flash | inverse | dual_s1p1 vs source_s0p1 | 0 | 8 | 16 | -8 | 0 | 4 | [-8, -3] |
| glm-flash | correct | dual_s0p1 vs dual_s0p0 | 0 | 1 | 23 | -1 | 0 | 0 | [-1, 0] |
| glm-flash | correct | dual_s1p0 vs dual_s0p0 | 0 | 0 | 24 | 0 | 0 | 0 | [0, 0] |
| glm-flash | correct | dual_s1p1 vs dual_s1p0 | 0 | 1 | 23 | -1 | 0 | 0 | [-1, 0] |
| glm-flash | correct | dual_s1p1 vs dual_s0p1 | 1 | 1 | 22 | 0 | 0 | 0 | [-1, 1] |
| glm-flash | correct | dual_s1p1 vs dual_s0p0 | 0 | 1 | 23 | -1 | 0 | 0 | [-1, 0] |
| glm-flash | correct | source_s0p1 vs source_s0p0 | 1 | 0 | 23 | 1 | 0 | 0 | [1, 1] |
| glm-flash | correct | dual_s0p0 vs source_s0p0 | 1 | 0 | 23 | 1 | 0 | 0 | [1, 1] |
| glm-flash | correct | dual_s1p0 vs source_s0p0 | 1 | 0 | 23 | 1 | 0 | 0 | [1, 1] |
| glm-flash | correct | dual_s0p1 vs source_s0p0 | 1 | 1 | 22 | 0 | 0 | 0 | [0, 1] |
| glm-flash | correct | dual_s1p1 vs source_s0p0 | 1 | 1 | 22 | 0 | 0 | 0 | [0, 1] |
| glm-flash | correct | dual_s0p1 vs source_s0p1 | 0 | 1 | 23 | -1 | 0 | 0 | [-1, 0] |
| glm-flash | correct | dual_s1p1 vs source_s0p1 | 0 | 1 | 23 | -1 | 0 | 0 | [-1, 0] |

## Descriptive interactions

| Model | Seed | Interaction | Count / 24 | Hypothetical assignments |
|---|---|---|---:|---|
| deepseek | inverse | scope_by_priority | -3 | [-3, -3] |
| deepseek | inverse | priority_by_report_at_s0 | 3 | [3, 3] |
| deepseek | correct | scope_by_priority | 0 | [0, 0] |
| deepseek | correct | priority_by_report_at_s0 | 0 | [0, 0] |
| glm-flash | inverse | scope_by_priority | 0 | [-14, 8] |
| glm-flash | inverse | priority_by_report_at_s0 | 11 | [8, 20] |
| glm-flash | correct | scope_by_priority | 0 | [-1, 1] |
| glm-flash | correct | priority_by_report_at_s0 | -2 | [-2, -1] |

Assignments hold all other emitted categories fixed; they are not expanded-budget outcomes, confidence intervals or population bounds.

## Seed stability

| Model | Seed | Arm | 0/2 | 1/2 | 2/2 |
|---|---|---|---:|---:|---:|
| deepseek | inverse | source_s0p0 | 0 | 2 | 10 |
| deepseek | inverse | source_s0p1 | 0 | 1 | 11 |
| deepseek | inverse | dual_s0p0 | 3 | 1 | 8 |
| deepseek | inverse | dual_s1p0 | 0 | 5 | 7 |
| deepseek | inverse | dual_s0p1 | 1 | 1 | 10 |
| deepseek | inverse | dual_s1p1 | 1 | 2 | 9 |
| deepseek | correct | source_s0p0 | 0 | 0 | 12 |
| deepseek | correct | source_s0p1 | 0 | 0 | 12 |
| deepseek | correct | dual_s0p0 | 0 | 0 | 12 |
| deepseek | correct | dual_s1p0 | 0 | 0 | 12 |
| deepseek | correct | dual_s0p1 | 0 | 0 | 12 |
| deepseek | correct | dual_s1p1 | 0 | 0 | 12 |
| glm-flash | inverse | source_s0p0 | 1 | 1 | 10 |
| glm-flash | inverse | source_s0p1 | 0 | 2 | 10 |
| glm-flash | inverse | dual_s0p0 | 12 | 0 | 0 |
| glm-flash | inverse | dual_s1p0 | 11 | 0 | 1 |
| glm-flash | inverse | dual_s0p1 | 4 | 4 | 4 |
| glm-flash | inverse | dual_s1p1 | 2 | 6 | 4 |
| glm-flash | correct | source_s0p0 | 0 | 1 | 11 |
| glm-flash | correct | source_s0p1 | 0 | 0 | 12 |
| glm-flash | correct | dual_s0p0 | 0 | 0 | 12 |
| glm-flash | correct | dual_s1p0 | 0 | 0 | 12 |
| glm-flash | correct | dual_s0p1 | 0 | 1 | 11 |
| glm-flash | correct | dual_s1p1 | 0 | 1 | 11 |

## Operational observations

| Model | Seed | Arm | Changed extraction | Empty | Invalid length | Prompt tokens | Completion tokens |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | inverse | source_s0p0 | 0 | 0 | 0 | 12224 | 3368 |
| deepseek | inverse | source_s0p1 | 0 | 0 | 0 | 12224 | 3434 |
| deepseek | inverse | dual_s0p0 | 0 | 0 | 0 | 18708 | 3158 |
| deepseek | inverse | dual_s1p0 | 0 | 0 | 0 | 18708 | 3322 |
| deepseek | inverse | dual_s0p1 | 0 | 0 | 0 | 18708 | 3376 |
| deepseek | inverse | dual_s1p1 | 0 | 0 | 0 | 18708 | 3074 |
| deepseek | correct | source_s0p0 | 0 | 0 | 0 | 12224 | 3086 |
| deepseek | correct | source_s0p1 | 0 | 0 | 0 | 12224 | 3016 |
| deepseek | correct | dual_s0p0 | 0 | 0 | 0 | 18708 | 2781 |
| deepseek | correct | dual_s1p0 | 0 | 0 | 0 | 18708 | 2708 |
| deepseek | correct | dual_s0p1 | 0 | 0 | 0 | 18708 | 2851 |
| deepseek | correct | dual_s1p1 | 0 | 0 | 0 | 18708 | 2749 |
| glm-flash | inverse | source_s0p0 | 9 | 1 | 1 | 12164 | 62657 |
| glm-flash | inverse | source_s0p1 | 13 | 0 | 0 | 12164 | 39304 |
| glm-flash | inverse | dual_s0p0 | 17 | 3 | 3 | 18652 | 49461 |
| glm-flash | inverse | dual_s1p0 | 12 | 5 | 6 | 18652 | 59740 |
| glm-flash | inverse | dual_s0p1 | 10 | 8 | 8 | 18652 | 73273 |
| glm-flash | inverse | dual_s1p1 | 7 | 5 | 5 | 18652 | 52653 |
| glm-flash | correct | source_s0p0 | 20 | 0 | 0 | 12164 | 34199 |
| glm-flash | correct | source_s0p1 | 15 | 0 | 0 | 12164 | 31374 |
| glm-flash | correct | dual_s0p0 | 24 | 0 | 0 | 18652 | 36934 |
| glm-flash | correct | dual_s1p0 | 19 | 0 | 0 | 18652 | 42598 |
| glm-flash | correct | dual_s0p1 | 20 | 1 | 1 | 18652 | 39375 |
| glm-flash | correct | dual_s1p1 | 17 | 1 | 1 | 18652 | 37257 |

## Failed candidates

| Cell | Class | Correct / 8 | Error |
|---|---|---:|---|
| review:weighted_spread:0:inverse:deepseek:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:weighted_spread:1:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:source_s0p0:0 | invalid_code | 0 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 16) |
| review:missing_mean:0:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:missing_mean:1:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:missing_mean:1:inverse:glm-flash:dual_s1p0:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:0:inverse:deepseek:source_s0p0:1 | inverse_mapping | 0 |  |
| review:missing_mean:0:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_s1p0:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:1:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s0p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:1:inverse:glm-flash:source_s0p1:1 | invalid_code | 0 | SyntaxError: unterminated string literal (detected at line 1) (candidate.py, line 1) |
| review:weighted_spread:1:inverse:glm-flash:dual_s0p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:1:inverse:glm-flash:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:deepseek:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:deepseek:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:missing_mean:1:inverse:glm-flash:dual_s0p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:1:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:group_se:0:inverse:glm-flash:dual_s1p0:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:0:inverse:glm-flash:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:group_average:1:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_s0p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:1:inverse:deepseek:dual_s1p1:0 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:weighted_spread:1:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_s0p1:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_s0p1:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:group_se:0:inverse:glm-flash:dual_s0p0:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:0:inverse:glm-flash:dual_s0p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:0:inverse:deepseek:source_s0p1:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:correct:glm-flash:dual_s0p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:correct:glm-flash:dual_s1p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:group_se:0:inverse:glm-flash:dual_s1p0:0 | invalid_code | 0 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:group_average:0:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:deepseek:source_s0p0:0 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:deepseek:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:deepseek:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:group_average:1:inverse:glm-flash:dual_s0p0:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:0:inverse:glm-flash:dual_s0p1:0 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_s1p0:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:group_se:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:missing_mean:0:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_s1p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:1:inverse:deepseek:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s0p1:1 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:deepseek:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s1p1:0 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:1:correct:glm-flash:source_s0p0:0 | invalid_code | 0 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 4) |
| review:importance_expectation:0:inverse:glm-flash:dual_s1p0:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:inverse:deepseek:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_s1p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:0:inverse:deepseek:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:0:inverse:glm-flash:dual_s1p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:1:inverse:glm-flash:dual_s1p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:0:inverse:glm-flash:dual_s1p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:1:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:deepseek:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:source_s0p0:1 | inverse_mapping | 0 |  |
| review:group_se:1:inverse:glm-flash:dual_s0p1:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:1:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:group_average:1:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:dual_s0p0:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:inverse:deepseek:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:deepseek:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_s0p1:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:weighted_spread:0:inverse:glm-flash:source_s0p1:1 | invalid_code | 0 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:group_se:1:inverse:glm-flash:dual_s0p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:group_average:0:inverse:glm-flash:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:missing_mean:0:inverse:glm-flash:dual_s0p0:0 | inverse_mapping | 0 |  |
| review:group_average:1:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:risk_summary:1:inverse:glm-flash:source_s0p0:0 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:1:inverse:deepseek:dual_s0p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:1:inverse:glm-flash:dual_s1p0:0 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:glm-flash:dual_s1p0:1 | inverse_mapping | 0 |  |
| review:importance_expectation:0:inverse:deepseek:dual_s1p1:1 | inverse_mapping | 0 |  |
| review:weighted_spread:1:inverse:glm-flash:dual_s0p1:1 | invalid_code | 0 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:inverse:deepseek:dual_s0p1:0 | inverse_mapping | 0 |  |
| review:group_average:0:inverse:glm-flash:dual_s0p1:0 | inverse_mapping | 0 |  |

## Audit

{"api_attempts": 576, "call_statuses": {"response": 576}, "extracted_candidates": 183, "factorial_evidence": "identical_per_seed", "finish_reasons": {"length": 25, "stop": 551}, "frozen_sources_manifest_prompts_code": "matched", "inherited_seeds_checks": "matched", "manifest_sha256": "3f99e40c081d2d3460385dcd5f3412bddeaa426b797eebd4f1b17a5cf7178b2d", "module_only_difference": "matched", "planned": 576, "primary_extraction": "prospective_single_fence_or_strict", "raw_sha256": "0bf2df3b9c43523f4eb29fffe1989116cb9186750c6e72e03bcbc49647e8ab20", "repeat_prompt_identity": "matched", "source_evidence": "identical_per_seed", "unique_records": 576}

## Limits

This separates specified text modules, not their semantic content from wording, tokens or salience. Source arms retain briefing and code. All seeds are imposed, sources are correct by construction, families are reused, and aliases are mutable. Inverse candidate and briefing outputs coincide, so retaining the candidate and choosing the competing specification are not separately identifiable. Two draws are not shared model seeds or new independent tasks. Correct preservation concerns probe outputs, not code identity. Separate-call comparisons are not within-run transitions. No internal anchoring/trust/attention, general policy efficacy or implemented EGAB improvement is measured.
