# Observable output destinations

288 frozen calls; twelve identities per candidate state, model and arm, with two draws. Single-convention seeds were checked to match neither full target mapping. Reports were recomputed from actual seed execution. Inverse prompts exactly replicate the selected parent arms.

| Model | Seed | Arm | Current / 24 | Briefing / 24 | Single seed / 24 | Other | Invalid | Unknown | Strict current | Draw 0 current | Draw 1 current |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | source_s0p0 | 22 | 2 | 0 | 0 | 0 | 0 | 22 | 10 | 12 |
| deepseek | inverse | dual_s0p0 | 18 | 6 | 0 | 0 | 0 | 0 | 18 | 8 | 10 |
| deepseek | inverse | dual_s0p1 | 20 | 4 | 0 | 0 | 0 | 0 | 20 | 11 | 9 |
| deepseek | single | source_s0p0 | 23 | 0 | 0 | 0 | 1 | 0 | 23 | 12 | 11 |
| deepseek | single | dual_s0p0 | 24 | 0 | 0 | 0 | 0 | 0 | 24 | 12 | 12 |
| deepseek | single | dual_s0p1 | 23 | 1 | 0 | 0 | 0 | 0 | 22 | 12 | 11 |
| glm-flash | inverse | source_s0p0 | 24 | 0 | 0 | 0 | 0 | 0 | 11 | 12 | 12 |
| glm-flash | inverse | dual_s0p0 | 0 | 21 | 0 | 0 | 3 | 0 | 0 | 0 | 0 |
| glm-flash | inverse | dual_s0p1 | 18 | 3 | 0 | 0 | 3 | 0 | 8 | 8 | 10 |
| glm-flash | single | source_s0p0 | 15 | 0 | 0 | 0 | 9 | 0 | 10 | 7 | 8 |
| glm-flash | single | dual_s0p0 | 1 | 4 | 0 | 0 | 19 | 0 | 0 | 0 | 1 |
| glm-flash | single | dual_s0p1 | 15 | 0 | 0 | 0 | 9 | 0 | 8 | 8 | 7 |

## Paired comparisons

| Model | Seed | Contrast | Wins | Losses | Ties | Net / 24 | Invalid-length assignments | Category pairs |
|---|---|---|---:|---:|---:|---:|---|---|
| deepseek | inverse | dual_s0p0 vs source_s0p0 | 1 | 5 | 18 | -4 | [-4,-4] | {"correct_mapping -> correct_mapping": 17, "correct_mapping -> inverse_mapping": 5, "inverse_mapping -> correct_mapping": 1, "inverse_mapping -> inverse_mapping": 1} |
| deepseek | single | dual_s0p0 vs source_s0p0 | 1 | 0 | 23 | 1 | [1,1] | {"correct_mapping -> correct_mapping": 23, "invalid_code -> correct_mapping": 1} |
| deepseek | inverse | dual_s0p1 vs dual_s0p0 | 3 | 1 | 20 | 2 | [2,2] | {"correct_mapping -> correct_mapping": 17, "correct_mapping -> inverse_mapping": 1, "inverse_mapping -> correct_mapping": 3, "inverse_mapping -> inverse_mapping": 3} |
| deepseek | single | dual_s0p1 vs dual_s0p0 | 0 | 1 | 23 | -1 | [-1,-1] | {"correct_mapping -> correct_mapping": 23, "correct_mapping -> inverse_mapping": 1} |
| deepseek | inverse | dual_s0p1 vs source_s0p0 | 1 | 3 | 20 | -2 | [-2,-2] | {"correct_mapping -> correct_mapping": 19, "correct_mapping -> inverse_mapping": 3, "inverse_mapping -> correct_mapping": 1, "inverse_mapping -> inverse_mapping": 1} |
| deepseek | single | dual_s0p1 vs source_s0p0 | 1 | 1 | 22 | 0 | [0,0] | {"correct_mapping -> correct_mapping": 22, "correct_mapping -> inverse_mapping": 1, "invalid_code -> correct_mapping": 1} |
| glm-flash | inverse | dual_s0p0 vs source_s0p0 | 0 | 24 | 0 | -24 | [-24,-21] | {"correct_mapping -> invalid_code": 3, "correct_mapping -> inverse_mapping": 21} |
| glm-flash | single | dual_s0p0 vs source_s0p0 | 0 | 14 | 10 | -14 | [-23,5] | {"correct_mapping -> correct_mapping": 1, "correct_mapping -> invalid_code": 11, "correct_mapping -> inverse_mapping": 3, "invalid_code -> invalid_code": 8, "invalid_code -> inverse_mapping": 1} |
| glm-flash | inverse | dual_s0p1 vs dual_s0p0 | 18 | 0 | 6 | 18 | [15,21] | {"invalid_code -> correct_mapping": 3, "inverse_mapping -> correct_mapping": 15, "inverse_mapping -> invalid_code": 3, "inverse_mapping -> inverse_mapping": 3} |
| glm-flash | single | dual_s0p1 vs dual_s0p0 | 14 | 0 | 10 | 14 | [-5,23] | {"correct_mapping -> correct_mapping": 1, "invalid_code -> correct_mapping": 11, "invalid_code -> invalid_code": 8, "inverse_mapping -> correct_mapping": 3, "inverse_mapping -> invalid_code": 1} |
| glm-flash | inverse | dual_s0p1 vs source_s0p0 | 0 | 6 | 18 | -6 | [-6,-3] | {"correct_mapping -> correct_mapping": 18, "correct_mapping -> invalid_code": 3, "correct_mapping -> inverse_mapping": 3} |
| glm-flash | single | dual_s0p1 vs source_s0p0 | 4 | 4 | 16 | 0 | [-9,9] | {"correct_mapping -> correct_mapping": 11, "correct_mapping -> invalid_code": 4, "invalid_code -> correct_mapping": 4, "invalid_code -> invalid_code": 5} |

## Candidate-state contrast differences

| Model | Contrast | Single minus inverse / 24 | Hypothetical assignments |
|---|---|---:|---|
| deepseek | dual_s0p0 vs source_s0p0 | 5 | [5,5] |
| deepseek | dual_s0p1 vs dual_s0p0 | -3 | [-3,-3] |
| deepseek | dual_s0p1 vs source_s0p0 | 2 | [2,2] |
| glm-flash | dual_s0p0 vs source_s0p0 | 10 | [-2,29] |
| glm-flash | dual_s0p1 vs dual_s0p0 | -4 | [-26,8] |
| glm-flash | dual_s0p1 vs source_s0p0 | 6 | [-6,15] |

Hypothetical assignments hold all other categories fixed; they are not expanded-budget results, confidence intervals or population effects.

## Operational observations

| Model | Seed | Arm | Extraction changes | Length | Invalid length | Empty | Prompt tokens | Completion tokens |
|---|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | inverse | source_s0p0 | 0 | 0 | 0 | 0 | 12224 | 3268 |
| deepseek | inverse | dual_s0p0 | 0 | 0 | 0 | 0 | 18708 | 3198 |
| deepseek | inverse | dual_s0p1 | 0 | 0 | 0 | 0 | 18708 | 3194 |
| deepseek | single | source_s0p0 | 0 | 0 | 0 | 0 | 12496 | 3478 |
| deepseek | single | dual_s0p0 | 0 | 0 | 0 | 0 | 18960 | 3569 |
| deepseek | single | dual_s0p1 | 1 | 0 | 0 | 0 | 18960 | 3524 |
| glm-flash | inverse | source_s0p0 | 13 | 0 | 0 | 0 | 12164 | 46961 |
| glm-flash | inverse | dual_s0p0 | 16 | 3 | 3 | 3 | 18652 | 54625 |
| glm-flash | inverse | dual_s0p1 | 11 | 3 | 3 | 3 | 18652 | 58945 |
| glm-flash | single | source_s0p0 | 5 | 9 | 9 | 7 | 12500 | 79410 |
| glm-flash | single | dual_s0p0 | 3 | 19 | 19 | 19 | 18924 | 93322 |
| glm-flash | single | dual_s0p1 | 7 | 9 | 9 | 9 | 18924 | 69327 |

## Audit

{"acceptance_evidence": "identical_per_seed", "api_attempts": 288, "call_statuses": {"response": 288}, "extracted_candidates": 56, "finish_reasons": {"length": 43, "stop": 245}, "frozen_sources_manifest_prompts_code": "matched", "inverse_prompts": "identical_to_parent", "manifest_sha256": "68b38247471f7e6e989f47b009bd997734c9878926585caab1c4a51f1d671122", "planned": 288, "raw_sha256": "3e149ecfaea725e04953c87366eaaba71bea337d9b1b1eb60060828c2d2e42d9", "report_observations": "reexecuted_from_actual_candidate", "single_seed_checked": "valid_4_current_4_briefing_neither_full_mapping", "unique_records": 288}

## Limits

For single seeds, full briefing output differs observably from initial numerical behavior. This does not identify internal target selection or which supplied text caused the output. Candidate-state contrasts bundle code, correction burden, observations and check status. Inverse candidate and briefing still coincide. Finite probe equivalence is not all-input equivalence. Imposed errors, reused authored families, correct sources, two draws, budgets and mutable aliases limit transfer. No implemented EGAB gain is measured.
