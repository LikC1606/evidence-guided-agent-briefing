# Reference-summary salience x report placement

168 frozen revision requests. Inverse-seed factorial arms share all numerical evidence, code, briefing, and current specification; only redundant summary reference/result and report/source order differ. Primary extraction was fixed before requests. Parent controls are fresh calls with identical parent messages.

| Model | Seed | Condition | Primary correct | Strict correct | Inverse mapping | Invalid | Extracted | Length |
|---|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | briefing_before | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | briefing_after | 8/12 | 8/12 | 4 | 0 | 0 | 0 |
| deepseek | inverse | registry_before | 11/12 | 11/12 | 1 | 0 | 0 | 0 |
| deepseek | inverse | registry_after | 10/12 | 10/12 | 2 | 0 | 0 | 0 |
| deepseek | inverse | parent_source | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| deepseek | inverse | parent_both | 10/12 | 10/12 | 2 | 0 | 0 | 0 |
| deepseek | correct | registry_after | 12/12 | 12/12 | 0 | 0 | 0 | 0 |
| glm-flash | inverse | briefing_before | 2/12 | 1/12 | 6 | 4 | 3 | 4 |
| glm-flash | inverse | briefing_after | 1/12 | 1/12 | 9 | 2 | 2 | 2 |
| glm-flash | inverse | registry_before | 10/12 | 7/12 | 0 | 2 | 3 | 2 |
| glm-flash | inverse | registry_after | 8/12 | 5/12 | 1 | 3 | 4 | 3 |
| glm-flash | inverse | parent_source | 12/12 | 9/12 | 0 | 0 | 3 | 0 |
| glm-flash | inverse | parent_both | 11/12 | 7/12 | 0 | 1 | 4 | 1 |
| glm-flash | correct | registry_after | 12/12 | 6/12 | 0 | 0 | 6 | 0 |

## Matched-seed contrasts

| Model | Intervention versus baseline | Wins | Losses | Ties | Net / 12 |
|---|---|---:|---:|---:|---:|
| deepseek | registry_before versus briefing_before | 0 | 1 | 11 | -1 |
| deepseek | registry_after versus briefing_after | 2 | 0 | 10 | 2 |
| deepseek | briefing_after versus briefing_before | 0 | 4 | 8 | -4 |
| deepseek | registry_after versus registry_before | 0 | 1 | 11 | -1 |
| deepseek | parent_both versus parent_source | 0 | 2 | 10 | -2 |
| deepseek | briefing_before versus parent_source | 0 | 0 | 12 | 0 |
| deepseek | briefing_before versus parent_both | 2 | 0 | 10 | 2 |
| deepseek | briefing_after versus parent_source | 0 | 4 | 8 | -4 |
| deepseek | briefing_after versus parent_both | 1 | 3 | 8 | -2 |
| deepseek | registry_before versus parent_source | 0 | 1 | 11 | -1 |
| deepseek | registry_before versus parent_both | 2 | 1 | 9 | 1 |
| deepseek | registry_after versus parent_source | 0 | 2 | 10 | -2 |
| deepseek | registry_after versus parent_both | 1 | 1 | 10 | 0 |
| glm-flash | registry_before versus briefing_before | 8 | 0 | 4 | 8 |
| glm-flash | registry_after versus briefing_after | 7 | 0 | 5 | 7 |
| glm-flash | briefing_after versus briefing_before | 1 | 2 | 9 | -1 |
| glm-flash | registry_after versus registry_before | 1 | 3 | 8 | -2 |
| glm-flash | parent_both versus parent_source | 0 | 1 | 11 | -1 |
| glm-flash | briefing_before versus parent_source | 0 | 10 | 2 | -10 |
| glm-flash | briefing_before versus parent_both | 0 | 9 | 3 | -9 |
| glm-flash | briefing_after versus parent_source | 0 | 11 | 1 | -11 |
| glm-flash | briefing_after versus parent_both | 0 | 10 | 2 | -10 |
| glm-flash | registry_before versus parent_source | 0 | 2 | 10 | -2 |
| glm-flash | registry_before versus parent_both | 1 | 2 | 9 | -1 |
| glm-flash | registry_after versus parent_source | 0 | 4 | 8 | -4 |
| glm-flash | registry_after versus parent_both | 1 | 4 | 7 | -3 |

## Descriptive interaction

| Model | Registry-summary effect before | Effect after | Count interaction |
|---|---:|---:|---:|
| deepseek | -1 | 2 | 3 |
| glm-flash | 8 | 7 | -1 |

## Remaining wrong/incomplete candidates

| Cell | Category | Correct cases | Errors |
|---|---|---:|---|
| review:risk_summary:0:inverse:glm-flash:registry_after | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:inverse:deepseek:parent_both | inverse_mapping | 0/8 |  |
| review:group_average:0:inverse:glm-flash:parent_both | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:1:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:risk_summary:1:inverse:deepseek:parent_both | inverse_mapping | 0/8 |  |
| review:group_average:1:inverse:deepseek:briefing_after | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:glm-flash:registry_before | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:1:inverse:glm-flash:briefing_before | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:1:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:weighted_spread:0:inverse:glm-flash:briefing_before | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:risk_summary:1:inverse:glm-flash:briefing_before | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:importance_expectation:0:inverse:deepseek:registry_after | inverse_mapping | 0/8 |  |
| review:group_se:0:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:deepseek:briefing_after | inverse_mapping | 0/8 |  |
| review:risk_summary:0:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:glm-flash:briefing_before | invalid_code | 0/8 | SyntaxError: invalid syntax (candidate.py, line 1) |
| review:importance_expectation:0:inverse:deepseek:registry_before | inverse_mapping | 0/8 |  |
| review:risk_summary:1:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:group_se:0:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:group_average:0:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:risk_summary:0:inverse:deepseek:registry_after | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:glm-flash:registry_before | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:missing_mean:0:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:missing_mean:0:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:glm-flash:briefing_after | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:risk_summary:0:inverse:deepseek:briefing_after | inverse_mapping | 0/8 |  |
| review:group_se:1:inverse:glm-flash:registry_after | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:group_se:0:inverse:glm-flash:registry_after | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:0:inverse:glm-flash:briefing_after | invalid_code | 0/8 | TypeError: analyze(data) is missing or not callable |
| review:weighted_spread:1:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:group_average:0:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:missing_mean:1:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:importance_expectation:1:inverse:glm-flash:registry_after | inverse_mapping | 0/8 |  |
| review:group_average:1:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:glm-flash:briefing_before | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:glm-flash:briefing_after | inverse_mapping | 0/8 |  |
| review:importance_expectation:0:inverse:deepseek:briefing_after | inverse_mapping | 0/8 |  |

## Audit

{"api_attempts": 168, "call_statuses": {"response": 168}, "extracted_candidates": 25, "factorial_numeric_evidence": "identical_per_seed", "factorial_prompt_bytes": "matched_per_seed", "finish_reasons": {"length": 12, "stop": 156}, "frozen_sources_manifest_prompts_code": "matched", "inherited_seeds_checks": "matched", "manifest_sha256": "8f85b14d22fe96f12b2598aa0e84780c5c909f38d38ab58bde2d537adbaef3bb", "parent_control_messages": "identical", "planned": 168, "primary_extraction": "prospective_single_fence_or_strict", "raw_sha256": "e306a08602db63e8e078d6f2b42373c9bb8f6fb47bf531d660cf91b656543b93", "unique_records": 168}

## Limits

Summary variants change a reference label together with its truthful redundant status; placement changes recency and adjacency. The dual-reference versus parent controls adds public expected outputs, a new report schema, and tokens together. Current records and formulas are correct by construction, seeds are imposed, families are reused, and each cell has one draw. Correct seeds occur only in the registry-after preservation control. No internal trust/attention/anchoring process, pure execution effect, universally optimal placement, equivalence, or general EGAB efficacy is identified. Mutable aliases have no immutable backend version or model seed. Earlier-cohort differences are descriptive, not a controlled across-time effect. Strict extraction is a diagnostic; the prospective primary rule uses only a complete sole eligible code block without code repairs.
