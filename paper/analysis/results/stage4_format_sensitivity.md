# Post-hoc XML-wrapper parser sensitivity

Only complete `<code>...</code>` wrappers associated with a syntax failure are stripped. The enclosed generated code is re-evaluated unchanged; no model calls, task replacements, prompt edits or repairs occur. Original scores remain primary.

| model | arm | tasks | checked wrapper rounds / now passing | first original / replay | budget original / replay |
|---|---|---:|---:|---:|---:|
| deepseek | base | 48 | 4 / 1 | 27 / 28 | 33 / 33 |
| deepseek | prior | 48 | 30 / 15 | 23 / 30 | 31 / 35 |
| deepseek | mismatched_prior | 48 | 32 / 23 | 21 / 32 | 28 / 35 |
| deepseek | feedback | 48 | 3 / 0 | 31 / 31 | 34 / 34 |
| deepseek | egab | 48 | 14 / 7 | 22 / 29 | 35 / 35 |
| deepseek | mismatched_feedback | 48 | 18 / 14 | 21 / 33 | 34 / 36 |
| glm-flash | base | 48 | 0 / 0 | 36 / 36 | 39 / 39 |
| glm-flash | prior | 48 | 0 / 0 | 33 / 33 | 38 / 38 |
| glm-flash | mismatched_prior | 48 | 0 / 0 | 32 / 32 | 37 / 37 |
| glm-flash | feedback | 48 | 0 / 0 | 35 / 35 | 39 / 39 |
| glm-flash | egab | 48 | 0 / 0 | 33 / 33 | 37 / 37 |
| glm-flash | mismatched_feedback | 48 | 0 / 0 | 35 / 35 | 38 / 38 |

Replay is a fixed-candidate scoring sensitivity. Later candidates in feedback arms were generated after the original syntax feedback, so this is not a counterfactual trajectory under a different parser. It may expose endpoint dependence on interface compliance, but cannot identify how a reconfigured Agent would act. Counts remain task-level; wrapper rounds are dependent.

| model | contrast | round | observed pairs | replay difference | 95% family bootstrap |
|---|---|---:|---:|---:|---:|
| deepseek | matched_vs_base | 1 | 48 | 0.0417 | [-0.0833, 0.1667] |
| deepseek | matched_vs_base | 3 | 48 | 0.0417 | [-0.0769, 0.16] |
| deepseek | mismatched_vs_base | 1 | 48 | 0.0833 | [-0.0208, 0.1915] |
| deepseek | mismatched_vs_base | 3 | 48 | 0.0417 | [-0.0426, 0.1333] |
| deepseek | matched_vs_mismatched | 1 | 48 | -0.0417 | [-0.1667, 0.0851] |
| deepseek | matched_vs_mismatched | 3 | 48 | 0.0 | [-0.1224, 0.1224] |
| deepseek | feedback_matched_vs_feedback | 1 | 48 | -0.0417 | [-0.1556, 0.0652] |
| deepseek | feedback_matched_vs_feedback | 3 | 48 | 0.0208 | [-0.0652, 0.1087] |
| deepseek | feedback_mismatched_vs_feedback | 1 | 48 | 0.0417 | [-0.0816, 0.1633] |
| deepseek | feedback_mismatched_vs_feedback | 3 | 48 | 0.0417 | [-0.0588, 0.1373] |
| deepseek | feedback_matched_vs_mismatched | 1 | 48 | -0.0833 | [-0.2, 0.0371] |
| deepseek | feedback_matched_vs_mismatched | 3 | 48 | -0.0208 | [-0.125, 0.0833] |
| glm-flash | matched_vs_base | 1 | 48 | -0.0625 | [-0.1875, 0.0625] |
| glm-flash | matched_vs_base | 3 | 48 | -0.0208 | [-0.1087, 0.0652] |
| glm-flash | mismatched_vs_base | 1 | 48 | -0.0833 | [-0.2128, 0.0444] |
| glm-flash | mismatched_vs_base | 3 | 48 | -0.0417 | [-0.14, 0.06] |
| glm-flash | matched_vs_mismatched | 1 | 48 | 0.0208 | [-0.0834, 0.125] |
| glm-flash | matched_vs_mismatched | 3 | 48 | 0.0208 | [0.0, 0.0625] |
| glm-flash | feedback_matched_vs_feedback | 1 | 48 | -0.0417 | [-0.1522, 0.0652] |
| glm-flash | feedback_matched_vs_feedback | 3 | 48 | -0.0417 | [-0.1333, 0.0435] |
| glm-flash | feedback_mismatched_vs_feedback | 1 | 48 | 0.0 | [-0.1087, 0.1177] |
| glm-flash | feedback_mismatched_vs_feedback | 3 | 48 | -0.0208 | [-0.1064, 0.0652] |
| glm-flash | feedback_matched_vs_mismatched | 1 | 48 | -0.0417 | [-0.1667, 0.0833] |
| glm-flash | feedback_matched_vs_mismatched | 3 | 48 | -0.0208 | [-0.087, 0.0426] |