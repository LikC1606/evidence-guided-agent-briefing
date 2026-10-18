# EGAB Memory v1 — Expanded Cross-Dataset Results (2026-09-19)

> **Superseded by the 13-dataset expansion** — see
> `egab-memory-v1-expanded-results-13datasets-20260919.md` (adds vote, bupa,
> breast_cancer, colic, spectf; 104 trajectories total). Kept here for the
> 8-dataset snapshot.

Extension of the P4 memory experiment to **5 additional PMLBmini datasets**
(`ionosphere`, `haberman`, `heart_statlog`, `glass2`, `biomed`) on top of the
original 3 (`molecular_biology_promoters`, `sonar`, `saheart`). Same protocol as the
frozen 24-trajectory matrix: seed convention `split 230823` / estimator+label 230824,
real glm-flash proposer (and updater for the dynamic arms), real sealed evaluator,
6 candidate attempts per traj. Added **40 trajectories** (5 datasets × 2 repeats × 4
arms); with the 24 earlier ones this report covers **64 trajectories / 8 datasets**.

## 1. Method / protocol notes

- New blocks materialized via the P4 adapter with `--split-seed 230823
  --agent-seed 230824 --outer-fold 0` (identical to the original blocks; the frozen
  config's `split_seed=230823` matches the split manifests — working-log §18
  correction).
- Runs executed at 4-concurrent waves (8-concurrent hit transient glm-flash HTTP 429s
  that killed runs; a bounded retry-with-backoff was added to
  `scripts/memory_updater.py` for transient 429s on *uncommitted* proposal/update
  calls, which fixed the dynamic arms on the larger batch).
- Baselines (public inner-dev): ionosphere 0.8912, haberman 0.5993, heart_statlog
  0.8851, glass2 0.6645, biomed 0.9173.

## 2. Per-dataset endpoint results (outer_test_roc_auc, mean over 2 repeats)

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

## 3. Dataset-equal-weight arm means (endpoint)

| arm | mean endpoint | (3-dataset prior) |
| --- | --- | --- |
| NATIVE | **0.8978** | 0.8880 |
| EGAB_MEMORY | 0.8894 | 0.8804 |
| STATIC | 0.8805 | 0.8751 |
| GENERIC_MEMORY | 0.8705 | 0.8621 |

## 4. §7.2 fixed core differences (endpoint, dataset-equal-weight, 8 datasets)

| difference | mean (sd) | per-task deltas |
| --- | --- | --- |
| **EGAB − NATIVE** | **−0.0083 (0.015)** | promoters −0.0131, sonar −0.0096, saheart 0.0, ionosphere −0.0116, haberman +0.0152, heart_statlog +0.0050, glass2 −0.0123, biomed −0.0402 |
| **EGAB − GENERIC** | **+0.0189 (0.038)** | 0.027, 0.0281, 0.0, −0.0097, 0.0022, −0.0088, +0.1127 (glass2), 0.0 |
| EGAB − STATIC | +0.0090 (0.027) | −0.0116, 0.0274, 0.0, −0.0078, −0.0059, −0.0045, +0.0743, 0.0 |
| STATIC − NATIVE | −0.0173 | −0.0015, −0.0371, 0.0, −0.0038, +0.0211, +0.0095, −0.0865, −0.0402 (glass2/biomed) |

## 5. Interpretation (development, single fold, descriptive)

- **Expanding from 3 to 8 datasets does not change the headline.** NATIVE remains the
  best arm on the sealed endpoint (0.8978); EGAB is below NATIVE by ≈ −0.0083 across
  8 datasets (was −0.0076 on 3). The "no EGAB net endpoint gain vs NATIVE" finding
  **generalizes** to the larger set.
- EGAB still beats GENERIC (+0.0189) and STATIC (+0.0090) on average, but that is
  mostly driven by a single glass2 outlier (GENERIC/STATIC collapsed to ≈0.81–0.85
  while EGAB/NATIVE held ≈0.93) plus the original 3-set differences; it is not a
  consistent EGAB edge.
- Statically injected material (STATIC) has no consistent advantage over no material
  (NATIVE): STATIC − NATIVE ≈ −0.0173.
- Hard sets (haberman baseline 0.599, saheart) show all arms near/above baseline but
  with small absolute margins and no arm ranking that favors memory.
- Caveats: single fold 0, dev-only, dataset-equal-weight descriptive summary. Per §7.4
  this is heterogeneity + no systematic EGAB net gain, **not** a performance win. No
  cross-dataset significance claim; no p-value used to continue/stop.

## 6. Artifacts

- Outcomes: `artifacts/egab-memory-v1/runs/tech-check/blocks/<dataset>/fold0/seed230824/runs/…`
- Endpoint scores: `artifacts/egab-memory-v1/endpoints/*.json` (64 files)
- Aggregate CSVs: `artifacts/egab-memory-v1/results/run_results.csv`,
  `results/dataset_results.csv` (to be refreshed with the 8 datasets)
- Runner/driver: `scripts/run_stepwise_memory.py`, `scripts/run_batch_waves.sh`,
  scorer `scripts/score_stepwise_endpoints.py`
