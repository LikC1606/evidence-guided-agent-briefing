# Stage-2 Matched versus Mismatched Prior Pilot

Outcome-blind frozen cohort: 38, 145, 260, 279, 292, 298, 383, 456, 724, 749, 781, 793, 823, 857, 868, 885.
Rows with API/token-ceiling errors are retained in the task matrix and excluded from complete-case contrasts.

| model | arm | complete/selected | API errors | pass@1 | budget | recoveries | completion tokens |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | base | 16/16 | 0 | 11/16 | 13/16 | 2 | 134.75 |
| deepseek | prior | 16/16 | 0 | 13/16 | 13/16 | 0 | 185.8125 |
| deepseek | mismatched_prior | 16/16 | 0 | 6/16 | 9/16 | 3 | 173.5625 |
| deepseek | feedback | 16/16 | 0 | 9/16 | 13/16 | 4 | 171.8125 |
| deepseek | egab | 16/16 | 0 | 10/16 | 14/16 | 4 | 159.5 |
| deepseek | mismatched_feedback | 16/16 | 0 | 7/16 | 12/16 | 5 | 200.6875 |
| glm-flash | base | 13/16 | 3 | 12/13 | 13/13 | 1 | 723.5385 |
| glm-flash | prior | 14/16 | 2 | 13/14 | 13/14 | 0 | 827.0 |
| glm-flash | mismatched_prior | 15/16 | 1 | 15/15 | 15/15 | 0 | 695.2 |
| glm-flash | feedback | 13/16 | 3 | 12/13 | 13/13 | 1 | 618.4615 |
| glm-flash | egab | 12/16 | 4 | 12/12 | 12/12 | 0 | 599.1667 |
| glm-flash | mismatched_feedback | 13/16 | 3 | 11/13 | 13/13 | 2 | 707.7692 |

| model | contrast | metric | pairs | left | right | delta rate | left-only | right-only |
|---|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | matched_prior_vs_base | pass_at_1 | 16 | 13 | 11 | 0.125 | 3 | 1 |
| deepseek | matched_prior_vs_base | pass_at_budget | 16 | 13 | 13 | 0.0 | 2 | 2 |
| deepseek | mismatched_prior_vs_base | pass_at_1 | 16 | 6 | 11 | -0.3125 | 1 | 6 |
| deepseek | mismatched_prior_vs_base | pass_at_budget | 16 | 9 | 13 | -0.25 | 0 | 4 |
| deepseek | matched_feedback_prior_vs_feedback | pass_at_1 | 16 | 10 | 9 | 0.0625 | 2 | 1 |
| deepseek | matched_feedback_prior_vs_feedback | pass_at_budget | 16 | 14 | 13 | 0.0625 | 1 | 0 |
| deepseek | mismatched_feedback_prior_vs_feedback | pass_at_1 | 16 | 7 | 9 | -0.125 | 1 | 3 |
| deepseek | mismatched_feedback_prior_vs_feedback | pass_at_budget | 16 | 12 | 13 | -0.0625 | 1 | 2 |
| deepseek | matched_vs_mismatched_no_feedback | pass_at_1 | 16 | 13 | 6 | 0.4375 | 8 | 1 |
| deepseek | matched_vs_mismatched_no_feedback | pass_at_budget | 16 | 13 | 9 | 0.25 | 5 | 1 |
| deepseek | matched_vs_mismatched_feedback | pass_at_1 | 16 | 10 | 7 | 0.1875 | 4 | 1 |
| deepseek | matched_vs_mismatched_feedback | pass_at_budget | 16 | 14 | 12 | 0.125 | 2 | 0 |
| glm-flash | matched_prior_vs_base | pass_at_1 | 13 | 13 | 12 | 0.0769 | 1 | 0 |
| glm-flash | matched_prior_vs_base | pass_at_budget | 13 | 13 | 13 | 0.0 | 0 | 0 |
| glm-flash | mismatched_prior_vs_base | pass_at_1 | 13 | 13 | 12 | 0.0769 | 1 | 0 |
| glm-flash | mismatched_prior_vs_base | pass_at_budget | 13 | 13 | 13 | 0.0 | 0 | 0 |
| glm-flash | matched_feedback_prior_vs_feedback | pass_at_1 | 12 | 12 | 11 | 0.0833 | 1 | 0 |
| glm-flash | matched_feedback_prior_vs_feedback | pass_at_budget | 12 | 12 | 12 | 0.0 | 0 | 0 |
| glm-flash | mismatched_feedback_prior_vs_feedback | pass_at_1 | 13 | 11 | 12 | -0.0769 | 1 | 2 |
| glm-flash | mismatched_feedback_prior_vs_feedback | pass_at_budget | 13 | 13 | 13 | 0.0 | 0 | 0 |
| glm-flash | matched_vs_mismatched_no_feedback | pass_at_1 | 13 | 13 | 13 | 0.0 | 0 | 0 |
| glm-flash | matched_vs_mismatched_no_feedback | pass_at_budget | 13 | 13 | 13 | 0.0 | 0 | 0 |
| glm-flash | matched_vs_mismatched_feedback | pass_at_1 | 12 | 12 | 10 | 0.1667 | 2 | 0 |
| glm-flash | matched_vs_mismatched_feedback | pass_at_budget | 12 | 12 | 12 | 0.0 | 0 | 0 |

This is an exploratory mechanism study. The cohort was selected without model outcomes; the 16-task block is insufficient for benchmark-wide inference.
