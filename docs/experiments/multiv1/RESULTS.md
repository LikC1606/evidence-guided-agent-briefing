# MULTIV1 Four-Arm Ablation

This execution keeps the original four-arm design and replaces the single
EGAB treatment with `MULTIV1`:

`NO_PRIOR`, `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, `MULTIV1`

The frozen contract is the anonymous crystal-structure regression task with
1,012 training rows, 253 validation rows, MAE (lower is better), three rounds,
and seeds 101, 202, and 303. There are 36 completed round cells and all have
`status: ok`.

## Aggregate results

`mean_final_mae` below is the final best-so-far MAE averaged over the three
seeds. `mean_best_so_far_auc_mae` is the mean of the incumbent MAE after each
round, also averaged over seeds.

| Arm | Cells | Mean final best-so-far MAE | Mean best-so-far AUC MAE |
| --- | ---: | ---: | ---: |
| NO_PRIOR | 3 | 42.7362 | 61.0898 |
| EVIDENCE_ONLY | 3 | 42.4056 | 42.4056 |
| UNIFORM_PRIOR | 3 | 41.4581 | 41.4581 |
| MULTIV1 | 3 | 43.6243 | 45.8812 |

Relative to `MULTIV1`, the final best-so-far MAE differences are:

| Comparison | MULTIV1 - control |
| --- | ---: |
| MULTIV1 vs NO_PRIOR | +0.8880 |
| MULTIV1 vs EVIDENCE_ONLY | +1.2187 |
| MULTIV1 vs UNIFORM_PRIOR | +2.1662 |

Negative values would favor MULTIV1. These are exploratory ablation results;
the analysis output explicitly keeps `confirmatory_claim_allowed` false.

The post-run analysis found that the controlled fallback executor confounded
startup prior content with arm-specific route schedules and incorrectly mapped
scientific belief candidates to prediction ensembles. See `DIAGNOSIS.md` for
the causal limitations and `PROTOCOL_V2.md` for the corrected matched design.

## Round-3 routes

| Seed | Arm | Final route | Raw round-3 MAE |
| ---: | --- | --- | ---: |
| 101 | NO_PRIOR | coupling | 47.0781 |
| 101 | EVIDENCE_ONLY | coupling | 47.0781 |
| 101 | UNIFORM_PRIOR | uniform_ensemble | 59.4294 |
| 101 | MULTIV1 | multiv1_balanced | 51.5413 |
| 202 | NO_PRIOR | coupling | 45.3300 |
| 202 | EVIDENCE_ONLY | coupling | 45.3300 |
| 202 | UNIFORM_PRIOR | uniform_ensemble | 59.4403 |
| 202 | MULTIV1 | multiv1_balanced | 51.9671 |
| 303 | NO_PRIOR | coupling | 44.3596 |
| 303 | EVIDENCE_ONLY | coupling | 44.3596 |
| 303 | UNIFORM_PRIOR | uniform_ensemble | 57.9850 |
| 303 | MULTIV1 | multiv1_balanced | 49.9308 |

## Reproducibility

- Frozen package: `frozen/`
- Quest deployment: `F:\Work\EGAB\deepsc\home\quests\phonons-multiv1-s{seed}-*`
- Round archives and method hashes: `results/` and each quest's `rounds/round-00X/`
- Machine-readable aggregate: `analysis/ANALYSIS.json`
- Full row list: `results/ALL_RESULTS.json`
- Executor: `execute_multiv1_ablation.py`

The DeepScientist API runner was separately attempted, but its Windows MCP
runtime-reference call repeatedly stalled or returned a broken pipe before
producing a score. The completed measurements therefore use the controlled
DeepScientist runtime Python environment and the frozen quest `evaluate.py`,
with the same data, metric, split, allowed edit surface, and round contract.
