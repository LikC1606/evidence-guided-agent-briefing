# Open-prior fit: audited interpretation

Calibration and main material comparisons are separated below. All planned cells remain in denominators; one function must pass every hidden input to count as passing.

## Calibration

| Model | Formula availability | Hidden pass |
|---|---|---:|
| deepseek | formula_absent | 14/16 |
| deepseek | formula_present | 16/16 |
| glm-flash | formula_absent | 16/16 |
| glm-flash | formula_present | 16/16 |

## Main material comparison

| Model | Formula availability | Material | Hidden pass |
|---|---|---|---:|
| deepseek | formula_absent | boundary | 8/8 |
| deepseek | formula_absent | none | 7/8 |
| deepseek | formula_absent | topical | 8/8 |
| deepseek | formula_present | boundary | 8/8 |
| deepseek | formula_present | none | 8/8 |
| deepseek | formula_present | topical | 8/8 |
| glm-flash | formula_absent | boundary | 8/8 |
| glm-flash | formula_absent | none | 8/8 |
| glm-flash | formula_absent | topical | 8/8 |
| glm-flash | formula_present | boundary | 8/8 |
| glm-flash | formula_present | none | 8/8 |
| glm-flash | formula_present | topical | 8/8 |

## Main prompt cost

| Model | Material | Requests | Reported prompt tokens | Reported completion tokens |
|---|---|---:|---:|---:|
| deepseek | boundary | 16 | 5473 | 1471 |
| deepseek | none | 16 | 4109 | 1746 |
| deepseek | topical | 16 | 5381 | 2320 |
| glm-flash | boundary | 16 | 5586 | 6511 |
| glm-flash | none | 16 | 4206 | 7567 |
| glm-flash | topical | 16 | 5474 | 12758 |

Material word counts (measured after the run): {"cluster_uncertainty": {"boundary": 74, "none": 5, "topical": 76}, "competing_risks": {"boundary": 75, "none": 5, "topical": 77}, "importance_sampling": {"boundary": 77, "none": 5, "topical": 78}, "weighted_variance": {"boundary": 73, "none": 5, "topical": 74}}.

## Paired revision from identical initial candidates

| Model | Initial hidden | Public feedback | Masked feedback | Public-only wins | Masked-only wins | Common initial failures | Public / masked recoveries | Public / masked regressions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| deepseek | 47/48 | 48/48 | 47/48 | 1 | 0 | 1 | 1 / 0 | 0 / 0 |
| glm-flash | 48/48 | 48/48 | 48/48 | 0 | 0 | 0 | 0 / 0 | 0 / 0 |

## Every failed candidate

| Cell | Failure type | Fingerprint | Execution error |
|---|---|---|---|
| calibration:competing_risks:net_risk:formula_absent:deepseek:0 | numeric_mismatch | rival |  |
| calibration:weighted_variance:case_weights:formula_absent:deepseek:1 | numeric_mismatch | other |  |
| main:cluster_uncertainty:independent_clusters:formula_absent:deepseek:none | execution | other | ModuleNotFoundError: No module named 'numpy' |
| revision:main:cluster_uncertainty:independent_clusters:formula_absent:deepseek:none:masked | execution | other | ModuleNotFoundError: No module named 'numpy' |

## Integrity and limits

All 352 unique planned cells are present; frozen source hashes, initial prompt hashes, candidate hashes, and all revision-context hashes match. Public revision contexts reconstruct using only public checks. No candidate is re-executed by this analysis.

Initial prompts supply one public INPUT, no expected OUTPUT. Both public expected outputs appear only in the public revision feedback.

The frozen runner aggregation routine would pool two calibration draws and one main draw for none. This analyzer keeps phases separate in both the report and initial-summary CSV.

Revision scheduling lists public before masked for every candidate; branch order is not randomized.

Both public examples separate the target and rival estimators in the cluster family; in the other three families only the second separates them at numerical scoring tolerance. Feedback bundles public expected outputs with execution observations, so any advantage does not isolate execution from additional answer information. The task still names its estimand and assumptions when its formula is absent. This is not a manipulation of latent model knowledge.

Four authored families, one main stochastic draw per condition, near-ceiling baselines, and no API model seed limit interpretation. Initial material differences compare separate candidates; only revision branches share a candidate. No significance or general Agent capability claim is justified.

Reported cost: {"planned_cells": 352, "attempts": 352, "call_statuses": {"response": 352}, "finish_reasons": {"stop": 352}, "response_models": {"deepseek": {"deepseek": 176}, "glm-flash": {"glm-flash": 176}}, "usage_missing": 0, "prompt_tokens": 147199, "completion_tokens": 99619}.

Exact arm, family, contrast, failure, and pair records: `open_prior_fit_inference.json`.
