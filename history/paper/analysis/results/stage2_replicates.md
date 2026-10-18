# Stage-2/Stage-3 Replicate Stability

Both stages use the same 16-task cohort and six-arm protocol. Replicates are summarized separately; task is the inferential unit.

| stage | model | arm | complete/selected | API errors | pass@1 | budget | recoveries | completion tokens |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 2 | deepseek | base | 16/16 | 0 | 11 | 13 | 2 | 134.75 |
| 2 | deepseek | prior | 16/16 | 0 | 13 | 13 | 0 | 185.81 |
| 2 | deepseek | mismatched_prior | 16/16 | 0 | 6 | 9 | 3 | 173.56 |
| 2 | deepseek | feedback | 16/16 | 0 | 9 | 13 | 4 | 171.81 |
| 2 | deepseek | egab | 16/16 | 0 | 10 | 14 | 4 | 159.5 |
| 2 | deepseek | mismatched_feedback | 16/16 | 0 | 7 | 12 | 5 | 200.69 |
| 2 | glm-flash | base | 13/16 | 3 | 12 | 13 | 1 | 723.54 |
| 2 | glm-flash | prior | 14/16 | 2 | 13 | 13 | 0 | 827.0 |
| 2 | glm-flash | mismatched_prior | 15/16 | 1 | 15 | 15 | 0 | 695.2 |
| 2 | glm-flash | feedback | 13/16 | 3 | 12 | 13 | 1 | 618.46 |
| 2 | glm-flash | egab | 12/16 | 4 | 12 | 12 | 0 | 599.17 |
| 2 | glm-flash | mismatched_feedback | 13/16 | 3 | 11 | 13 | 2 | 707.77 |
| 3 | deepseek | base | 16/16 | 0 | 10 | 12 | 2 | 151.5 |
| 3 | deepseek | prior | 16/16 | 0 | 8 | 12 | 4 | 178.5 |
| 3 | deepseek | mismatched_prior | 16/16 | 0 | 6 | 10 | 4 | 213.69 |
| 3 | deepseek | feedback | 16/16 | 0 | 11 | 14 | 3 | 129.94 |
| 3 | deepseek | egab | 16/16 | 0 | 10 | 15 | 5 | 135.0 |
| 3 | deepseek | mismatched_feedback | 16/16 | 0 | 6 | 11 | 5 | 223.0 |
| 3 | glm-flash | base | 14/16 | 2 | 12 | 13 | 1 | 618.0 |
| 3 | glm-flash | prior | 13/16 | 3 | 13 | 13 | 0 | 561.54 |
| 3 | glm-flash | mismatched_prior | 14/16 | 2 | 14 | 14 | 0 | 889.21 |
| 3 | glm-flash | feedback | 13/16 | 3 | 13 | 13 | 0 | 517.85 |
| 3 | glm-flash | egab | 15/16 | 1 | 14 | 15 | 1 | 1361.13 |
| 3 | glm-flash | mismatched_feedback | 13/16 | 3 | 13 | 13 | 0 | 565.0 |

| model | contrast | metric | Stage-2 delta | Stage-3 delta |
|---|---|---:|---:|---:|
| deepseek | matched_vs_base | pass_at_1 | 0.125 | -0.125 |
| deepseek | matched_vs_base | pass_at_budget | 0.0 | 0.0 |
| deepseek | mismatched_vs_base | pass_at_1 | -0.3125 | -0.25 |
| deepseek | mismatched_vs_base | pass_at_budget | -0.25 | -0.125 |
| deepseek | matched_vs_mismatched | pass_at_1 | 0.4375 | 0.125 |
| deepseek | matched_vs_mismatched | pass_at_budget | 0.25 | 0.125 |
| deepseek | feedback_matched_vs_feedback | pass_at_1 | 0.0625 | -0.0625 |
| deepseek | feedback_matched_vs_feedback | pass_at_budget | 0.0625 | 0.0625 |
| deepseek | feedback_matched_vs_mismatched | pass_at_1 | 0.1875 | 0.25 |
| deepseek | feedback_matched_vs_mismatched | pass_at_budget | 0.125 | 0.25 |
| glm-flash | matched_vs_base | pass_at_1 | 0.0769 | 0.0769 |
| glm-flash | matched_vs_base | pass_at_budget | 0.0 | 0.0 |
| glm-flash | mismatched_vs_base | pass_at_1 | 0.0769 | 0.0769 |
| glm-flash | mismatched_vs_base | pass_at_budget | 0.0 | 0.0 |
| glm-flash | matched_vs_mismatched | pass_at_1 | 0.0 | 0.0 |
| glm-flash | matched_vs_mismatched | pass_at_budget | 0.0 | 0.0 |
| glm-flash | feedback_matched_vs_feedback | pass_at_1 | 0.0833 | -0.0769 |
| glm-flash | feedback_matched_vs_feedback | pass_at_budget | 0.0 | 0.0 |
| glm-flash | feedback_matched_vs_mismatched | pass_at_1 | 0.1667 | -0.0769 |
| glm-flash | feedback_matched_vs_mismatched | pass_at_budget | 0.0 | 0.0 |

| model | contrast | metric | tasks with two complete repeats | same direction | stability |
|---|---|---|---:|---:|---:|
| deepseek | matched_vs_base | pass_at_1 | 16 | 10 | 0.625 |
| deepseek | matched_vs_base | pass_at_budget | 16 | 12 | 0.75 |
| deepseek | mismatched_vs_base | pass_at_1 | 16 | 7 | 0.4375 |
| deepseek | mismatched_vs_base | pass_at_budget | 16 | 10 | 0.625 |
| deepseek | matched_vs_mismatched | pass_at_1 | 16 | 8 | 0.5 |
| deepseek | matched_vs_mismatched | pass_at_budget | 16 | 9 | 0.5625 |
| deepseek | feedback_matched_vs_feedback | pass_at_1 | 16 | 12 | 0.75 |
| deepseek | feedback_matched_vs_feedback | pass_at_budget | 16 | 16 | 1.0 |
| deepseek | feedback_matched_vs_mismatched | pass_at_1 | 16 | 11 | 0.6875 |
| deepseek | feedback_matched_vs_mismatched | pass_at_budget | 16 | 12 | 0.75 |
| glm-flash | matched_vs_base | pass_at_1 | 13 | 13 | 1.0 |
| glm-flash | matched_vs_base | pass_at_budget | 13 | 13 | 1.0 |
| glm-flash | mismatched_vs_base | pass_at_1 | 13 | 13 | 1.0 |
| glm-flash | mismatched_vs_base | pass_at_budget | 13 | 13 | 1.0 |
| glm-flash | matched_vs_mismatched | pass_at_1 | 13 | 13 | 1.0 |
| glm-flash | matched_vs_mismatched | pass_at_budget | 13 | 13 | 1.0 |
| glm-flash | feedback_matched_vs_feedback | pass_at_1 | 12 | 11 | 0.9167 |
| glm-flash | feedback_matched_vs_feedback | pass_at_budget | 12 | 12 | 1.0 |
| glm-flash | feedback_matched_vs_mismatched | pass_at_1 | 12 | 9 | 0.75 |
| glm-flash | feedback_matched_vs_mismatched | pass_at_budget | 12 | 12 | 1.0 |

The replicate analysis is exploratory and does not turn two runs on one cohort into independent benchmark samples.
