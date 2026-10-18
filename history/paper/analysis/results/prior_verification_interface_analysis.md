# Verification-interface sensitivity and information boundary

This analysis was added after observing a prose-plus-code response during the run. The frozen strict interface and primary scores remain unchanged. Only one complete Python/py/unlabelled fenced code block is extracted; candidates with zero or multiple eligible blocks are untouched. No code is repaired, and no model is called. Eligible extractions are executed against the same host checks.

| Model | Seed | Condition | Strict correct | Single-fence correct | Strict inverse | Single-fence inverse | Replayed | Length terminated |
|---|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | correct | review_only | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | brief_check | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | independent_spec | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | correct | both | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | review_only | 0/12 | 0/12 | 12 | 12 | 0 | 0 |
| deepseek | inverse | brief_check | 0/12 | 0/12 | 12 | 12 | 0 | 0 |
| deepseek | inverse | independent_spec | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | both | 8/12 | 8/12 | 4 | 4 | 0 | 0 |
| glm-flash | correct | review_only | 3/12 | 12/12 | 0 | 0 | 9 | 0 |
| glm-flash | correct | brief_check | 3/12 | 12/12 | 0 | 0 | 9 | 0 |
| glm-flash | correct | independent_spec | 4/12 | 12/12 | 0 | 0 | 8 | 0 |
| glm-flash | correct | both | 4/12 | 12/12 | 0 | 0 | 8 | 0 |
| glm-flash | inverse | review_only | 0/12 | 0/12 | 7 | 12 | 5 | 0 |
| glm-flash | inverse | brief_check | 0/12 | 0/12 | 1 | 12 | 11 | 0 |
| glm-flash | inverse | independent_spec | 8/12 | 12/12 | 0 | 0 | 4 | 0 |
| glm-flash | inverse | both | 10/12 | 11/12 | 0 | 0 | 1 | 1 |

## Matched-seed sensitivity contrasts

| Model | Seed | Intervention versus baseline | Strict net | Single-fence wins | Losses | Ties | Net / 12 |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | correct | brief_check versus review_only | 0 | 0 | 0 | 12 | 0 |
| deepseek | correct | both versus independent_spec | 0 | 0 | 0 | 12 | 0 |
| deepseek | correct | independent_spec versus review_only | 0 | 0 | 0 | 12 | 0 |
| deepseek | correct | both versus brief_check | 0 | 0 | 0 | 12 | 0 |
| deepseek | inverse | brief_check versus review_only | 0 | 0 | 0 | 12 | 0 |
| deepseek | inverse | both versus independent_spec | -4 | 0 | 4 | 8 | -4 |
| deepseek | inverse | independent_spec versus review_only | 12 | 12 | 0 | 0 | 12 |
| deepseek | inverse | both versus brief_check | 8 | 8 | 0 | 4 | 8 |
| glm-flash | correct | brief_check versus review_only | 0 | 0 | 0 | 12 | 0 |
| glm-flash | correct | both versus independent_spec | 0 | 0 | 0 | 12 | 0 |
| glm-flash | correct | independent_spec versus review_only | 1 | 0 | 0 | 12 | 0 |
| glm-flash | correct | both versus brief_check | 1 | 0 | 0 | 12 | 0 |
| glm-flash | inverse | brief_check versus review_only | 0 | 0 | 0 | 12 | 0 |
| glm-flash | inverse | both versus independent_spec | 2 | 0 | 1 | 11 | -1 |
| glm-flash | inverse | independent_spec versus review_only | 8 | 12 | 0 | 0 | 12 |
| glm-flash | inverse | both versus brief_check | 10 | 11 | 0 | 1 | 11 |

## Remaining source-present failures

| Cell | Strict class | Single-fence class | Correct cases | Length terminated |
|---|---|---|---:|---:|
| review:missing_mean:0:inverse:deepseek:both | inverse_mapping | inverse_mapping | 0/8 | 0 |
| review:missing_mean:1:inverse:glm-flash:both | invalid_code | invalid_code | 0/8 | 1 |
| review:risk_summary:1:inverse:deepseek:both | inverse_mapping | inverse_mapping | 0/8 | 0 |
| review:risk_summary:0:inverse:deepseek:both | inverse_mapping | inverse_mapping | 0/8 | 0 |
| review:group_se:1:inverse:deepseek:both | inverse_mapping | inverse_mapping | 0/8 | 0 |

## Replay cells

| Cell | Strict class | Single-fence class |
|---|---|---|
| review:risk_summary:1:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:group_se:1:correct:glm-flash:both | invalid_code | correct_mapping |
| review:missing_mean:0:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:group_se:1:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:weighted_spread:1:inverse:glm-flash:review_only | invalid_code | inverse_mapping |
| review:weighted_spread:0:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:importance_expectation:1:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:risk_summary:1:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:risk_summary:1:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:importance_expectation:1:inverse:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:weighted_spread:1:correct:glm-flash:both | invalid_code | correct_mapping |
| review:risk_summary:0:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:missing_mean:0:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:group_se:1:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:weighted_spread:1:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:missing_mean:0:inverse:glm-flash:review_only | invalid_code | inverse_mapping |
| review:importance_expectation:0:inverse:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:importance_expectation:0:correct:glm-flash:both | invalid_code | correct_mapping |
| review:missing_mean:1:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:missing_mean:1:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:group_se:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:group_average:1:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:group_se:0:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:weighted_spread:0:inverse:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:importance_expectation:0:inverse:glm-flash:both | invalid_code | correct_mapping |
| review:risk_summary:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:group_average:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:risk_summary:1:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:risk_summary:0:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:risk_summary:1:inverse:glm-flash:review_only | invalid_code | inverse_mapping |
| review:group_average:1:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:risk_summary:1:correct:glm-flash:both | invalid_code | correct_mapping |
| review:group_se:0:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:importance_expectation:0:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:group_average:0:correct:glm-flash:both | invalid_code | correct_mapping |
| review:missing_mean:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:risk_summary:0:inverse:glm-flash:review_only | invalid_code | inverse_mapping |
| review:group_se:1:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:missing_mean:1:inverse:glm-flash:review_only | invalid_code | inverse_mapping |
| review:importance_expectation:1:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:importance_expectation:0:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:risk_summary:0:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:missing_mean:0:inverse:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:missing_mean:0:correct:glm-flash:both | invalid_code | correct_mapping |
| review:missing_mean:1:correct:glm-flash:both | invalid_code | correct_mapping |
| review:weighted_spread:0:correct:glm-flash:review_only | invalid_code | correct_mapping |
| review:importance_expectation:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:importance_expectation:1:correct:glm-flash:both | invalid_code | correct_mapping |
| review:weighted_spread:0:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:weighted_spread:1:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:weighted_spread:1:inverse:glm-flash:brief_check | invalid_code | inverse_mapping |
| review:weighted_spread:0:correct:glm-flash:independent_spec | invalid_code | correct_mapping |
| review:group_average:1:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:importance_expectation:1:correct:glm-flash:brief_check | invalid_code | correct_mapping |
| review:missing_mean:1:correct:glm-flash:independent_spec | invalid_code | correct_mapping |

## Verification depends on what the check tests

For every working codebook, the source-absent correct-seed prompt is exactly the same as an inverse-seed prompt with the opposite true target. Input data, formulas, candidate code, and briefing-check outputs are identical; all true hidden targets differ. This is verified for 24 prompt pairs. All 48 briefing probes pass, while all 96 hidden outputs from inverse seeds are wrong for the requested convention before review.

Let K be the true codebook and B the fixed working brief. Condition on the same visible records and candidate code C(B). A brief-derived report T(B,C,X) is identical under K=0 and K=1. The reviewer therefore receives the same context in both worlds. For any emitted function, the two all-hidden-correct indicators sum to at most one; averaging under the same output distribution gives an expected balanced success rate at most 1/2. Finite draws can exceed that bound. Source records change the context by providing K, so the indistinguishability premise no longer holds; this alone does not guarantee correct use of the record.

This is a task-identifiability result under the constructed pair, not an assertion that execution checks never help. Checks can test implementation against a specified convention while remaining unable to decide whether that convention is the requested one. The report explicitly states its working-brief criterion, so behavior does not measure belief in falsely claimed independent validation. Actual source effects combine additional specification, source label, and context placement. No psychological anchoring or general verification effect is identified.

## Audit

{"aggregate_sha256": "5250d5f87f4819ae065e3a202479bf87f516102a3468bda444d9c774be04d69c", "analysis_source_sha256": "a8d8097b3835fab3ab044c342b30ed5de162bdb977a3ac938c57231443f87f17", "brief_derived_public_passes": 48, "identical_prompt_opposite_target_pairs": 24, "inverse_seed_hidden_errors": 96, "manifest_sha256": "6fdc470ebfc0e4dc091b58370f50e0bd8a2f2332fd1ffea198be7737357ac06b", "normalized_correct": 139, "post_hoc_replayed_candidates": 55, "raw_sha256": "0a7b2990c4fa3bc0f397361b64f6264964c60c5a339341937ee63407369687fd", "strict_correct": 100}
