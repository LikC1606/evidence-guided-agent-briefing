# Exploratory Real-Agent Prior-Material Pilot

This is a non-confirmatory two-model pilot on the frozen DS-1000 task IDs `328, 351, 284, 126, 818, 826, 772, 713`. The selected tasks are Pandas/Numpy/Scipy/Sklearn only; task 118 was replaced by task 284 because Pandas 3.0 cannot execute the original setup (`delim_whitespace`).

Rows with an API/token-ceiling error are retained in the JSONL audit trail but excluded from complete-case rates and paired contrasts.

## Arm summaries

| model | arm | selected | complete | API errors | pass@1 | pass@budget | recoveries | mean rounds |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | base | 8 | 8 | 0 | 3/8 | 5/8 | 2 | 2.125 |
| deepseek | prior | 8 | 8 | 0 | 4/8 | 4/8 | 0 | 2.0 |
| deepseek | free_text | 8 | 8 | 0 | 2/8 | 3/8 | 1 | 2.5 |
| deepseek | feedback | 8 | 8 | 0 | 4/8 | 5/8 | 1 | 2.0 |
| deepseek | free_text_feedback | 8 | 8 | 0 | 2/8 | 4/8 | 2 | 2.25 |
| deepseek | egab | 8 | 8 | 0 | 2/8 | 4/8 | 2 | 2.25 |
| deepseek | egab_v2 | 8 | 8 | 0 | 3/8 | 4/8 | 1 | 2.25 |
| deepseek | free_text_v2 | 8 | 8 | 0 | 2/8 | 3/8 | 1 | 2.5 |
| glm-flash | base | 8 | 8 | 0 | 4/8 | 6/8 | 2 | 1.75 |
| glm-flash | prior | 8 | 8 | 0 | 5/8 | 6/8 | 1 | 1.625 |
| glm-flash | free_text | 8 | 8 | 0 | 5/8 | 6/8 | 1 | 1.625 |
| glm-flash | feedback | 8 | 5 | 3 | 4/5 | 5/5 | 1 | 1.2 |
| glm-flash | free_text_feedback | 8 | 7 | 1 | 5/7 | 7/7 | 2 | 1.4286 |
| glm-flash | egab | 8 | 6 | 2 | 6/6 | 6/6 | 0 | 1.0 |
| glm-flash | egab_v2 | 8 | 5 | 3 | 5/5 | 5/5 | 0 | 1.0 |
| glm-flash | free_text_v2 | 8 | 4 | 4 | 3/4 | 4/4 | 1 | 1.25 |

## Paired contrasts

| model | contrast | metric | pairs | left | right | delta rate | left-only | right-only | ties |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek | prose_content_vs_base | pass_at_1 | 8 | 2 | 3 | -0.125 | 0 | 1 | 7 |
| deepseek | prose_content_vs_base | pass_at_budget | 8 | 3 | 5 | -0.25 | 0 | 2 | 6 |
| deepseek | structured_content_vs_base | pass_at_1 | 8 | 4 | 3 | 0.125 | 1 | 0 | 7 |
| deepseek | structured_content_vs_base | pass_at_budget | 8 | 4 | 5 | -0.125 | 0 | 1 | 7 |
| deepseek | prose_content_with_feedback | pass_at_1 | 8 | 2 | 4 | -0.25 | 0 | 2 | 6 |
| deepseek | prose_content_with_feedback | pass_at_budget | 8 | 4 | 5 | -0.125 | 0 | 1 | 7 |
| deepseek | structured_content_with_feedback | pass_at_1 | 8 | 2 | 4 | -0.25 | 0 | 2 | 6 |
| deepseek | structured_content_with_feedback | pass_at_budget | 8 | 4 | 5 | -0.125 | 0 | 1 | 7 |
| deepseek | feedback_without_prior | pass_at_1 | 8 | 4 | 3 | 0.125 | 1 | 0 | 7 |
| deepseek | feedback_without_prior | pass_at_budget | 8 | 5 | 5 | 0.0 | 0 | 0 | 8 |
| deepseek | feedback_with_prose | pass_at_1 | 8 | 2 | 2 | 0.0 | 0 | 0 | 8 |
| deepseek | feedback_with_prose | pass_at_budget | 8 | 4 | 3 | 0.125 | 1 | 0 | 7 |
| deepseek | feedback_with_structure | pass_at_1 | 8 | 2 | 4 | -0.25 | 0 | 2 | 6 |
| deepseek | feedback_with_structure | pass_at_budget | 8 | 4 | 4 | 0.0 | 0 | 0 | 8 |
| deepseek | v2_structure_vs_prose | pass_at_1 | 8 | 3 | 2 | 0.125 | 1 | 0 | 7 |
| deepseek | v2_structure_vs_prose | pass_at_budget | 8 | 4 | 3 | 0.125 | 1 | 0 | 7 |
| glm-flash | prose_content_vs_base | pass_at_1 | 8 | 5 | 4 | 0.125 | 2 | 1 | 5 |
| glm-flash | prose_content_vs_base | pass_at_budget | 8 | 6 | 6 | 0.0 | 0 | 0 | 8 |
| glm-flash | structured_content_vs_base | pass_at_1 | 8 | 5 | 4 | 0.125 | 2 | 1 | 5 |
| glm-flash | structured_content_vs_base | pass_at_budget | 8 | 6 | 6 | 0.0 | 0 | 0 | 8 |
| glm-flash | prose_content_with_feedback | pass_at_1 | 5 | 4 | 4 | 0.0 | 0 | 0 | 5 |
| glm-flash | prose_content_with_feedback | pass_at_budget | 5 | 5 | 5 | 0.0 | 0 | 0 | 5 |
| glm-flash | structured_content_with_feedback | pass_at_1 | 5 | 5 | 4 | 0.2 | 1 | 0 | 4 |
| glm-flash | structured_content_with_feedback | pass_at_budget | 5 | 5 | 5 | 0.0 | 0 | 0 | 5 |
| glm-flash | feedback_without_prior | pass_at_1 | 5 | 4 | 4 | 0.0 | 1 | 1 | 3 |
| glm-flash | feedback_without_prior | pass_at_budget | 5 | 5 | 5 | 0.0 | 0 | 0 | 5 |
| glm-flash | feedback_with_prose | pass_at_1 | 7 | 5 | 5 | 0.0 | 1 | 1 | 5 |
| glm-flash | feedback_with_prose | pass_at_budget | 7 | 7 | 6 | 0.1429 | 1 | 0 | 6 |
| glm-flash | feedback_with_structure | pass_at_1 | 6 | 6 | 5 | 0.1667 | 1 | 0 | 5 |
| glm-flash | feedback_with_structure | pass_at_budget | 6 | 6 | 6 | 0.0 | 0 | 0 | 6 |
| glm-flash | v2_structure_vs_prose | pass_at_1 | 4 | 4 | 3 | 0.25 | 1 | 0 | 3 |
| glm-flash | v2_structure_vs_prose | pass_at_budget | 4 | 4 | 4 | 0.0 | 0 | 0 | 4 |

## Model interaction (difference-in-differences)

| contrast | metric | GLM minus DeepSeek delta rate |
|---|---|---:|
| prose_content_vs_base | pass_at_1 | 0.25 |
| prose_content_vs_base | pass_at_budget | 0.25 |
| structured_content_vs_base | pass_at_1 | 0.0 |
| structured_content_vs_base | pass_at_budget | 0.125 |
| prose_content_with_feedback | pass_at_1 | 0.4 |
| prose_content_with_feedback | pass_at_budget | 0.2 |
| structured_content_with_feedback | pass_at_1 | 0.6 |
| structured_content_with_feedback | pass_at_budget | 0.2 |
| feedback_without_prior | pass_at_1 | -0.2 |
| feedback_without_prior | pass_at_budget | 0.0 |
| feedback_with_prose | pass_at_1 | 0.0 |
| feedback_with_prose | pass_at_budget | 0.0 |
| feedback_with_structure | pass_at_1 | 0.5 |
| feedback_with_structure | pass_at_budget | 0.0 |
| v2_structure_vs_prose | pass_at_1 | 0.25 |
| v2_structure_vs_prose | pass_at_budget | 0.0 |

## Interpretation guardrails

The pilot has eight paired tasks and is intended to diagnose mechanisms, not estimate a benchmark-wide effect. The contrasts are descriptive paired differences; no venue, model, or dataset generalization is claimed. The main quantities for the paper are route benefit (pass@1), recovery benefit (budget minus pass@1), and structure conditional on matched content (EGAB versus prose controls).

Raw JSONL roots: `/tmp/ds1000-pilot-deepseek` and `/tmp/ds1000-pilot-glm-flash`.
