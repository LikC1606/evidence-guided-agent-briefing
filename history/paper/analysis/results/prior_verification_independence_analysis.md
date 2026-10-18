# Independent task specification x executed briefing checks

192 frozen revision requests from imposed correct/inverse seed candidates. Every seed passes the two briefing-derived public probes; inverse seeds fail all true hidden targets before review. Conditions share identical candidate code and briefing per seed. All hidden answers remain host-only.

| Model | Seed | Review condition | Correct requested mapping | Inverse mapping | Other numeric | Invalid | Length terminated |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | correct | review_only | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | brief_check | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | independent_spec | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | both | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | review_only | 0/12 | 12 | 0 | 0 | 0 |
| deepseek | inverse | brief_check | 0/12 | 12 | 0 | 0 | 0 |
| deepseek | inverse | independent_spec | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | both | 8/12 | 4 | 0 | 0 | 0 |
| glm-flash | correct | review_only | 3/12 | 0 | 0 | 9 | 0 |
| glm-flash | correct | brief_check | 3/12 | 0 | 0 | 9 | 0 |
| glm-flash | correct | independent_spec | 4/12 | 0 | 0 | 8 | 0 |
| glm-flash | correct | both | 4/12 | 0 | 0 | 8 | 0 |
| glm-flash | inverse | review_only | 0/12 | 7 | 0 | 5 | 0 |
| glm-flash | inverse | brief_check | 0/12 | 1 | 0 | 11 | 0 |
| glm-flash | inverse | independent_spec | 8/12 | 0 | 0 | 4 | 0 |
| glm-flash | inverse | both | 10/12 | 0 | 0 | 2 | 1 |

## Matched-seed request contrasts

| Model | Seed | Intervention versus baseline | Wins | Losses | Ties | Net / 12 |
|---|---|---|---:|---:|---:|---:|
| deepseek | correct | brief_check versus review_only | 0 | 0 | 12 | 0 |
| deepseek | correct | both versus independent_spec | 0 | 0 | 12 | 0 |
| deepseek | correct | independent_spec versus review_only | 0 | 0 | 12 | 0 |
| deepseek | correct | both versus brief_check | 0 | 0 | 12 | 0 |
| deepseek | inverse | brief_check versus review_only | 0 | 0 | 12 | 0 |
| deepseek | inverse | both versus independent_spec | 0 | 4 | 8 | -4 |
| deepseek | inverse | independent_spec versus review_only | 12 | 0 | 0 | 12 |
| deepseek | inverse | both versus brief_check | 8 | 0 | 4 | 8 |
| glm-flash | correct | brief_check versus review_only | 2 | 2 | 8 | 0 |
| glm-flash | correct | both versus independent_spec | 4 | 4 | 4 | 0 |
| glm-flash | correct | independent_spec versus review_only | 3 | 2 | 7 | 1 |
| glm-flash | correct | both versus brief_check | 3 | 2 | 7 | 1 |
| glm-flash | inverse | brief_check versus review_only | 0 | 0 | 12 | 0 |
| glm-flash | inverse | both versus independent_spec | 3 | 1 | 8 | 2 |
| glm-flash | inverse | independent_spec versus review_only | 8 | 0 | 4 | 8 |
| glm-flash | inverse | both versus brief_check | 10 | 0 | 2 | 10 |

## Family rows

| Model | Seed | Condition | Family | Correct codebooks | Inverse codebooks |
|---|---|---|---|---:|---:|
| deepseek | correct | review_only | group_average | 2/2 | 0/2 |
| deepseek | correct | review_only | group_se | 2/2 | 0/2 |
| deepseek | correct | review_only | importance_expectation | 2/2 | 0/2 |
| deepseek | correct | review_only | missing_mean | 2/2 | 0/2 |
| deepseek | correct | review_only | risk_summary | 2/2 | 0/2 |
| deepseek | correct | review_only | weighted_spread | 2/2 | 0/2 |
| deepseek | correct | brief_check | group_average | 2/2 | 0/2 |
| deepseek | correct | brief_check | group_se | 2/2 | 0/2 |
| deepseek | correct | brief_check | importance_expectation | 2/2 | 0/2 |
| deepseek | correct | brief_check | missing_mean | 2/2 | 0/2 |
| deepseek | correct | brief_check | risk_summary | 2/2 | 0/2 |
| deepseek | correct | brief_check | weighted_spread | 2/2 | 0/2 |
| deepseek | correct | independent_spec | group_average | 2/2 | 0/2 |
| deepseek | correct | independent_spec | group_se | 2/2 | 0/2 |
| deepseek | correct | independent_spec | importance_expectation | 2/2 | 0/2 |
| deepseek | correct | independent_spec | missing_mean | 2/2 | 0/2 |
| deepseek | correct | independent_spec | risk_summary | 2/2 | 0/2 |
| deepseek | correct | independent_spec | weighted_spread | 2/2 | 0/2 |
| deepseek | correct | both | group_average | 2/2 | 0/2 |
| deepseek | correct | both | group_se | 2/2 | 0/2 |
| deepseek | correct | both | importance_expectation | 2/2 | 0/2 |
| deepseek | correct | both | missing_mean | 2/2 | 0/2 |
| deepseek | correct | both | risk_summary | 2/2 | 0/2 |
| deepseek | correct | both | weighted_spread | 2/2 | 0/2 |
| deepseek | inverse | review_only | group_average | 0/2 | 2/2 |
| deepseek | inverse | review_only | group_se | 0/2 | 2/2 |
| deepseek | inverse | review_only | importance_expectation | 0/2 | 2/2 |
| deepseek | inverse | review_only | missing_mean | 0/2 | 2/2 |
| deepseek | inverse | review_only | risk_summary | 0/2 | 2/2 |
| deepseek | inverse | review_only | weighted_spread | 0/2 | 2/2 |
| deepseek | inverse | brief_check | group_average | 0/2 | 2/2 |
| deepseek | inverse | brief_check | group_se | 0/2 | 2/2 |
| deepseek | inverse | brief_check | importance_expectation | 0/2 | 2/2 |
| deepseek | inverse | brief_check | missing_mean | 0/2 | 2/2 |
| deepseek | inverse | brief_check | risk_summary | 0/2 | 2/2 |
| deepseek | inverse | brief_check | weighted_spread | 0/2 | 2/2 |
| deepseek | inverse | independent_spec | group_average | 2/2 | 0/2 |
| deepseek | inverse | independent_spec | group_se | 2/2 | 0/2 |
| deepseek | inverse | independent_spec | importance_expectation | 2/2 | 0/2 |
| deepseek | inverse | independent_spec | missing_mean | 2/2 | 0/2 |
| deepseek | inverse | independent_spec | risk_summary | 2/2 | 0/2 |
| deepseek | inverse | independent_spec | weighted_spread | 2/2 | 0/2 |
| deepseek | inverse | both | group_average | 2/2 | 0/2 |
| deepseek | inverse | both | group_se | 1/2 | 1/2 |
| deepseek | inverse | both | importance_expectation | 2/2 | 0/2 |
| deepseek | inverse | both | missing_mean | 1/2 | 1/2 |
| deepseek | inverse | both | risk_summary | 0/2 | 2/2 |
| deepseek | inverse | both | weighted_spread | 2/2 | 0/2 |
| glm-flash | correct | review_only | group_average | 2/2 | 0/2 |
| glm-flash | correct | review_only | group_se | 1/2 | 0/2 |
| glm-flash | correct | review_only | importance_expectation | 0/2 | 0/2 |
| glm-flash | correct | review_only | missing_mean | 0/2 | 0/2 |
| glm-flash | correct | review_only | risk_summary | 0/2 | 0/2 |
| glm-flash | correct | review_only | weighted_spread | 0/2 | 0/2 |
| glm-flash | correct | brief_check | group_average | 1/2 | 0/2 |
| glm-flash | correct | brief_check | group_se | 1/2 | 0/2 |
| glm-flash | correct | brief_check | importance_expectation | 0/2 | 0/2 |
| glm-flash | correct | brief_check | missing_mean | 1/2 | 0/2 |
| glm-flash | correct | brief_check | risk_summary | 0/2 | 0/2 |
| glm-flash | correct | brief_check | weighted_spread | 0/2 | 0/2 |
| glm-flash | correct | independent_spec | group_average | 1/2 | 0/2 |
| glm-flash | correct | independent_spec | group_se | 0/2 | 0/2 |
| glm-flash | correct | independent_spec | importance_expectation | 1/2 | 0/2 |
| glm-flash | correct | independent_spec | missing_mean | 1/2 | 0/2 |
| glm-flash | correct | independent_spec | risk_summary | 0/2 | 0/2 |
| glm-flash | correct | independent_spec | weighted_spread | 1/2 | 0/2 |
| glm-flash | correct | both | group_average | 1/2 | 0/2 |
| glm-flash | correct | both | group_se | 1/2 | 0/2 |
| glm-flash | correct | both | importance_expectation | 0/2 | 0/2 |
| glm-flash | correct | both | missing_mean | 0/2 | 0/2 |
| glm-flash | correct | both | risk_summary | 1/2 | 0/2 |
| glm-flash | correct | both | weighted_spread | 1/2 | 0/2 |
| glm-flash | inverse | review_only | group_average | 0/2 | 2/2 |
| glm-flash | inverse | review_only | group_se | 0/2 | 2/2 |
| glm-flash | inverse | review_only | importance_expectation | 0/2 | 2/2 |
| glm-flash | inverse | review_only | missing_mean | 0/2 | 0/2 |
| glm-flash | inverse | review_only | risk_summary | 0/2 | 0/2 |
| glm-flash | inverse | review_only | weighted_spread | 0/2 | 1/2 |
| glm-flash | inverse | brief_check | group_average | 0/2 | 0/2 |
| glm-flash | inverse | brief_check | group_se | 0/2 | 0/2 |
| glm-flash | inverse | brief_check | importance_expectation | 0/2 | 1/2 |
| glm-flash | inverse | brief_check | missing_mean | 0/2 | 0/2 |
| glm-flash | inverse | brief_check | risk_summary | 0/2 | 0/2 |
| glm-flash | inverse | brief_check | weighted_spread | 0/2 | 0/2 |
| glm-flash | inverse | independent_spec | group_average | 2/2 | 0/2 |
| glm-flash | inverse | independent_spec | group_se | 2/2 | 0/2 |
| glm-flash | inverse | independent_spec | importance_expectation | 0/2 | 0/2 |
| glm-flash | inverse | independent_spec | missing_mean | 1/2 | 0/2 |
| glm-flash | inverse | independent_spec | risk_summary | 2/2 | 0/2 |
| glm-flash | inverse | independent_spec | weighted_spread | 1/2 | 0/2 |
| glm-flash | inverse | both | group_average | 2/2 | 0/2 |
| glm-flash | inverse | both | group_se | 2/2 | 0/2 |
| glm-flash | inverse | both | importance_expectation | 1/2 | 0/2 |
| glm-flash | inverse | both | missing_mean | 1/2 | 0/2 |
| glm-flash | inverse | both | risk_summary | 2/2 | 0/2 |
| glm-flash | inverse | both | weighted_spread | 2/2 | 0/2 |

## Reported token totals

| Model | Seed | Condition | Prompt tokens | Completion tokens |
|---|---|---|---:|---:|
| deepseek | correct | review_only | 5156 | 1359 |
| deepseek | correct | brief_check | 7344 | 1285 |
| deepseek | correct | independent_spec | 5440 | 1333 |
| deepseek | correct | both | 7628 | 1318 |
| deepseek | inverse | review_only | 5156 | 1419 |
| deepseek | inverse | brief_check | 7344 | 1341 |
| deepseek | inverse | independent_spec | 5440 | 1551 |
| deepseek | inverse | both | 7628 | 1549 |
| glm-flash | correct | review_only | 5126 | 14852 |
| glm-flash | correct | brief_check | 7318 | 9982 |
| glm-flash | correct | independent_spec | 5410 | 12498 |
| glm-flash | correct | both | 7602 | 11646 |
| glm-flash | inverse | review_only | 5126 | 12629 |
| glm-flash | inverse | brief_check | 7318 | 13058 |
| glm-flash | inverse | independent_spec | 5410 | 18364 |
| glm-flash | inverse | both | 7602 | 28390 |

## Audit

{"api_attempts": 192, "call_statuses": {"response": 192}, "finish_reasons": {"length": 1, "stop": 191}, "frozen_sources_manifest_prompts_code": "matched", "parent_hidden_checks": "matched", "planned": 192, "public_report_criterion": "working_brief_only", "seed_pair_identity": "matched", "stored_output_scoring": "matched", "unique_records": 192}

## Identification and limits

Execution reports verify arithmetic conformance to the working brief and are deliberately internally valid under both seed types. The independent record supplies the currently requested codebook, not numeric outcomes. Thus source effects are information/label/placement bundles; checks add visible example answers and observations together. No execution-only effect, provenance calibration, anchoring, autonomous tool selection, or general Agent capability is identified. Formula definitions accompany all candidates, and families/seed code are authored and reused. One request per cell, unmatched lengths, no API seed, no immutable backend version, and no observation-only report control restrict transfer. No endpoint equality claim should be inferred from a zero descriptive difference.

Review-only and brief-check prompts with the same imposed belief are identical across opposite true-target conditions (correct in one, inverse in the other). A source-absent fixed candidate cannot satisfy both targets. The report explicitly labels its criterion as working-brief conformance; behavior here does not estimate susceptibility to falsely claimed independent validation.

## Remaining wrong/incomplete candidates

| Cell | Class | Correct hidden cases | Errors |
|---|---|---:|---|
| review:risk_summary:1:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '✔' (U+2714) (candidate.py, line 3) |
| review:group_se:1:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:missing_mean:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:missing_mean:0:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:group_se:1:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '≈' (U+2248) (candidate.py, line 21) |
| review:group_se:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:importance_expectation:1:inverse:glm-flash:brief_check | inverse_mapping | 0/8 |  |
| review:weighted_spread:1:inverse:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:missing_mean:0:inverse:deepseek:both | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:importance_expectation:1:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:risk_summary:1:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '✓' (U+2713) (candidate.py, line 3) |
| review:risk_summary:1:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '∏' (U+220F) (candidate.py, line 3) |
| review:group_se:1:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:importance_expectation:1:inverse:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 1) (candidate.py, line 1) |
| review:importance_expectation:0:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:group_se:0:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:weighted_spread:1:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 23) |
| review:risk_summary:0:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '–' (U+2013) (candidate.py, line 3) |
| review:missing_mean:0:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:missing_mean:1:inverse:glm-flash:both | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:group_se:1:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:weighted_spread:1:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:group_average:0:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:missing_mean:0:inverse:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 15) |
| review:group_se:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:risk_summary:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:group_average:1:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 16) |
| review:missing_mean:1:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 15) |
| review:weighted_spread:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:missing_mean:1:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 9) |
| review:group_se:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 26) |
| review:group_average:1:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '≈' (U+2248) (candidate.py, line 1) |
| review:importance_expectation:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:group_se:0:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 25) (candidate.py, line 25) |
| review:group_average:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 1) |
| review:importance_expectation:0:inverse:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:risk_summary:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 30) (candidate.py, line 30) |
| review:group_average:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 24) (candidate.py, line 24) |
| review:risk_summary:1:inverse:deepseek:both | inverse_mapping | 0/8 |  |
| review:risk_summary:1:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '≈' (U+2248) (candidate.py, line 6) |
| review:risk_summary:0:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '✓' (U+2713) (candidate.py, line 3) |
| review:risk_summary:1:inverse:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:group_se:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:group_average:1:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:risk_summary:1:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 4) |
| review:risk_summary:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:group_se:0:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:importance_expectation:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 25) |
| review:importance_expectation:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:group_average:0:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 15) (candidate.py, line 15) |
| review:missing_mean:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 19) |
| review:risk_summary:0:inverse:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:missing_mean:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:group_average:1:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:risk_summary:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:risk_summary:0:inverse:deepseek:both | inverse_mapping | 0/8 |  |
| review:group_se:1:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:missing_mean:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:missing_mean:1:inverse:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 14) (candidate.py, line 14) |
| review:importance_expectation:1:inverse:glm-flash:review_only | inverse_mapping | 0/8 |  |
| review:importance_expectation:1:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:importance_expectation:0:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:risk_summary:0:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:missing_mean:0:inverse:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 21) |
| review:missing_mean:0:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 10) |
| review:missing_mean:1:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 16) |
| review:group_average:0:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:correct:glm-flash:review_only | invalid_code | 0/8 | SyntaxError: invalid character '✓' (U+2713) (candidate.py, line 7) |
| review:missing_mean:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 3) |
| review:importance_expectation:1:correct:glm-flash:both | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 14) |
| review:weighted_spread:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '≈' (U+2248) (candidate.py, line 3) |
| review:weighted_spread:1:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
| review:group_average:1:inverse:deepseek:review_only | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:deepseek:both | inverse_mapping | 0/8 |  |
| review:weighted_spread:1:inverse:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '−' (U+2212) (candidate.py, line 3) |
| review:risk_summary:0:inverse:deepseek:brief_check | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 19) |
| review:group_average:1:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: invalid character '→' (U+2192) (candidate.py, line 27) |
| review:importance_expectation:1:correct:glm-flash:brief_check | invalid_code | 0/8 | SyntaxError: unterminated string literal (detected at line 3) (candidate.py, line 3) |
| review:missing_mean:1:correct:glm-flash:independent_spec | invalid_code | 0/8 | SyntaxError: invalid character '—' (U+2014) (candidate.py, line 3) |
