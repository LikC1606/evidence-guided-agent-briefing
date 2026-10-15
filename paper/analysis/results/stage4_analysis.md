# Stage-4 fresh-cohort analysis

Recorded cells: 576/576. Tasks: 48; perturbation families: 44.
Stage 4 is analyzed separately from all previous protocols. First-round correctness is an endpoint proxy; no route choice was annotated.

| model | arm | first success | round-3 success | unknown first / round 3 | recovery / observed first failures |
|---|---|---:|---:|---:|---:|
| deepseek | base | 27/48 | 33/48 | 0 / 0 | 6/21 |
| deepseek | prior | 23/48 | 31/48 | 0 / 0 | 8/25 |
| deepseek | mismatched_prior | 21/48 | 28/48 | 0 / 0 | 7/27 |
| deepseek | feedback | 31/48 | 34/48 | 0 / 0 | 3/17 |
| deepseek | egab | 22/48 | 35/48 | 0 / 0 | 13/26 |
| deepseek | mismatched_feedback | 21/48 | 34/48 | 0 / 0 | 13/27 |
| glm-flash | base | 36/48 | 39/48 | 0 / 0 | 3/12 |
| glm-flash | prior | 33/48 | 38/48 | 0 / 0 | 5/15 |
| glm-flash | mismatched_prior | 32/48 | 37/48 | 0 / 0 | 5/16 |
| glm-flash | feedback | 35/48 | 39/48 | 0 / 0 | 4/13 |
| glm-flash | egab | 33/48 | 37/48 | 0 / 0 | 4/15 |
| glm-flash | mismatched_feedback | 35/48 | 38/48 | 0 / 0 | 3/13 |

| model | contrast | round | observed pairs | positive / negative / ties | paired difference | 95% family bootstrap | full-cohort missingness bounds |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | matched_vs_base | 1 | 48 | 8 / 12 / 28 | -0.0833 | [-0.2453, 0.087] | [-0.0833, -0.0833] |
| deepseek | matched_vs_base | 3 | 48 | 6 / 8 / 34 | -0.0417 | [-0.1837, 0.1064] | [-0.0417, -0.0417] |
| deepseek | mismatched_vs_base | 1 | 48 | 4 / 10 / 34 | -0.125 | [-0.26, 0.0213] | [-0.125, -0.125] |
| deepseek | mismatched_vs_base | 3 | 48 | 2 / 7 / 39 | -0.1042 | [-0.2245, 0.0208] | [-0.1042, -0.1042] |
| deepseek | matched_vs_mismatched | 1 | 48 | 9 / 7 / 32 | 0.0417 | [-0.0833, 0.1739] | [0.0417, 0.0417] |
| deepseek | matched_vs_mismatched | 3 | 48 | 7 / 4 / 37 | 0.0625 | [-0.0625, 0.1915] | [0.0625, 0.0625] |
| deepseek | feedback_matched_vs_feedback | 1 | 48 | 3 / 12 / 33 | -0.1875 | [-0.3333, -0.04] | [-0.1875, -0.1875] |
| deepseek | feedback_matched_vs_feedback | 3 | 48 | 3 / 2 / 43 | 0.0208 | [-0.0652, 0.1087] | [0.0208, 0.0208] |
| deepseek | feedback_mismatched_vs_feedback | 1 | 48 | 4 / 14 / 30 | -0.2083 | [-0.3542, -0.0435] | [-0.2083, -0.2083] |
| deepseek | feedback_mismatched_vs_feedback | 3 | 48 | 3 / 3 / 42 | 0.0 | [-0.102, 0.1] | [0.0, 0.0] |
| deepseek | feedback_matched_vs_mismatched | 1 | 48 | 9 / 8 / 31 | 0.0208 | [-0.1321, 0.1765] | [0.0208, 0.0208] |
| deepseek | feedback_matched_vs_mismatched | 3 | 48 | 4 / 3 / 41 | 0.0208 | [-0.0851, 0.1277] | [0.0208, 0.0208] |
| deepseek | matched_feedback_interaction | 1 | 48 | 7 / 9 / 32 | -0.1042 | [-0.3044, 0.0851] | [-0.1042, -0.1042] |
| deepseek | matched_feedback_interaction | 3 | 48 | 9 / 5 / 34 | 0.0625 | [-0.1087, 0.2157] | [0.0625, 0.0625] |
| deepseek | mismatched_feedback_interaction | 1 | 48 | 6 / 9 / 33 | -0.0833 | [-0.2553, 0.0851] | [-0.0833, -0.0833] |
| deepseek | mismatched_feedback_interaction | 3 | 48 | 9 / 4 / 35 | 0.1042 | [-0.0426, 0.2449] | [0.1042, 0.1042] |
| glm-flash | matched_vs_base | 1 | 48 | 3 / 6 / 39 | -0.0625 | [-0.1875, 0.0638] | [-0.0625, -0.0625] |
| glm-flash | matched_vs_base | 3 | 48 | 2 / 3 / 43 | -0.0208 | [-0.1087, 0.0652] | [-0.0208, -0.0208] |
| glm-flash | mismatched_vs_base | 1 | 48 | 3 / 7 / 38 | -0.0833 | [-0.2174, 0.0435] | [-0.0833, -0.0833] |
| glm-flash | mismatched_vs_base | 3 | 48 | 2 / 4 / 42 | -0.0417 | [-0.14, 0.06] | [-0.0417, -0.0417] |
| glm-flash | matched_vs_mismatched | 1 | 48 | 4 / 3 / 41 | 0.0208 | [-0.0851, 0.1277] | [0.0208, 0.0208] |
| glm-flash | matched_vs_mismatched | 3 | 48 | 1 / 0 / 47 | 0.0208 | [0.0, 0.0625] | [0.0208, 0.0208] |
| glm-flash | feedback_matched_vs_feedback | 1 | 48 | 3 / 5 / 40 | -0.0417 | [-0.1522, 0.0638] | [-0.0417, -0.0417] |
| glm-flash | feedback_matched_vs_feedback | 3 | 48 | 2 / 4 / 42 | -0.0417 | [-0.1373, 0.0455] | [-0.0417, -0.0417] |
| glm-flash | feedback_mismatched_vs_feedback | 1 | 48 | 4 / 4 / 40 | 0.0 | [-0.1111, 0.12] | [0.0, 0.0] |
| glm-flash | feedback_mismatched_vs_feedback | 3 | 48 | 2 / 3 / 43 | -0.0208 | [-0.1064, 0.0652] | [-0.0208, -0.0208] |
| glm-flash | feedback_matched_vs_mismatched | 1 | 48 | 3 / 5 / 40 | -0.0417 | [-0.1667, 0.0833] | [-0.0417, -0.0417] |
| glm-flash | feedback_matched_vs_mismatched | 3 | 48 | 1 / 2 / 45 | -0.0208 | [-0.087, 0.0426] | [-0.0208, -0.0208] |
| glm-flash | matched_feedback_interaction | 1 | 48 | 6 / 5 / 37 | 0.0208 | [-0.1522, 0.2] | [0.0208, 0.0208] |
| glm-flash | matched_feedback_interaction | 3 | 48 | 4 / 5 / 39 | -0.0208 | [-0.1739, 0.1373] | [-0.0208, -0.0208] |
| glm-flash | mismatched_feedback_interaction | 1 | 48 | 9 / 5 / 34 | 0.0833 | [-0.0889, 0.2653] | [0.0833, 0.0833] |
| glm-flash | mismatched_feedback_interaction | 3 | 48 | 4 / 3 / 41 | 0.0208 | [-0.125, 0.1702] | [0.0208, 0.0208] |

Intervals resample perturbation families within library (10000 draws); tasks retain equal point-estimate weight. They are descriptive, exploratory and unadjusted for multiple contrasts. Bounds quantify unobserved correctness, not sampling uncertainty.

| model | arm | requests | length / empty | transport records | unknown usage requests | known prompt / completion tokens | mean task seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | base | 85 | 0 / 0 | 0 | 0 | 37617 / 8571 | 9.23 |
| deepseek | prior | 92 | 0 / 0 | 0 | 0 | 56826 / 8752 | 9.54 |
| deepseek | mismatched_prior | 98 | 0 / 0 | 0 | 0 | 60734 / 8923 | 9.39 |
| deepseek | feedback | 80 | 0 / 0 | 0 | 0 | 47041 / 7196 | 8.08 |
| deepseek | egab | 89 | 0 / 0 | 0 | 0 | 69534 / 9404 | 9.33 |
| deepseek | mismatched_feedback | 91 | 0 / 0 | 0 | 0 | 68507 / 8093 | 8.76 |
| glm-flash | base | 71 | 16 / 16 | 0 | 0 | 32823 / 118114 | 23.51 |
| glm-flash | prior | 77 | 19 / 19 | 0 | 1 | 46787 / 135300 | 27.43 |
| glm-flash | mismatched_prior | 76 | 17 / 17 | 0 | 0 | 46777 / 129749 | 28.16 |
| glm-flash | feedback | 71 | 20 / 20 | 0 | 0 | 38199 / 122624 | 24.92 |
| glm-flash | egab | 74 | 27 / 27 | 0 | 0 | 52555 / 154393 | 29.6 |
| glm-flash | mismatched_feedback | 72 | 27 / 27 | 0 | 0 | 50368 / 150444 | 29.01 |

Known tokens include every returned request, including empty length-truncated responses. Failed requests can consume unobserved tokens; these totals are not billed costs. Empty/length outputs count as evaluated budget outcomes, not API missingness.

| model | arm | post-failure pairs | nonempty code pairs / empty pairs | exact repeats | AST repeats / valid pairs | exact repeat with same errors |
|---|---|---:|---:|---:|---:|---:|
| deepseek | base | 37 | 37 / 0 | 7 | 10/32 | 7 |
| deepseek | prior | 44 | 44 / 0 | 6 | 6/19 | 6 |
| deepseek | mismatched_prior | 50 | 50 / 0 | 9 | 7/19 | 9 |
| deepseek | feedback | 32 | 32 / 0 | 8 | 7/27 | 8 |
| deepseek | egab | 41 | 41 / 0 | 3 | 4/27 | 3 |
| deepseek | mismatched_feedback | 43 | 43 / 0 | 11 | 9/26 | 11 |
| glm-flash | base | 23 | 8 / 15 | 2 | 2/8 | 2 |
| glm-flash | prior | 28 | 13 / 15 | 3 | 3/13 | 3 |
| glm-flash | mismatched_prior | 28 | 14 / 14 | 3 | 3/14 | 3 |
| glm-flash | feedback | 23 | 2 / 21 | 0 | 0/2 | 0 |
| glm-flash | egab | 26 | 2 / 24 | 0 | 0/2 | 0 |
| glm-flash | mismatched_feedback | 24 | 0 / 24 | 0 | 0/0 | 0 |

Repetition after evaluator feedback is measured only in feedback arms; other arms are repeated independent samples. Pairs containing empty output are separated from code repetition: two empty responses cannot demonstrate behavioral persistence. AST equality ignores formatting/comments but does not identify routes, anchoring or harmful following. Recovery is descriptive because each arm selects its own first-failure subset.

Library guidance is coarse and may contain irrelevant or inaccurate advice even when its source library matches. Bodies and lengths differ. The intervention identifies effects of these particular material bundles under this service and fixed budget, not relevance alone or a universal material taxonomy.

## Post-hoc interface and reasoning diagnostics

These diagnostics were added after observing early trajectories and are not prespecified hypothesis tests. They do not change primary outcomes or code extraction.

| model | arm | evaluated / failed rounds | syntax / XML-wrapper syntax rounds | requests reporting reasoning usage | known reasoning tokens | length responses entirely reasoning |
|---|---|---:|---:|---:|---:|---:|
| deepseek | base | 85 / 52 | 4 / 4 | 0 | 0 | 0 |
| deepseek | prior | 92 / 61 | 30 / 30 | 0 | 0 | 0 |
| deepseek | mismatched_prior | 98 / 70 | 36 / 33 | 0 | 0 | 0 |
| deepseek | feedback | 80 / 46 | 7 / 6 | 0 | 0 | 0 |
| deepseek | egab | 89 / 54 | 15 / 14 | 0 | 0 | 0 |
| deepseek | mismatched_feedback | 91 / 57 | 19 / 18 | 0 | 0 | 0 |
| glm-flash | base | 71 / 32 | 0 / 0 | 71 | 114650 | 16 |
| glm-flash | prior | 76 / 38 | 0 / 0 | 76 | 131317 | 19 |
| glm-flash | mismatched_prior | 76 / 39 | 0 / 0 | 76 | 125911 | 17 |
| glm-flash | feedback | 71 / 32 | 0 / 0 | 71 | 119441 | 20 |
| glm-flash | egab | 74 / 37 | 0 / 0 | 74 | 151235 | 27 |
| glm-flash | mismatched_feedback | 72 / 34 | 0 / 0 | 72 | 147756 | 27 |

The material is appended after the task's open `<code>` delimiter. The system asks for a continuation in a Markdown Python block; the extractor accepts a fenced block or bare text, but does not strip XML. XML-wrapper failures therefore reflect a prompt/interface interaction as well as generation behavior; they are not evidence of harmful library advice. The separate format-sensitivity report re-evaluates eligible fixed candidates after removing only the outer wrapper; it is not a counterfactual Agent trajectory. Reasoning usage is counted only when supplied by the backend and is unavailable for other requests. Round counts are dependent trajectory observations.

## Identical first-round prompt diagnostics

Feedback starts after a failure, so these arm pairs have identical round-1 model inputs. Their first-shot differences reflect stochastic generation/service execution, not a feedback effect. This post-hoc diagnostic calibrates interpretation of small material effects.

| model | same-input arm pair | observed pairs | discordant first shots | left only / right only |
|---|---|---:|---:|---:|
| deepseek | base/feedback | 48 | 8 | 2 / 6 |
| deepseek | prior/egab | 48 | 15 | 8 / 7 |
| deepseek | mismatched_prior/mismatched_feedback | 48 | 10 | 5 / 5 |
| glm-flash | base/feedback | 48 | 7 | 4 / 3 |
| glm-flash | prior/egab | 48 | 6 | 3 / 3 |
| glm-flash | mismatched_prior/mismatched_feedback | 48 | 11 | 4 / 7 |