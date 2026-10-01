# Round-2 multi-framework EGAB analysis

## ds1000

| arm | n | pass_at_1 | pass_at_budget | pass_at_1_rate | pass_at_budget_rate |
|---|---|---|---|---|---|
| base | 68 | 58 | 60 | 0.8529 | 0.8824 |
| free_text | 68 | 58 | 64 | 0.8529 | 0.9412 |
| free_text_feedback | 68 | 60 | 66 | 0.8824 | 0.9706 |
| prior | 68 | 59 | 65 | 0.8676 | 0.9559 |
| feedback | 68 | 57 | 65 | 0.8382 | 0.9559 |
| egab | 68 | 61 | 66 | 0.8971 | 0.9706 |
| egab_v2 | 68 | 61 | 67 | 0.8971 | 0.9853 |
| free_text_v2 | 68 | 58 | 68 | 0.8529 | 1.0 |

- free_text vs baseline on pass_at_1: 3W/3L/62T, p=1.0
- free_text vs baseline on pass_at_budget: 4W/0L/64T, p=0.125
- free_text_feedback vs baseline on pass_at_1: 4W/2L/62T, p=0.6875
- free_text_feedback vs baseline on pass_at_budget: 6W/0L/62T, p=0.0312
- prior vs baseline on pass_at_1: 5W/4L/59T, p=1.0
- prior vs baseline on pass_at_budget: 5W/0L/63T, p=0.0625
- feedback vs baseline on pass_at_1: 3W/4L/61T, p=1.0
- feedback vs baseline on pass_at_budget: 6W/1L/61T, p=0.125
- egab vs baseline on pass_at_1: 4W/1L/63T, p=0.375
- egab vs baseline on pass_at_budget: 6W/0L/62T, p=0.0312
- egab_v2 vs baseline on pass_at_1: 4W/1L/63T, p=0.375
- egab_v2 vs baseline on pass_at_budget: 7W/0L/61T, p=0.0156
- free_text_v2 vs baseline on pass_at_1: 5W/5L/58T, p=1.0
- free_text_v2 vs baseline on pass_at_budget: 8W/0L/60T, p=0.0078

## scibench

| arm | n | pass_at_1 | pass_at_budget | pass_at_1_rate | pass_at_budget_rate |
|---|---|---|---|---|---|
| base | 0 | 0 | 0 | 0.0 | 0.0 |
| prior | 0 | 0 | 0 | 0.0 | 0.0 |
| feedback | 0 | 0 | 0 | 0.0 | 0.0 |
| egab | 0 | 0 | 0 | 0.0 | 0.0 |

- prior vs baseline on pass_at_1: 0W/0L/0T, p=1.0
- prior vs baseline on pass_at_budget: 0W/0L/0T, p=1.0
- feedback vs baseline on pass_at_1: 0W/0L/0T, p=1.0
- feedback vs baseline on pass_at_budget: 0W/0L/0T, p=1.0
- egab vs baseline on pass_at_1: 0W/0L/0T, p=1.0
- egab vs baseline on pass_at_budget: 0W/0L/0T, p=1.0

## bixbench

| arm | n | last_correct | incumbent_correct | ran_any | last_correct_rate | incumbent_correct_rate | ran_any_rate |
|---|---|---|---|---|---|---|---|
| native | 8 | 1 | 1 | 6 | 0.125 | 0.125 | 0.75 |
| free_text | 8 | 1 | 1 | 6 | 0.125 | 0.125 | 0.75 |
| egab | 8 | 1 | 1 | 5 | 0.125 | 0.125 | 0.625 |

- free_text vs baseline on last_correct: 0W/0L/8T, p=1.0
- free_text vs baseline on incumbent_correct: 0W/0L/8T, p=1.0
- free_text vs baseline on ran_any: 1W/1L/6T, p=1.0
- egab vs baseline on last_correct: 0W/0L/8T, p=1.0
- egab vs baseline on incumbent_correct: 0W/0L/8T, p=1.0
- egab vs baseline on ran_any: 0W/1L/7T, p=1.0
