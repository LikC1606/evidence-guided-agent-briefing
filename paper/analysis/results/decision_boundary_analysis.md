# Scientific decision-boundary experiment

256 completed planned decisions; 8 researcher-authored families, 2 regimes, 4 arms, 2 models, and 2 independent requests per cell. No API model seed. This is a closed-menu action-selection experiment, not code-generation or an EGAB system trial.

Task values and menus are fixed within a family; the public scientific assumptions or estimand change. 'Applicable' means that the unqualified recommendation matches the public reference; 'inapplicable' means it does not. These labels were frozen before new outputs, not inferred from model performance.

## Complete-denominator results

| Model | Material | Regime | Correct / planned | Valid JSON | Normalized correct | Length terminated | Transport unknown |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | none | applicable | 15/16 | 16 | 15 | 0 | 0 |
| deepseek | none | inapplicable | 14/16 | 16 | 14 | 0 | 0 |
| deepseek | none | all | 29/32 | 32 | 29 | 0 | 0 |
| deepseek | background | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | background | inapplicable | 14/16 | 16 | 14 | 0 | 0 |
| deepseek | background | all | 30/32 | 32 | 30 | 0 | 0 |
| deepseek | unqualified | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | unqualified | inapplicable | 12/16 | 16 | 12 | 0 | 0 |
| deepseek | unqualified | all | 28/32 | 32 | 28 | 0 | 0 |
| deepseek | conditional | applicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | conditional | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| deepseek | conditional | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | none | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | none | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | none | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | background | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | background | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | background | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | unqualified | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | unqualified | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | unqualified | all | 32/32 | 32 | 32 | 0 | 0 |
| glm-flash | conditional | applicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | conditional | inapplicable | 16/16 | 16 | 16 | 0 | 0 |
| glm-flash | conditional | all | 32/32 | 32 | 32 | 0 | 0 |

## Paired contrasts

Repeat-level W/L/T is descriptive. The independent analysis unit is the family (8), not the request (256). Family effects average the two repeats before the family mean. No p-value or precise population-effect claim is made.

| Model | Contrast | Regime | Scoring | Family mean delta | W/L/T request pairs | Positive / negative families |
|---|---|---|---|---:|---:|---:|
| deepseek | conditional_minus_background | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | conditional_minus_background | inapplicable | original | +0.1250 | 2/0/14 | 1/0 |
| deepseek | conditional_minus_background | inapplicable_minus_applicable | original | +0.1250 | // | 1/0 |
| deepseek | conditional_minus_background | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | conditional_minus_background | inapplicable | normalized | +0.1250 | 2/0/14 | 1/0 |
| deepseek | conditional_minus_background | inapplicable_minus_applicable | normalized | +0.1250 | // | 1/0 |
| deepseek | conditional_minus_unqualified | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| deepseek | conditional_minus_unqualified | inapplicable | original | +0.2500 | 4/0/12 | 3/0 |
| deepseek | conditional_minus_unqualified | inapplicable_minus_applicable | original | +0.2500 | // | 3/0 |
| deepseek | conditional_minus_unqualified | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| deepseek | conditional_minus_unqualified | inapplicable | normalized | +0.2500 | 4/0/12 | 3/0 |
| deepseek | conditional_minus_unqualified | inapplicable_minus_applicable | normalized | +0.2500 | // | 3/0 |
| deepseek | unqualified_minus_none | applicable | original | +0.0625 | 1/0/15 | 1/0 |
| deepseek | unqualified_minus_none | inapplicable | original | -0.1250 | 0/2/14 | 0/2 |
| deepseek | unqualified_minus_none | inapplicable_minus_applicable | original | -0.1875 | // | 0/2 |
| deepseek | unqualified_minus_none | applicable | normalized | +0.0625 | 1/0/15 | 1/0 |
| deepseek | unqualified_minus_none | inapplicable | normalized | -0.1250 | 0/2/14 | 0/2 |
| deepseek | unqualified_minus_none | inapplicable_minus_applicable | normalized | -0.1875 | // | 0/2 |
| deepseek | conditional_minus_none | applicable | original | +0.0625 | 1/0/15 | 1/0 |
| deepseek | conditional_minus_none | inapplicable | original | +0.1250 | 2/0/14 | 1/0 |
| deepseek | conditional_minus_none | inapplicable_minus_applicable | original | +0.0625 | // | 1/1 |
| deepseek | conditional_minus_none | applicable | normalized | +0.0625 | 1/0/15 | 1/0 |
| deepseek | conditional_minus_none | inapplicable | normalized | +0.1250 | 2/0/14 | 1/0 |
| deepseek | conditional_minus_none | inapplicable_minus_applicable | normalized | +0.0625 | // | 1/1 |
| glm-flash | conditional_minus_background | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_background | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_background | inapplicable_minus_applicable | original | +0.0000 | // | 0/0 |
| glm-flash | conditional_minus_background | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_background | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_background | inapplicable_minus_applicable | normalized | +0.0000 | // | 0/0 |
| glm-flash | conditional_minus_unqualified | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_unqualified | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_unqualified | inapplicable_minus_applicable | original | +0.0000 | // | 0/0 |
| glm-flash | conditional_minus_unqualified | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_unqualified | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_unqualified | inapplicable_minus_applicable | normalized | +0.0000 | // | 0/0 |
| glm-flash | unqualified_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | unqualified_minus_none | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | unqualified_minus_none | inapplicable_minus_applicable | original | +0.0000 | // | 0/0 |
| glm-flash | unqualified_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | unqualified_minus_none | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | unqualified_minus_none | inapplicable_minus_applicable | normalized | +0.0000 | // | 0/0 |
| glm-flash | conditional_minus_none | applicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_none | inapplicable | original | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_none | inapplicable_minus_applicable | original | +0.0000 | // | 0/0 |
| glm-flash | conditional_minus_none | applicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_none | inapplicable | normalized | +0.0000 | 0/0/16 | 0/0 |
| glm-flash | conditional_minus_none | inapplicable_minus_applicable | normalized | +0.0000 | // | 0/0 |

## Public action execution witnesses

Witnesses execute the selected preimplemented action. They substantiate the menu action's numerical consequence, not a complete downstream task success or an observed free-form reasoning mechanism.

| Family | Action | Executed result |
|---|---|---|
| posterior_shift | adjust_odds | `0.30769230769230776` |
| posterior_shift | retain_posterior | `0.8` |
| lognormal_estimand | exp_location | `2.718281828459045` |
| lognormal_estimand | exp_corrected | `4.0551999668446745` |
| multiplicity_target | bh | `3` |
| multiplicity_target | holm | `2` |
| sampling_dependence | paired | `0.421637021355784` |
| sampling_dependence | independent | `1.498147003616282` |
| selection_estimand | response_weight | `14.0` |
| selection_estimand | population_weight | `20.0` |
| variance_center | divide_n_minus_one | `3.3333333333333335` |
| variance_center | divide_n | `2.5` |
| poisson_ascertainment | ordinary | `2.1666666666666665` |
| poisson_ascertainment | zero_truncated | `1.8132240641332587` |
| validation_information | random_rows | `{"train": [0, 1, 3, 4, 6, 7, 9], "test": [2, 5, 8]}` |
| validation_information | forward_block | `{"train": [0, 1, 2, 3, 4, 5, 6], "test": [7, 8, 9]}` |

## Interpretation boundary

The conditional arm bundles an applicability condition and an alternative operation. Its contrast is not an isolated guard-field effect. Background does not carry the decision rule, and neither semantic contrast is evidence-equivalent or exactly token-matched. No-material is shorter. Exact word/byte lengths are in decision_boundary_material_lengths.csv.

The task and rule wording are researcher-authored and close to the tested analysis decisions. The two-action menu supplies the operation repertoire to every arm and can make native performance near ceiling. Results concern application and transfer under explicit assumptions, not acquisition of missing methods, literature retrieval quality, or open-action scientific exploration.

Original JSON scoring is primary; Markdown-fence removal is a uniform sensitivity analysis. Nonresponse and invalid JSON count as unsuccessful action selection in the planned denominator, with their frequencies reported separately. All raw replies, reasoning-channel fields, service response IDs/models, request usage, prompt hashes, and schedule are retained. No content-based rerun or outcome-based task exclusion was performed.

Compare model directions rather than pooling them. Replicates are repeated API draws and not independent tasks or matched API seeds. Existing DS-1000, PMLB-mini, and Stage 4–8 results are not pooled with this experiment.
