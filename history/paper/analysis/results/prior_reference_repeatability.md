# Repeated outcomes with identical inverse prompts

Post-hoc audit: 36 byte-identical inverse prompt templates, 144 matched cells in each of two completed cohorts, 288 emitted outputs. Candidate code, checks, report observations and request parameters match. Different execution times, shuffled mixtures and mutable aliases prevent isolating a cause of cross-cohort changes. No calls, repairs or rescoring.

## Four-output stability

Each identity has two draws per cohort. Counts below are identities out of twelve, not generations or independent fresh tasks.

| Model | Arm | Current in components / 24 | Current in destinations / 24 | Four current / 12 | Four briefing / 12 | Four invalid / 12 | Mixed / 12 |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | source_s0p0 | 22 | 22 | 9 | 0 | 0 | 3 |
| deepseek | dual_s0p0 | 17 | 18 | 7 | 2 | 0 | 3 |
| deepseek | dual_s0p1 | 21 | 20 | 9 | 0 | 0 | 3 |
| glm-flash | source_s0p0 | 21 | 24 | 10 | 0 | 0 | 2 |
| glm-flash | dual_s0p0 | 0 | 0 | 0 | 8 | 0 | 4 |
| glm-flash | dual_s0p1 | 12 | 18 | 2 | 0 | 0 | 10 |

## Repeated paired-contrast direction

Identity contrasts sum the two predetermined separate-call differences within each cohort. Gain/loss refers to current-correct count, not an internal process. Cohorts are kept separate.

| Model | Contrast | Components net / 24 | Destinations net / 24 | Gain both / 12 | Loss both / 12 | Flat both / 12 | Opposite nonzero / 12 |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | added_report | -5 | -4 | 1 | 3 | 5 | 0 |
| deepseek | acceptance | 4 | 2 | 1 | 0 | 6 | 0 |
| deepseek | acceptance_vs_source | -1 | -2 | 1 | 2 | 8 | 1 |
| glm-flash | added_report | -21 | -24 | 0 | 11 | 0 | 0 |
| glm-flash | acceptance | 12 | 18 | 7 | 0 | 0 | 0 |
| glm-flash | acceptance_vs_source | -9 | -6 | 0 | 2 | 3 | 1 |

## Family contribution and removal sensitivity

All six authored families are retained in this descriptive sensitivity analysis. Removing one family is an arithmetic check of concentration, not validation on unseen families, a confidence interval or a new experiment.

| Model | Contrast | Components family nets / 4 | Destinations family nets / 4 | Components without one: range / 20 | Destinations without one: range / 20 |
|---|---|---|---|---|---|
| deepseek | added_report | -2,1,-1,0,-4,1 | -1,0,0,-1,-3,1 | [-6,-1] | [-5,-1] |
| deepseek | acceptance | 2,0,1,0,1,0 | 1,-1,0,1,1,0 | [2,4] | [1,3] |
| deepseek | acceptance_vs_source | 0,1,0,0,-3,1 | 0,-1,0,0,-2,1 | [-2,2] | [-3,0] |
| glm-flash | added_report | -4,-4,-2,-4,-3,-4 | -4,-4,-4,-4,-4,-4 | [-19,-17] | [-20,-20] |
| glm-flash | acceptance | 3,2,1,1,3,2 | 3,4,3,3,2,3 | [9,11] | [14,16] |
| glm-flash | acceptance_vs_source | -1,-2,-1,-3,0,-2 | -1,0,-1,-1,-2,-1 | [-9,-6] | [-6,-4] |

Family order: group_average, group_se, importance_expectation, missing_mean, risk_summary, weighted_spread.

JSON and identity/family CSVs preserve primary and strict classifications separately. Output stability is finite-probe stability under four delivered generations; it is not all-input equivalence, a success probability, a guarantee or a causal effect. Identical text does not mean identical backend state. No correct or single candidates are added to this cross-cohort comparison.
