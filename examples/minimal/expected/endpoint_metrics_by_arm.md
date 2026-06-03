# Endpoint Metrics by Arm

| arm | n | best@1 | AUC@1 | best@2 | AUC@2 |
|---|---:|---: | ---: | ---: | ---:|
| FREE_TEXT_BRIEF | 1 | 0.61 | 0.61 | 0.59 | 0.6 |
| NO_BRIEF | 1 | 0.64 | 0.64 | 0.62 | 0.63 |
| VERIFIED_POLICY_BRIEF | 1 | 0.58 | 0.58 | 0.55 | 0.565 |

## Notes

- Score direction: `min`.
- Inputs are curated valid runs only; exclusions belong in valid-run curation artifacts.
- Endpoint tables support performance claims only when seeds, budget, evaluator, and edit surface are matched.
