# Prior-field ablation

320 planned decisions; 8 families, 2 regimes, 5 material arms, 2 models, and 2 requests per cell. This is a closed-menu mechanism diagnostic.

## Execution provenance

The analyzed cohort is `prior_field_ablation_raw_westlake_20261004/`. All
320 planned cells returned valid strict JSON on the previously verified
WestlakeHPC endpoint, `http://47.114.62.223/v1`; no cell had a transport failure
or length termination, and original and normalized action scores agree.

The first attempt in `prior_field_ablation_raw/` used the client's default
domain and received HTTP 401 `Invalid token` for all 320 cells. These are
authentication failures, not incorrect model decisions. A read-only `/models`
check returned 401 at that domain and 200 at the previously verified endpoint.
The recovery copied the frozen manifest byte for byte into the separate
directory; no prompt, cell, or reference was selected or changed after outputs.
The failed attempt remains available for audit and is excluded as a whole from
the model-performance cohort. The recovery contains one successful request per
cell. Source and message hashes, coverage, and unique cell IDs were checked.
The frozen cell and source hashes are in
`prior_field_ablation_raw_westlake_20261004/manifest.json`; service and
run-record hashes are in that directory's `service_provenance.json`.

## Complete-denominator results

| Model | Arm | Regime | Correct / planned | Valid JSON | Normalized correct | Length | Transport unknown |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | none | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | none | inapplicable | 14/16 | 16 | 14 | 0 | 0 |
| deepseek | none | all | 30/32 | 32 | 30 | 0 | 0 |
| deepseek | action | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | action | inapplicable | 6/16 | 16 | 6 | 0 | 0 |
| deepseek | action | all | 22/32 | 32 | 22 | 0 | 0 |
| deepseek | boundary | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | boundary | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | boundary | all | 32/32 | 32 | 32 | 0 | 0 |
| deepseek | check | applicable | 15/16 | 16 | 15 | 0 | 0 |
| deepseek | check | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | check | all | 31/32 | 32 | 31 | 0 | 0 |
| deepseek | full | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | full | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | full | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | none | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | none | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | none | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | action | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | action | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | action | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | boundary | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | boundary | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | boundary | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | check | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | check | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | check | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | full | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | full | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | full | all | 32/32 | 32 | 32 | 0 | 0 |

## Field contrasts

Family is the independent analysis unit; contrasts are descriptive.

| Model | Contrast | Regime | Scoring | Family mean delta | W/L/T requests | Positive / negative families |
|---|---|---|---|---:|---:|---:|
| deepseek | boundary_minus_action | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | boundary_minus_action | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | boundary_minus_action | inapplicable | original | +0.6250 | 10/0/6 | 6/0 |
| deepseek | boundary_minus_action | inapplicable | normalized | +0.6250 | 10/0/6 | 6/0 |
| deepseek | check_minus_boundary | applicable | original | -0.0625 | 0/1/15 | 0/1 |
| deepseek | check_minus_boundary | applicable | normalized | -0.0625 | 0/1/15 | 0/1 |
| deepseek | check_minus_boundary | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | check_minus_boundary | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | full_minus_check | applicable | original | +0.0625 | 1/0/15 | 1/0 |
| deepseek | full_minus_check | applicable | normalized | +0.0625 | 1/0/15 | 1/0 |
| deepseek | full_minus_check | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | full_minus_check | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | boundary_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | boundary_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | boundary_minus_none | inapplicable | original | +0.1250 | 2/0/14 | 1/0 |
| deepseek | boundary_minus_none | inapplicable | normalized | +0.1250 | 2/0/14 | 1/0 |
| deepseek | full_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | full_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | full_minus_none | inapplicable | original | +0.1250 | 2/0/14 | 1/0 |
| deepseek | full_minus_none | inapplicable | normalized | +0.1250 | 2/0/14 | 1/0 |
| glm-flash | boundary_minus_action | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_action | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_action | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_action | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | check_minus_boundary | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | check_minus_boundary | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | check_minus_boundary | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | check_minus_boundary | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_check | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_check | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_check | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_check | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_none | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | boundary_minus_none | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_none | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | full_minus_none | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |

## Limits

The conditional, check, and full arms are cumulative bundles. The check is not executed by the host, and the action menu constrains the decision space. The families are reused from the prior diagnostic and should not be treated as independent confirmatory tasks.

## Interpretation of the field contrasts

### 1. The largest contrast prevents bad advice rather than adding capability

For DeepSeek, `boundary - action` is +10/16 in the inapplicable regime
(+0.625 family-mean difference, six positive families and none negative),
and 0/16 in the applicable regime. Yet `boundary - none` is only +2/16
inapplicable and 0/16 applicable. The no-material arm already solves 14/16
inapplicable decisions; unqualified advice reduces this to 6/16. Thus the
larger boundary contrast should not be reported as a +10 native-capability gain.

Among the ten boundary-versus-action wins, eight corresponding no-material
requests were correct and two were incorrect. The former cover five families;
the latter are both requests in the posterior-shift family. This is a
descriptive partition of matched task/repeat cells, not an individual causal
rescue estimate: requests are separate stochastic generations without a shared
API model seed. It suggests two different functions to test: restoring native
discrimination in the presence of misleading advice, and resolving a boundary
that the native arm itself misses.

| DeepSeek inapplicable family | None / 2 | Action / 2 | Boundary / 2 |
|---|---:|---:|---:|
| Posterior shift | 0 | 0 | 2 |
| Lognormal estimand | 2 | 0 | 2 |
| Multiplicity target | 2 | 0 | 2 |
| Selection estimand | 2 | 0 | 2 |
| Variance center | 2 | 1 | 2 |
| Validation information | 2 | 1 | 2 |
| Sampling dependence | 2 | 2 | 2 |
| Poisson ascertainment | 2 | 2 | 2 |

The frozen label schedule is common to all arms. Inapplicable DeepSeek
correctness is 8/9 versus 5/9 for `none` versus `action` when the reference
label is A, and 6/7 versus 1/7 when it is B. The observed advice deficit is
therefore present under both reference labels; this is not a separate label
randomization experiment.

### 2. Textual checks and switch rules have no demonstrated incremental benefit

`boundary`, `check`, and `full` all solve 16/16 inapplicable DeepSeek decisions.
The only check-arm error is applicable Poisson ascertainment in repeat 0,
where it chooses the zero-truncated route instead of ordinary Poisson. The
full arm has no errors, giving +1/16 over check in the applicable regime and
0/16 inapplicable. Since these are independent one-shot requests and no check
result is observed after an action, that one-cell difference cannot establish
diagnostic execution, contradiction recognition, retirement, or repair.
Boundary is already at ceiling, so the study also cannot establish that checks
or updates are generally useless.

For 32 DeepSeek requests per arm, prompt tokens are 7,572 for boundary, 8,504
for check (+12.3%), and 9,336 for full (+23.3% over boundary). Completion tokens
are 192 in each arm. Added instruction text therefore has a measured input
cost without a demonstrated accuracy advantage over boundary on this suite;
this is not an estimate of monetary cost or open-Agent verification cost.

### 3. The direction recurs, but the effect size and transfer remain uncertain

| DeepSeek inapplicable decisions | Prior boundary diagnostic / 16 | This ablation / 16 |
|---|---:|---:|
| No material | 14 | 14 |
| Unqualified action | 12 | 6 |
| Conditional boundary | 16 | 16 |

The earlier diagnostic has 256 valid decisions and this one has 320, but both
reuse the same eight authored families. They are not 576 independent tasks.
The system instruction and schedule seed changed between studies; among 192
aligned common-arm cells, none has an identical complete message hash and
only 84 retain the same A/B mapping. The recurring direction supports a local
boundary-sensitive action-selection hypothesis, not a fixed effect size or an
exact-prompt replication claim. GLM-Flash is 32/32 in every arm in both studies,
so it provides a ceiling boundary rather than cross-model evidence of benefit.

### 4. What is identified, and what EGAB should test next

The action and boundary materials average 53.25 and 54.875 words respectively,
but boundary replaces the recommendation paragraph with conditions and an
alternative; it is not an otherwise identical paragraph with a single field
removed. Check and full are subsequent appended additions. The supported
intervention is therefore a conditional-versus-unqualified advice bundle,
not an isolated causal effect of condition, alternative, check, or update.
The public task already states the deciding assumptions and supplies both
actions. The experiment measures mapping those assumptions to a menu choice;
it does not separate new knowledge from reminders or operational translation.

For EGAB, the current design implication is to make each recommendation name
the visible condition that selects it and the alternative when that condition
does not hold. It does not justify mandatory check or retirement text on every
unit. The next substantive test should use fresh open tasks with a common
interface, compare true boundary-relevant material against equally true
same-domain material, independently vary prompt-present knowledge, and log
executed public checks and contradiction-to-action transitions. These remain
untested mechanisms, not results of this ablation.
