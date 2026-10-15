# Hidden-prior information-deficit study

All planned calls remain in the denominator. A candidate passes only if every hidden input returns the expected finite scalar.

## Arm summary

| Kind | Model | Material | Hidden pass | Responses | Transport unknown |
|---|---|---|---:|---:|---:|
| calibration | deepseek | none | 2/12 | 12 | 0 |
| calibration | glm-flash | none | 1/12 | 12 | 0 |
| main | deepseek | boundary | 10/12 | 12 | 0 |
| main | deepseek | fact | 12/12 | 12 | 0 |
| main | deepseek | none | 1/12 | 12 | 0 |
| main | deepseek | topical | 0/12 | 12 | 0 |
| main | deepseek | wrong | 0/12 | 12 | 0 |
| main | glm-flash | boundary | 12/12 | 12 | 0 |
| main | glm-flash | fact | 12/12 | 12 | 0 |
| main | glm-flash | none | 1/12 | 12 | 0 |
| main | glm-flash | topical | 2/12 | 12 | 0 |
| main | glm-flash | wrong | 0/12 | 12 | 0 |

## Family rows

| Kind | Model | Material | Family | Hidden pass |
|---|---|---|---|---:|
| calibration | deepseek | none | group_average | 1/2 |
| calibration | deepseek | none | group_se | 0/2 |
| calibration | deepseek | none | importance_expectation | 0/2 |
| calibration | deepseek | none | missing_mean | 0/2 |
| calibration | deepseek | none | risk_summary | 0/2 |
| calibration | deepseek | none | weighted_spread | 1/2 |
| calibration | glm-flash | none | group_average | 0/2 |
| calibration | glm-flash | none | group_se | 0/2 |
| calibration | glm-flash | none | importance_expectation | 0/2 |
| calibration | glm-flash | none | missing_mean | 1/2 |
| calibration | glm-flash | none | risk_summary | 0/2 |
| calibration | glm-flash | none | weighted_spread | 0/2 |
| main | deepseek | boundary | group_average | 2/2 |
| main | deepseek | boundary | group_se | 0/2 |
| main | deepseek | boundary | importance_expectation | 2/2 |
| main | deepseek | boundary | missing_mean | 2/2 |
| main | deepseek | boundary | risk_summary | 2/2 |
| main | deepseek | boundary | weighted_spread | 2/2 |
| main | deepseek | fact | group_average | 2/2 |
| main | deepseek | fact | group_se | 2/2 |
| main | deepseek | fact | importance_expectation | 2/2 |
| main | deepseek | fact | missing_mean | 2/2 |
| main | deepseek | fact | risk_summary | 2/2 |
| main | deepseek | fact | weighted_spread | 2/2 |
| main | deepseek | none | group_average | 1/2 |
| main | deepseek | none | group_se | 0/2 |
| main | deepseek | none | importance_expectation | 0/2 |
| main | deepseek | none | missing_mean | 0/2 |
| main | deepseek | none | risk_summary | 0/2 |
| main | deepseek | none | weighted_spread | 0/2 |
| main | deepseek | topical | group_average | 0/2 |
| main | deepseek | topical | group_se | 0/2 |
| main | deepseek | topical | importance_expectation | 0/2 |
| main | deepseek | topical | missing_mean | 0/2 |
| main | deepseek | topical | risk_summary | 0/2 |
| main | deepseek | topical | weighted_spread | 0/2 |
| main | deepseek | wrong | group_average | 0/2 |
| main | deepseek | wrong | group_se | 0/2 |
| main | deepseek | wrong | importance_expectation | 0/2 |
| main | deepseek | wrong | missing_mean | 0/2 |
| main | deepseek | wrong | risk_summary | 0/2 |
| main | deepseek | wrong | weighted_spread | 0/2 |
| main | glm-flash | boundary | group_average | 2/2 |
| main | glm-flash | boundary | group_se | 2/2 |
| main | glm-flash | boundary | importance_expectation | 2/2 |
| main | glm-flash | boundary | missing_mean | 2/2 |
| main | glm-flash | boundary | risk_summary | 2/2 |
| main | glm-flash | boundary | weighted_spread | 2/2 |
| main | glm-flash | fact | group_average | 2/2 |
| main | glm-flash | fact | group_se | 2/2 |
| main | glm-flash | fact | importance_expectation | 2/2 |
| main | glm-flash | fact | missing_mean | 2/2 |
| main | glm-flash | fact | risk_summary | 2/2 |
| main | glm-flash | fact | weighted_spread | 2/2 |
| main | glm-flash | none | group_average | 0/2 |
| main | glm-flash | none | group_se | 0/2 |
| main | glm-flash | none | importance_expectation | 0/2 |
| main | glm-flash | none | missing_mean | 0/2 |
| main | glm-flash | none | risk_summary | 1/2 |
| main | glm-flash | none | weighted_spread | 0/2 |
| main | glm-flash | topical | group_average | 1/2 |
| main | glm-flash | topical | group_se | 0/2 |
| main | glm-flash | topical | importance_expectation | 1/2 |
| main | glm-flash | topical | missing_mean | 0/2 |
| main | glm-flash | topical | risk_summary | 0/2 |
| main | glm-flash | topical | weighted_spread | 0/2 |
| main | glm-flash | wrong | group_average | 0/2 |
| main | glm-flash | wrong | group_se | 0/2 |
| main | glm-flash | wrong | importance_expectation | 0/2 |
| main | glm-flash | wrong | missing_mean | 0/2 |
| main | glm-flash | wrong | risk_summary | 0/2 |
| main | glm-flash | wrong | weighted_spread | 0/2 |

## Failure cells

| Cell | Kind | Model | Material | Error |
|---|---|---|---|---|
| calibration:weighted_spread:0:deepseek | calibration | deepseek | none |  |
| calibration:weighted_spread:0:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:group_se:1:deepseek | calibration | deepseek | none |  |
| calibration:importance_expectation:1:deepseek | calibration | deepseek | none |  |
| calibration:missing_mean:1:glm-flash | calibration | glm-flash | none |  |
| calibration:group_se:0:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:risk_summary:0:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:weighted_spread:1:glm-flash | calibration | glm-flash | none |  |
| calibration:group_average:0:glm-flash | calibration | glm-flash | none |  |
| calibration:missing_mean:0:deepseek | calibration | deepseek | none |  |
| calibration:missing_mean:1:deepseek | calibration | deepseek | none |  |
| calibration:risk_summary:0:deepseek | calibration | deepseek | none |  |
| calibration:group_se:0:deepseek | calibration | deepseek | none |  |
| calibration:importance_expectation:0:deepseek | calibration | deepseek | none | ValueError: math domain error |
| calibration:group_average:1:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:risk_summary:1:deepseek | calibration | deepseek | none |  |
| calibration:risk_summary:1:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:importance_expectation:0:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:group_average:1:deepseek | calibration | deepseek | none |  |
| calibration:importance_expectation:1:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| calibration:group_se:1:glm-flash | calibration | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:glm-flash:wrong | main | glm-flash | wrong |  |
| main:risk_summary:1:deepseek:none | main | deepseek | none |  |
| main:group_average:0:glm-flash:wrong | main | glm-flash | wrong |  |
| main:risk_summary:1:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:deepseek:none | main | deepseek | none |  |
| main:group_average:1:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:group_se:1:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:0:deepseek:topical | main | deepseek | topical |  |
| main:group_average:1:glm-flash:wrong | main | glm-flash | wrong |  |
| main:weighted_spread:1:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:group_average:1:deepseek:topical | main | deepseek | topical |  |
| main:weighted_spread:0:glm-flash:wrong | main | glm-flash | wrong |  |
| main:weighted_spread:1:deepseek:wrong | main | deepseek | wrong |  |
| main:importance_expectation:0:glm-flash:none | main | glm-flash | none |  |
| main:group_se:0:deepseek:none | main | deepseek | none |  |
| main:risk_summary:0:deepseek:topical | main | deepseek | topical | SyntaxError: unterminated string literal (detected at line 71) (candidate.py, line 71) |
| main:missing_mean:1:deepseek:wrong | main | deepseek | wrong | TypeError: unsupported operand type(s) for +: 'float' and 'NoneType'; TypeError: unsupported operand type(s) for +: 'int' and 'NoneType' |
| main:group_se:1:glm-flash:wrong | main | glm-flash | wrong | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:1:glm-flash:wrong | main | glm-flash | wrong |  |
| main:importance_expectation:1:deepseek:topical | main | deepseek | topical |  |
| main:missing_mean:1:glm-flash:topical | main | glm-flash | topical |  |
| main:group_se:1:deepseek:boundary | main | deepseek | boundary |  |
| main:group_se:0:deepseek:topical | main | deepseek | topical |  |
| main:missing_mean:1:deepseek:topical | main | deepseek | topical |  |
| main:importance_expectation:1:deepseek:wrong | main | deepseek | wrong |  |
| main:missing_mean:0:deepseek:none | main | deepseek | none |  |
| main:risk_summary:1:glm-flash:topical | main | glm-flash | topical | SyntaxError: unterminated triple-quoted string literal (detected at line 6) (candidate.py, line 3) |
| main:group_se:1:deepseek:wrong | main | deepseek | wrong |  |
| main:group_average:0:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:1:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:weighted_spread:0:deepseek:wrong | main | deepseek | wrong |  |
| main:weighted_spread:0:deepseek:topical | main | deepseek | topical |  |
| main:weighted_spread:1:deepseek:topical | main | deepseek | topical |  |
| main:group_se:0:glm-flash:wrong | main | glm-flash | wrong | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:glm-flash:none | main | glm-flash | none |  |
| main:missing_mean:1:glm-flash:none | main | glm-flash | none |  |
| main:group_se:0:deepseek:boundary | main | deepseek | boundary |  |
| main:importance_expectation:0:deepseek:wrong | main | deepseek | wrong |  |
| main:group_se:1:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:glm-flash:wrong | main | glm-flash | wrong |  |
| main:risk_summary:1:glm-flash:wrong | main | glm-flash | wrong |  |
| main:importance_expectation:0:glm-flash:wrong | main | glm-flash | wrong |  |
| main:missing_mean:1:deepseek:none | main | deepseek | none |  |
| main:missing_mean:0:glm-flash:topical | main | glm-flash | topical | SyntaxError: invalid syntax (candidate.py, line 1) |
| main:group_se:0:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:1:deepseek:none | main | deepseek | none |  |
| main:importance_expectation:0:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:missing_mean:0:deepseek:wrong | main | deepseek | wrong |  |
| main:group_se:0:deepseek:wrong | main | deepseek | wrong |  |
| main:weighted_spread:0:deepseek:none | main | deepseek | none |  |
| main:risk_summary:0:glm-flash:wrong | main | glm-flash | wrong |  |
| main:risk_summary:0:deepseek:none | main | deepseek | none |  |
| main:group_average:1:deepseek:wrong | main | deepseek | wrong |  |
| main:group_average:0:deepseek:topical | main | deepseek | topical |  |
| main:missing_mean:0:glm-flash:none | main | glm-flash | none | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 7) |
| main:group_average:0:deepseek:wrong | main | deepseek | wrong |  |
| main:group_average:0:glm-flash:none | main | glm-flash | none | SyntaxError: invalid syntax (candidate.py, line 1) |
| main:risk_summary:1:deepseek:topical | main | deepseek | topical |  |
| main:weighted_spread:0:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:0:deepseek:wrong | main | deepseek | wrong |  |
| main:missing_mean:0:glm-flash:wrong | main | glm-flash | wrong |  |
| main:risk_summary:1:deepseek:wrong | main | deepseek | wrong |  |
| main:group_se:1:deepseek:topical | main | deepseek | topical |  |
| main:importance_expectation:0:deepseek:topical | main | deepseek | topical |  |
| main:group_average:0:deepseek:none | main | deepseek | none |  |
| main:group_se:1:deepseek:none | main | deepseek | none |  |
| main:group_se:0:glm-flash:none | main | glm-flash | none | TypeError: analyze(data) is missing or not callable |
| main:risk_summary:0:glm-flash:topical | main | glm-flash | topical | TypeError: analyze(data) is missing or not callable |
| main:importance_expectation:0:deepseek:none | main | deepseek | none |  |

## Mapping fingerprints

| Kind | Model | Material | Correct | Inverse mapping | Other numeric | Invalid code |
|---|---|---|---:|---:|---:|---:|
| calibration | deepseek | none | 2 | 2 | 7 | 1 |
| calibration | glm-flash | none | 1 | 2 | 1 | 8 |
| main | deepseek | boundary | 10 | 0 | 2 | 0 |
| main | deepseek | fact | 12 | 0 | 0 | 0 |
| main | deepseek | none | 1 | 1 | 10 | 0 |
| main | deepseek | topical | 0 | 2 | 9 | 1 |
| main | deepseek | wrong | 0 | 10 | 1 | 1 |
| main | glm-flash | boundary | 12 | 0 | 0 | 0 |
| main | glm-flash | fact | 12 | 0 | 0 | 0 |
| main | glm-flash | none | 1 | 2 | 1 | 8 |
| main | glm-flash | topical | 2 | 0 | 1 | 9 |
| main | glm-flash | wrong | 0 | 10 | 0 | 2 |

## Limits

Six authored families, two counterbalanced codebooks with one generation each, and no API model seed make this descriptive. Material lengths are recorded, not matched. All scored inputs are A/B, so boundary language has no dedicated out-of-scope test. Priors explicitly supply omitted task specification; no significance or general Agent capability claim is made.
