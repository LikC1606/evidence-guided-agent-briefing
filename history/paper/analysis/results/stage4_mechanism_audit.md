# Stage-4 observable-mechanism audit

Post-hoc analysis of the complete frozen matrix and cached XML-wrapper re-evaluations. No model calls or new evaluation occurred. Original outcomes remain primary; parser replay keeps generated candidates fixed and is not a counterfactual feedback trajectory.

## Task-level failure partition

Categories sum to 48 tasks per arm. All-empty-length means every recorded round has no code and ends with length; remaining failures contain at least one nonempty candidate here. These are observable failure descriptions, not inferred reasoning or route labels.

| model | arm | primary success | replay-rescued failures | all rounds empty length | remaining failures |
|---|---|---:|---:|---:|---:|
| deepseek | base | 33 | 0 | 0 | 15 |
| deepseek | prior | 31 | 4 | 0 | 13 |
| deepseek | mismatched_prior | 28 | 7 | 0 | 13 |
| deepseek | feedback | 34 | 0 | 0 | 14 |
| deepseek | egab | 35 | 0 | 0 | 13 |
| deepseek | mismatched_feedback | 34 | 2 | 0 | 12 |
| glm-flash | base | 39 | 0 | 2 | 7 |
| glm-flash | prior | 38 | 0 | 4 | 6 |
| glm-flash | mismatched_prior | 37 | 0 | 4 | 7 |
| glm-flash | feedback | 39 | 0 | 2 | 7 |
| glm-flash | egab | 37 | 0 | 5 | 6 |
| glm-flash | mismatched_feedback | 38 | 0 | 5 | 5 |

## Failure-round and resource accounting

Rounds on one task are dependent observations. Wrapper replay-pass is direct evidence that the same enclosed candidate passes after tag removal. Replay-fail does not establish semantic failure; execution or other syntax errors may remain. Nonempty failure without SyntaxError includes runtime errors and failing tests.

- deepseek: 535 evaluated rounds; 340 failed. Of failed rounds, 60 (17.6%) have a cached passing XML replay and 0 (0.0%) are empty length outputs. Length requests account for 0/50,939 (0.0%) known completion tokens.
- glm-flash: 440 evaluated rounds; 212 failed. Of failed rounds, 0 (0.0%) have a cached passing XML replay and 126 (59.4%) are empty length outputs. Length requests account for 516,096/810,624 (63.7%) known completion tokens.

## Dependence of contrasts on code extraction

Values are net task differences divided by 48. A sign reversal is descriptive sensitivity to the scoring interface, not proof of a beneficial or harmful prior. No multiplicity-adjusted inference or new treatment effect is claimed.

| model | contrast | round | original net tasks | replay net tasks | changed task contrasts | sign reversal |
|---|---|---:|---:|---:|---:|---|
| deepseek | matched_vs_base | 1 | -4 | 2 | 8 | True |
| deepseek | matched_vs_base | 3 | -2 | 2 | 4 | True |
| deepseek | mismatched_vs_base | 1 | -6 | 4 | 12 | True |
| deepseek | mismatched_vs_base | 3 | -5 | 2 | 7 | True |
| deepseek | matched_vs_mismatched | 1 | 2 | -2 | 10 | True |
| deepseek | matched_vs_mismatched | 3 | 3 | 0 | 7 | False |
| deepseek | feedback_matched_vs_feedback | 1 | -9 | -2 | 7 | False |
| deepseek | feedback_matched_vs_feedback | 3 | 1 | 1 | 0 | False |
| deepseek | feedback_mismatched_vs_feedback | 1 | -10 | 2 | 12 | True |
| deepseek | feedback_mismatched_vs_feedback | 3 | 0 | 2 | 2 | False |
| deepseek | feedback_matched_vs_mismatched | 1 | 1 | -4 | 11 | True |
| deepseek | feedback_matched_vs_mismatched | 3 | 1 | -1 | 2 | True |
| glm-flash | matched_vs_base | 1 | -3 | -3 | 0 | False |
| glm-flash | matched_vs_base | 3 | -1 | -1 | 0 | False |
| glm-flash | mismatched_vs_base | 1 | -4 | -4 | 0 | False |
| glm-flash | mismatched_vs_base | 3 | -2 | -2 | 0 | False |
| glm-flash | matched_vs_mismatched | 1 | 1 | 1 | 0 | False |
| glm-flash | matched_vs_mismatched | 3 | 1 | 1 | 0 | False |
| glm-flash | feedback_matched_vs_feedback | 1 | -2 | -2 | 0 | False |
| glm-flash | feedback_matched_vs_feedback | 3 | -2 | -2 | 0 | False |
| glm-flash | feedback_mismatched_vs_feedback | 1 | 0 | 0 | 0 | False |
| glm-flash | feedback_mismatched_vs_feedback | 3 | -1 | -1 | 0 | False |
| glm-flash | feedback_matched_vs_mismatched | 1 | -2 | -2 | 0 | False |
| glm-flash | feedback_matched_vs_mismatched | 3 | -1 | -1 | 0 | False |

## Repetition with the failure source retained

Only the feedback, egab and mismatched_feedback arms expose evaluator feedback before the next candidate. Other arms sample independently. Exact repetition means stripped raw text is equal; two empty outputs are excluded. Repeated code and repeated format errors do not establish prior adoption, route identity, or causal anchoring.

| model | arm | exposed feedback | nonempty pairs / all pairs | exact repeats | after wrapper / other syntax / non-syntax failure |
|---|---|---|---:|---:|---:|
| deepseek | base | False | 37/37 | 7 | 0 / 0 / 7 |
| deepseek | prior | False | 44/44 | 6 | 1 / 0 / 5 |
| deepseek | mismatched_prior | False | 50/50 | 9 | 3 / 0 / 6 |
| deepseek | feedback | True | 32/32 | 8 | 4 / 0 / 4 |
| deepseek | egab | True | 41/41 | 3 | 2 / 0 / 1 |
| deepseek | mismatched_feedback | True | 43/43 | 11 | 3 / 0 / 8 |
| glm-flash | base | False | 8/23 | 2 | 0 / 0 / 2 |
| glm-flash | prior | False | 13/28 | 3 | 0 / 0 / 3 |
| glm-flash | mismatched_prior | False | 14/28 | 3 | 0 / 0 / 3 |
| glm-flash | feedback | True | 2/23 | 0 | 0 / 0 / 0 |
| glm-flash | egab | True | 2/26 | 0 | 0 / 0 / 0 |
| glm-flash | mismatched_feedback | True | 0/24 | 0 | 0 / 0 / 0 |

## What this supports

The strongest present result is measurement separation: material bundles, output compliance, fixed reasoning allowance, and stochastic generation jointly determine the observed endpoint. A library-matched body does not guarantee useful task-specific advice. Stage 4 uses a common advisory outer frame; source body and length still differ. Actionability, falsifiability and defeasibility remain proposed dimensions, not validated mechanisms. Recovering their causal roles requires content-controlled interventions and observed route/advice-use annotations.

Failure labels, individual repeat transitions and parser contrasts are released in stage4_audit_*.csv. stage4_audit_manifest.json binds this analysis to its immutable inputs and outputs.
