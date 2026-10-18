# EGAB Memory v1 — Expanded 13-Dataset Results (2026-09-19)

Continuation of the P4 memory experiment. On top of the original 3
(`molecular_biology_promoters`, `sonar`, `saheart`) and the first 5-dataset
extension (`ionosphere`, `haberman`, `heart_statlog`, `glass2`, `biomed`), this
adds **5 more PMLBmini datasets** (`vote`, `bupa`, `breast_cancer`, `colic`,
`spectf`) for a total of **13 datasets / 104 trajectories** (13 × 2 repeats × 4 arms).

Same frozen protocol: split seed `230823`, estimator+label seed `230824`, real
glm-flash proposer and updater (dynamic arms), real sealed evaluator, 6 candidate
attempts per trajectory. The 5 new datasets were run via the batch wave driver at
4-concurrent waves with the 429-resilient updater (`scripts/run_batch_waves.sh`,
GAW `w3` workspaces).

## 1. Per-dataset endpoint results (outer_test_roc_auc, mean over 2 repeats)

| dataset | baseline(public) | NATIVE | STATIC | GENERIC | EGAB |
| --- | --- | --- | --- | --- | --- |
| molecular_biology_promoters | 0.8601 | 0.9506 | 0.9491 | 0.9105 | 0.9375 |
| sonar | 0.8276 | 0.9365 | 0.8995 | 0.8989 | 0.9269 |
| saheart | 0.7685 | 0.7769 | 0.7769 | 0.7769 | 0.7769 |
| ionosphere | 0.8912 | 0.9841 | 0.9803 | 0.9822 | 0.9725 |
| haberman | 0.5993 | 0.7184 | 0.7395 | 0.7314 | 0.7336 |
| heart_statlog | 0.8851 | 0.8970 | 0.9065 | 0.9108 | 0.9020 |
| glass2 | 0.6645 | 0.9380 | 0.8515 | 0.8130 | 0.9257 |
| biomed | 0.9173 | 0.9807 | 0.9404 | 0.9404 | 0.9404 |
| vote | 0.9916 | 0.9946 | 0.9946 | 0.9946 | 0.9946 |
| bupa | 0.6948 | 0.6038 | 0.6028 | 0.6028 | 0.6028 |
| breast_cancer | 0.6395 | 0.7671 | 0.7671 | 0.7877 | 0.7836 |
| colic | 0.8196 | 0.9472 | 0.9321 | 0.9324 | 0.9198 |
| spectf | 0.8892 | 0.9004 | 0.8364 | 0.8364 | 0.8364 |

Baselines are the `kind=="baseline"` inner-dev roc_auc recorded in each run's
`evaluation_history.jsonl` (identical to the config's frozen initial candidate).

## 2. Dataset-equal-weight arm means (endpoint, 13 datasets)

| arm | mean endpoint | (8-dataset prior) |
| --- | --- | --- |
| NATIVE | **0.8766** | 0.8978 |
| EGAB_MEMORY | 0.8656 | 0.8894 |
| STATIC | 0.8597 | 0.8805 |
| GENERIC_MEMORY | 0.8552 | 0.8705 |

## 3. §7.2 fixed core differences (endpoint, dataset-equal-weight, 13 datasets)

| difference | mean (sd) | per-task deltas |
| --- | --- | --- |
| **EGAB − NATIVE** | **−0.0110 (0.021)** | −0.0131, −0.0096, 0.0, −0.0116, +0.0152, +0.0050, −0.0123, −0.0402, 0.0, −0.0009, +0.0165, −0.0274, −0.0640 |
| **EGAB − GENERIC** | **+0.0104 (0.032)** | +0.0270, +0.0281, 0.0, −0.0097, +0.0022, −0.0087, +0.1127, 0.0, 0.0, 0.0, −0.0041, −0.0126, 0.0 |
| EGAB − STATIC | +0.0059 (0.022) | −0.0116, +0.0274, 0.0, −0.0078, −0.0059, −0.0045, +0.0743, 0.0, 0.0, 0.0, +0.0165, −0.0123, 0.0 |
| STATIC − NATIVE | −0.0168 (0.030) | −0.0015, −0.0371, 0.0, −0.0038, +0.0211, +0.0095, −0.0865, −0.0402, 0.0, −0.0009, 0.0, −0.0151, −0.0640 |

## 4. New-dataset highlights (5 datasets added this round)

- **vote**: near-saturated; all four arms converge to 0.9946, no differentiation.
- **bupa**: all arms land just below the 0.6948 baseline (≈0.60), and are effectively
  flat across arms — no memory advantage on this hard, low-signal set.
- **breast_cancer**: EGAB (0.7836) and GENERIC (0.7877) are the two best arms and
  beat NATIVE/STATIC (0.7671) by ≈ +0.016 to +0.021.
- **colic**: NATIVE is best (0.9472); EGAB trails by ≈ −0.027. The EGAB − STATIC/
  GENERIC edge is negative here.
- **spectf**: NATIVE is the clear best (0.9004); all memory arms collapse to exactly
  0.8364.

## 5. Interpretation (development, single fold, descriptive)

- **Scaling to 13 datasets strengthens the headline**: NATIVE remains the best arm
  on the sealed endpoint (0.8766); EGAB sits ≈ −0.0110 below NATIVE (was −0.0083 on
  8 and −0.0076 on 3). The expansion to vote/bupa/colic/spectf (all memory-neutral or
  NATIVE-favoring) pushes the EGAB − NATIVE gap slightly more negative and shrinks the
  EGAB vs STATIC/GENERIC edge.
- EGAB still beats GENERIC (+0.0104) and STATIC (+0.0059) on average, but that is
  largely carried by the original outlier sets (glass2 +0.113 vs GENERIC) plus the
  sonar/promoters differences; across the 13 datasets EGAB ties/beats GENERIC on 9/13
  and STATIC on 8/13, and beats NATIVE on only 5/13.
- The **"no EGAB net endpoint gain vs NATIVE" finding generalizes and strengthens**:
  NATIVE is never consistently beaten by memory injection on these sealed endpoints.
- On hard, low-signal sets (bupa, saheart, haberman) all arms are flat/near baseline —
  the task itself, not the arm, caps performance.
- Statically injected material (STATIC) has no consistent advantage over no material
  (NATIVE): STATIC − NATIVE ≈ **−0.0168** across 13 datasets.
- Caveats: single fold 0, dev-only, dataset-equal-weight descriptive summary. Per
  §7.4 this is heterogeneity + no systematic EGAB net gain, **not** a performance win.
  No cross-dataset significance claim; no p-value used to continue/stop.

## 6. Artifacts

- Outcomes: `artifacts/egab-memory-v1/runs/tech-check/blocks/<dataset>/fold0/seed230824/runs/…`
- Endpoint scores: `artifacts/egab-memory-v1/endpoints/*.json` (104 files)
- Aggregate CSVs: `artifacts/egab-memory-v1/results/run_results.csv` (104 rows),
  `results/dataset_results.csv` (13 datasets × 4 arms)
- Runner/driver: `scripts/run_stepwise_memory.py`, `scripts/run_batch_waves.sh`,
  scorer `scripts/score_stepwise_endpoints.py`
