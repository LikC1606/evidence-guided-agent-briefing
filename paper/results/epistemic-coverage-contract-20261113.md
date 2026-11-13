# Bidirectional Epistemic Coverage Contracts (ECC): Recomputed Statistical Ledger

- **Campaign**: `egab-coverage-contract-20261111` (frozen `2026-11-13`)
- **Inputs SHA256**: `635f1b86a5d52f0dc88fc9c0d376b6ac1920f84351bd3d14280f319fc21d463d`
- **Frozen `ecc_v2_1_engine.py` SHA256**: `f1163747bba0a170b3551423b05e839817490254519355872bbcd7b130b3e7c0`
- **Unique SQLite tasks**: `390` across `44` distinct SQLite databases (`40` CL-BENCH 2-stage migration on `1` DB + `100` Spider blind-transfer across `20` DBs + `150` disjoint Spider holdout across `18` DBs [`33` distinct Spider DBs] + `100` BIRD-SQL Mini-Dev enterprise tasks across `10` DBs, question overlap = `0`).
- **Statistical unit**: `N=390` unique tasks per model family (`N=290` on CL-BENCH + Spider); `N=780` (`2 x 390`) and `N=580` (`2 x 290`) denote symmetric paired model-question evaluations across `Qwen/Qwen3-8B` (Thinking) and `google/gemma-4-31B-it` (Thinking), accompanied by 20,000-draw stratified task-cluster bootstrap intervals resampling whole tasks (retaining both models together). Earlier ScienceWorld and ALFWorld negative confirmatory conclusions remain unchanged in their own scopes.

## 1. Stage 1 Offline Qualification Audit (160 Historical CL-BENCH Episodes)

- **`ECC v1` (`C1`–`C5`)**: catches **120/143 (83.92%)** voluntary wrong answers (`110` with remaining SQL budget); flags `3/16` uncertified/wrong-table Gettier passes (`0/13` false rejections on certified passes).
- **`ECC v2.1` (`C1`–`C5`, `C3b`, `C4e`, `C5d`)**: catches **133/143 (93.01%)** voluntary wrong answers (`123` with remaining SQL budget; `baseline_7b` `36/36`, `14b_no_exp` `37/39`, `14b_exp` `36/38`, `32b_exp` `24/30`), with `0/8` false rejections on right-partition `32b_exp` passes.

## 2. Per-Suite & Pooled Accuracy Ledger (`ECC v2.1` Frozen, Zero Verifier LLM Calls)

| Suite / Pool | Native | Exec Guard | Free LLM Verifier (Calls) | **ECC v2.1 (0 Verifier Calls)** | ECC vs Native | ECC vs Guard | ECC vs Verifier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen3-8B · CL-BENCH 40Q (Shared-Prefix) | 5/40 | 5/40 | 4/40 (82) | **8/40** | 3W/0L (`p=0.2500`) | 3W/0L (`p=0.2500`) | 4W/0L (`p=0.1250`) |
| Qwen3-8B · CL-BENCH 40Q (Step-0 E2E) | 5/40 | 5/40 | 2/40 (95) | **9/40** | 6W/2L (`p=0.2891`) | 5W/1L (`p=0.2188`) | 8W/1L (`p=0.0391`) |
| Qwen3-8B · Spider Blind-100 (20 DBs) | 52/100 | 79/100 | 79/100 (140) | **81/100** | 29W/0L (`p=3.73e-09`) | 3W/1L (`p=0.6250`) | 2W/0L (`p=0.5000`) |
| Qwen3-8B · Spider Holdout-150 (18 DBs) | 90/150 | 121/150 | 119/150 (211) | **123/150** | 33W/0L (`p=2.33e-10`) | 3W/1L (`p=0.6250`) | 6W/2L (`p=0.2891`) |
| Qwen3-8B · BIRD Mini-Dev 100Q (Shared-Prefix) | 14/100 | 29/100 | 32/100 (228) | **22/100** | 12W/4L (`p=0.0768`) | 1W/8L (`p=0.0391`) | 2W/12L (`p=0.0129`) |
| Qwen3-8B · BIRD Mini-Dev 100Q (Step-0 E2E) | 14/100 | 29/100 | 34/100 (225) | **31/100** | 22W/5L (`p=0.0015`) | 9W/7L (`p=0.8036`) | 7W/10L (`p=0.6291`) |
| **Qwen3-8B Subtotal (E2E + Spider, N=290)** | 147/290 (50.69%) | 205/290 (70.69%) | 200/290 (68.97%, 446) | **213/290 (73.45%)** | 68W/2L (`p=4.21e-18`) | 11W/3L (`p=0.0574`) | 16W/3L (`p=0.0044`) |
| **Qwen3-8B Full Pool (E2E + Spider + BIRD, N=390)** | 161/390 (41.28%) | 234/390 (60.00%) | 234/390 (60.00%, 671) | **244/390 (62.56%)** | 90W/7L (`p=1.75e-19`) | 20W/10L (`p=0.0987`) | 23W/13L (`p=0.1325`) |
| Gemma-4-31B · CL-BENCH 40Q (Shared-Prefix) | 17/40 | 17/40 | 12/40 (41) | **19/40** | 2W/0L (`p=0.5000`) | 2W/0L (`p=0.5000`) | 7W/0L (`p=0.0156`) |
| Gemma-4-31B · CL-BENCH 40Q (Step-0 E2E) | 17/40 | 12/40 | 10/40 (39) | **20/40** | 3W/0L (`p=0.2500`) | 8W/0L (`p=0.0078`) | 11W/1L (`p=0.0063`) |
| Gemma-4-31B · Spider Blind-100 (20 DBs) | 95/100 | 96/100 | 95/100 (106) | **96/100** | 1W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) | 1W/0L (`p=1.0000`) |
| Gemma-4-31B · Spider Holdout-150 (18 DBs) | 140/150 | 141/150 | 141/150 (152) | **141/150** | 1W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) | 1W/1L (`p=1.0000`) |
| Gemma-4-31B · BIRD Mini-Dev 100Q (Shared-Prefix) | 78/100 | 80/100 | 80/100 (100) | **80/100** | 2W/0L (`p=0.5000`) | 0W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) |
| Gemma-4-31B · BIRD Mini-Dev 100Q (Step-0 E2E) | 78/100 | 79/100 | 77/100 (99) | **74/100** | 6W/10L (`p=0.4545`) | 4W/9L (`p=0.2668`) | 5W/8L (`p=0.5811`) |
| **Gemma-4-31B Subtotal (E2E + Spider, N=290)** | 252/290 (86.90%) | 249/290 (85.86%) | 246/290 (84.83%, 297) | **257/290 (88.62%)** | 5W/0L (`p=0.0625`) | 8W/0L (`p=0.0078`) | 13W/2L (`p=0.0074`) |
| **Gemma-4-31B Full Pool (E2E + Spider + BIRD, N=390)** | 330/390 (84.62%) | 328/390 (84.10%) | 323/390 (82.82%, 396) | **331/390 (84.87%)** | 11W/10L (`p=1.0000`) | 12W/9L (`p=0.6636`) | 18W/10L (`p=0.1849`) |
| **Grand Symmetric (SP + Spider, N=580)** | 399/580 (68.79%) | 459/580 (79.14%) | 450/580 (77.59%, 732) | **468/580 (80.69%)** | 69W/0L (`p=3.39e-21`) | 11W/2L (`p=0.0225`) | 21W/3L (`p=0.0003`) |
| **Grand Symmetric (Step-0 E2E + Spider, N=580)** | 399/580 (68.79%) | 454/580 (78.28%) | 446/580 (76.90%, 743) | **470/580 (81.03%)** | 73W/2L (`p=1.51e-19`) | 19W/3L (`p=0.0009`) | 29W/5L (`p=3.86e-05`) |
| **Grand Symmetric Full (SP + Spider + BIRD, N=780)** | 491/780 (62.95%) | 568/780 (72.82%) | 562/780 (72.05%, 1060) | **570/780 (73.08%)** | 83W/4L (`p=3.02e-20`) | 12W/10L (`p=0.8318`) | 23W/15L (`p=0.2559`) |
| **Grand Symmetric Full (Step-0 E2E + Spider + BIRD, N=780)** | 491/780 (62.95%) | 562/780 (72.05%) | 557/780 (71.41%, 1067) | **575/780 (73.72%)** | 101W/17L (`p=1.01e-15`) | 32W/19L (`p=0.0919`) | 41W/23L (`p=0.0328`) |

## 3. Task-Cluster Bootstrap (390 & 290 Unique Questions, Retaining Both Models Together)

- **Full 44-DB Pool (`N=390` clusters / `780` evaluations, Step-0 E2E + Spider + BIRD)**:
  - `ECC v2.1 − Native`: **+10.77 pp**, 95% cluster CI **[+8.33, +13.33] pp**.
  - `ECC v2.1 − Execution Guard`: **+1.67 pp**, 95% cluster CI **[+0.00, +3.33] pp**.
  - `ECC v2.1 − Free LLM Verifier`: **+2.31 pp**, 95% cluster CI **[+0.38, +4.23] pp**.
- **CL-BENCH + Spider Pool (`N=290` clusters / `580` evaluations, Step-0 E2E + Spider)**:
  - `ECC v2.1 − Native`: **+12.24 pp**, 95% cluster CI **[+9.66, +14.83] pp**.
  - `ECC v2.1 − Execution Guard`: **+2.76 pp**, 95% cluster CI **[+1.38, +4.31] pp**.
  - `ECC v2.1 − Free LLM Verifier`: **+4.14 pp**, 95% cluster CI **[+2.24, +6.03] pp**.

## 4. Orthogonal Gate + Scope Factorial Ablation (`Gemma-4-31B-it` CL-BENCH 40Q Step-0 E2E)

- `Native (F=0, B=0, S=0)`: `17/40` (`R=0.1683`, `435` SQL, `1,375,310` tok).
- `ECC Local (F=1, B=1, S=0)`: `16/40` (`R=0.0900`, `483` SQL, `32` rejections, `1,890,485` tok).
- `Stage-Only (F=0, B=0, S=1)`: `22/40` (`R=0.2983`, `287` SQL, `747,274` tok).
- `Forward + Stage (F=1, B=0, S=1)`: `20/40` (`R=0.2933`, `274` SQL, `645,367` tok).
- **`Backward + Stage (F=0, B=1, S=1)`**: **`25/40 (62.50%)`** (`R=0.3317`, `292` SQL, `708,330` tok; vs Native `9W/1L` `p=0.0215`, vs Guard `p=0.0002`, vs Verifier `p=0.0003`).
- **`Full Bidirectional + Stage (F=1, B=1, S=1)`**: **`20/40 (50.00%)`** (`R=0.2950`, global minimum `257` SQL and `617,430` tok).

## 5. Offline Recompute Command

```bash
python paper/analysis/epistemic_coverage_contract.py --check
```
