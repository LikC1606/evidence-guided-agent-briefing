# Bidirectional Epistemic Coverage Contracts for Relational Tool-Using Agents

**Status**: Frozen implementation, three-benchmark 44-database two-family evaluation (`N = 780`), and 8-arm orthogonal factorial completed `2026-11-14` (advancing **Direction A** from [collaborative-frontier-20261111.md](collaborative-frontier-20261111.md)).
- **Production module & CLI**: [`scripts/epistemic_coverage_contract.py`](../scripts/epistemic_coverage_contract.py), exposed via `egab coverage-contract` and `from egab import EpistemicCoverageContract` (see [SDK/CLI guide](../docs/epistemic-coverage-contracts.md)).
- **Offline reproducible ledger**: [`paper/results/epistemic-coverage-contract-20261113.md`](results/epistemic-coverage-contract-20261113.md), [`paper/results/epistemic-coverage-contract-20261113.json`](results/epistemic-coverage-contract-20261113.json), [`paper/results/epistemic-coverage-contract-20261113-inputs.json`](results/epistemic-coverage-contract-20261113-inputs.json), verified via `python paper/analysis/epistemic_coverage_contract.py --check` (`0` model calls, Python stdlib only).
- **Scope separation**: All earlier confirmatory and replication findings in ScienceWorld (`not_supported`, `p = 0.125`; 13-target `p = 0.461`), ALFWorld collaboration (`front − absent` `p = 1`; revision 6 `0/30`), and multi-agent LLM helper variants in [manuscript.md](manuscript.md) and [experiments/README.md](../experiments/README.md) remain unchanged and unpooled in their respective scopes.

---

## Abstract

When tool-using language agents query relational databases under finite step budgets and silent schema migrations, two symmetric failure modes dominate: *wasteful pre-query exploration* (re-issuing duplicate queries, re-filtering known catalogs, or probing nonexistent tables/columns that burn scarce execution budget) and *premature unanchored submission* (submitting answers from metadata alone, `LIMIT`-capped samples, uninspected cent-vs-dollar or millisecond-vs-second columns, row-level `!=` instead of relational anti-joins, or uncertified partition tables). A natural alternative—attaching a free-form LLM verifier before submission—incurs substantial extra inference calls and frequently *degrades* strong reasoning models by falsely rejecting valid answers and exhausting SQL budgets in unproductive retry loops.

We introduce **Bidirectional Epistemic Coverage Contracts (`ECC v2.1`)**, a deterministic, **zero-LLM-call** runtime verification wrapper over public SQLite tool receipts. ECC maintains a monotonic, stage-scoped certificate store $\mathcal{C}_t$ (automatically invalidated upon schema-migration notices or stage transitions) and enforces two lightweight gates: a **Forward Pre-Query Gate (`F1`–`F3`)** that intercepts subsumed or schema-contradicted SQL queries at zero environment query cost, and a **Backward Pre-Answer Gate (`C1`–`C5`, `C3b`, `C4e`, `C5d`)** that withholds `ANSWER` actions until witnessed receipts satisfy grounding, population-aggregation, column-scale/sibling, quantifier/anti-join, and partition-certification obligations.

Across **390 unique SQLite tasks** spanning **44 distinct databases** (`40` two-stage schema-migration tasks in CL-BENCH + `250` Spider tasks across `33` DBs + `100` dirty enterprise BIRD-SQL Mini-Dev tasks across `10` DBs) and **two reasoning model families** (`Qwen/Qwen3-8B` Thinking and `google/gemma-4-31B-it` Thinking; **`N = 780` = `2 × 390` paired model-question evaluations**), frozen `ECC v2.1` achieves **`575/780` (`73.72%`)** under Step-0 End-to-End + Spider + BIRD with **0 verifier LLM calls**, outperforming Native execution (`491/780`, `62.95%`, `101W/17L`, exact McNemar `p = 1.01e-15`, 390-cluster bootstrap `+10.77 pp` `[+8.33, +13.33]`), a Free-Form LLM Verifier (`557/780`, `71.41%`, `1,067` extra LLM calls, `41W/23L`, `p = 0.0328`, `+2.31 pp` `[+0.38, +4.23]`), and a deterministic Execution Guard (`562/780`, `72.05%`, `+1.67 pp` `[+0.00, +3.33]`; and **`470/580`** vs `399`/`454`/`446`, `p <= 0.0009` across the 34-DB CL-BENCH + Spider pool). Furthermore, an 8-arm orthogonal `(F, B, S)` Step-0 E2E factorial on `google/gemma-4-31B-it` CL-BENCH (`40` tasks) reveals a sharp Pareto frontier: **`Backward + Stage` (`0,1,1`)** reaches **`25/40` (`62.5%`, `R = 0.3317`, `9W/1L`, `p = 0.0215` vs Native, `-48.5%` tokens)**, while **`Full ECC v2.1` (`1,1,1`)** achieves **`20/40`** (`p = 0.0078` vs Guard; `p = 0.0063` vs Verifier) at the global SQL (**`-40.92%`**, `435 → 257`) and token (**`-55.11%`**, `1,375,310 → 617,430`) minimum.

---

## 1. Problem Diagnosis & Motivation

Prior iterations in this repository tested multi-agent natural-language collaboration (`EGAB` helper agent) across ScienceWorld, ALFWorld, and CL-BENCH SQLite tasks ([manuscript.md](manuscript.md), [RESEARCH_STATUS.md](../docs/RESEARCH_STATUS.md)). While interactive LLM helpers occasionally rescued isolated questions, they introduced high token overhead, prompt-position fragility, and unverified natural-language advice that failed to yield reproducible net task gains. In parallel, our 10-agent design review ([collaborative-frontier-20261111.md](collaborative-frontier-20261111.md), Direction A) identified a sharper structural gap in relational tool use: **execution success does not imply epistemic coverage**.

Specifically, an agent interacting with a SQLite environment via `QUERY(sql)` and `ANSWER(val)` suffers from two coupled pathologies:

1. **Silent Semantic Failure Without SQL Errors**: Unlike syntax errors (`OperationalError`), epistemic errors return valid, non-empty SQL tables:
   - *Scale & Sibling Blindness*: Querying `AVG(prc)` returns `3199.00` without error, even when `prc` stores cents and an uninspected sibling column `prc_usd` stores dollars (`31.99`), or `ts` stores milliseconds (`~1.6e12`) while `WHERE ts >= 1577836800` compares against seconds and silently returns `0`.
   - *Partition Misbinding & Subcategory Over-filtering*: In partitioned or migrated schemas (`items_g1`, `items_g2`, `items_g3`), querying `SELECT DISTINCT main_cat ... LIMIT 5` returns alphabetical outliers rather than majority domain roles, or adding `WHERE main_cat = 'All Electronics'` silently drops `Computers` and `Camera & Photo` rows belonging to the electronics partition.
   - *Relational Quantifier Fallacies*: Answering a universal exclusion question (*"materials that cannot be found in any flawed shipment"*) via `SELECT DISTINCT material FROM shipments WHERE status != 'flawed'` returns every material that appeared in *at least one* non-flawed shipment—an existential negation fallacy in 1-to-many relations that requires `EXCEPT`, `NOT IN`, `NOT EXISTS`, or `HAVING COUNT(...) = 0`.
2. **Why Free-Form LLM Verifiers Backfire on Strong Actors**: When a separate LLM verifier reviews `(question, trace, proposed_answer)` without deterministic formal rules, it exhibits asymmetric noise: on straightforward queries it adds latency and LLM calls, while on complex multi-partition tasks it frequently hallucinates objections against *correct* SQL derivations, forcing strong actors (`Gemma-4-31B`) to abandon valid answers or exhaust their 15-query budget. Conversely, a simple **Single-Query Execution Guard** (blocking `ANSWER` only when no non-error `SELECT` receipt exists or the last SQL errored) catches trivial syntax crashes on static schemas (such as Spider) but is completely blind to every non-error semantic trap above.

---

## 2. Method: Bidirectional Epistemic Coverage Contracts (`ECC v2.1`)

### 2.1 Stage-Scoped Monotonic Certificate Store $\mathcal{C}_t$

For each episode within database stage $s$, ECC maintains an episode store $\mathcal{C}^{\text{ep}}_t$ and an optional stage-persistent store $\mathcal{C}^{\text{stage}}_s$ containing only deductive facts witnessed directly in public tool receipts:
- **Catalog completeness & table existence**: `tables` (witnessed existing tables), `nonexistent_tables` (tables proven absent via `no such table` or empty `PRAGMA table_info`), and `catalog_complete` (set when `SELECT ... FROM sqlite_master WHERE type='table'`, `.tables`, or `PRAGMA table_list` returns fewer than 50 user tables).
- **Schema & column scale certificates**: `pragma_certified_tables` and `complete_schemas` (tables inspected via `PRAGMA table_info(T)` or `SELECT * FROM T` with $\ge 3$ columns), `schemas[T]` (witnessed columns), `nonnull_cols` (witnessed `(T, col)` pairs with non-null values), `raw_sampled_cols` (columns observed in non-aggregated `SELECT` rows), and `col_num_ranges[(T, col)] = (min, max)`.
- **Majority partition-role certificates**: `group_domains[g]` recording domain labels (`office`, `electronics`, `musical`) only when an unfiltered non-`DISTINCT` sample ($\ge 5$ rows) or full `GROUP BY` count ($\ge 50$ total weight) shows $\ge 40\%$ majority weight for partition `g` (preventing alphabetical `SELECT DISTINCT ... LIMIT k` contamination).
- **Migration invalidation**: Whenever `stage_id` changes or the episode prompt contains an explicit `NOTICE:` migration banner, $\mathcal{C}^{\text{stage}}_s$ is wiped cleanly to prevent stale-schema poisoning across database migrations.

### 2.2 Forward Pre-Query Gate (`F1`–`F3`, Zero Native SQL Cost)

Before `QUERY(sql)` is sent to the SQLite environment, `check_pre_query_contract(sql, local_store)` checks four deterministic conditions:
- **`F1_SUBSUMED_DUPLICATE_QUERY`**: Normalized `sql` was already executed in the current episode; returns the cached observation immediately (`0` environment queries spent).
- **`F2a_SUBSUMED_CATALOG_FILTER` / `F2a_SUBSUMED_CATALOG_QUERY`**: `catalog_complete` is already certified and `sql` re-queries `sqlite_master`; returns the matching subset and complete table list immediately.
- **`F2b_CONTRADICTED_MISSING_TABLE`**: `sql` or `PRAGMA table_info` references a base table outside a certified complete catalog (excluding CTE names) or inside `nonexistent_tables`.
- **`F3_CONTRADICTED_MISSING_COLUMN`**: In a non-compound query (explicitly exempting `UNION`, `INTERSECT`, and `EXCEPT` where short aliases like `t1` are reused across branches), a qualified reference `alias.col` resolves to a table $T \in \text{complete\_schemas}$ with $\text{col} \notin \text{schemas}[T]$; returns the full valid column list of $T$.

### 2.3 Backward Pre-Answer Gate (`C1`–`C5`, `C3b`, `C4e`, `C5d`)

Before `ANSWER(a)` terminates the episode, `check_v2_1_answer_contract` verifies that $a$ is supported by the episode's non-error data receipts:
- **`C1` (Receipt & Same-Partition Value Grounding)**: Requires at least one non-error data `SELECT` receipt (`C1_NO_DATA_RECEIPT`; `PRAGMA`/`sqlite_master` alone are rejected) and requires $a$ (or a rounded numeric value / two-value ratio from receipts on the *same* partition for single-domain tasks) to be witnessed (`C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE`).
- **`C2` (Sample-to-Population Extrapolation)**: Rejects numeric answers backed only by `LIMIT`-truncated row samples (`rows >= LIMIT` or `>= 50`) without any unrestricted aggregate (`COUNT`, `AVG`, `SUM`, `MIN`, `MAX`) or `OFFSET` median query (`C2_SAMPLE_TO_POPULATION`).
- **`C3` & `C3b` (Zero-Count Anchoring, Unit Scale, & Sibling Columns)**:
  - `C3_UNANCHORED_ZERO`: Rejects `0` / empty answers when `WHERE` filters reference columns without any prior non-null witness, unenumerated `LIKE` patterns, or second-scale epoch thresholds (`1e9..2e10`) against uninspected or millisecond-scale (`> 1e11`) columns.
  - `C3b_UNCERTIFIED_SCHEMA_FOR_UNIT_COLUMN`, `C3b_UNANCHORED_UNIT_SCALE`, `C3b_UNINSPECTED_SIBLING_COLUMN`, `C3b_UNIT_SCALE_MISMATCH`: When the supporting SQL touches sensitive unit/status columns (`prc`, `price`, `cost`, `amount`, `ts`, `timestamp`, `epoch`, `vrf`, `verif`, `status`), requires `PRAGMA table_info` certification, raw non-aggregated value sampling, side-by-side sampling of schema siblings (e.g., `prc` vs `prc_usd`, `vrf` vs `verified_status`, `ts` vs `review_year`), and flags cent-scale `prc` when the prompt asks for dollars (`$`) and `prc / prc_usd > 20`.
- **`C4a`–`C4e` (Relational Scope, Ratio, Date, Fanout, & Universal Exclusion)**:
  - Flags unqualified subquery column capture by an outer table (`C4a`), tautological `AVG(CASE WHEN P ...)` where `WHERE` already enforces `P` (`C4b`), `datetime(...) <= 'YYYY-MM-DD'` midnight truncation (`C4c`), product-count `JOIN` fanout (`C4d`), and **existential negation fallacy (`C4e_EXISTENTIAL_NEGATION_FALLACY`)** when a universal-exclusion prompt (*"cannot be found"*, *"never"*, *"without any"*, *"have no"*) is answered using `!=` / `<>` without an anti-join (`EXCEPT`, `NOT IN`, `NOT EXISTS`, `IS NULL`, or `HAVING ... = 0`).
- **`C5a`–`C5d` (Partition Certification & Subcategory Over-filtering)**:
  - Rejects answers on single-domain tasks (`office`, `electronics`, `musical`) if a required attribute table was never queried (`C5b`), if the queried `g1`/`g2`/`g3` partition's certified majority domain contradicts the target (`C5a`), if the partition role has not yet been certified (`C5c`), or if `WHERE main_cat = ...` redundantly subsets a dedicated domain partition when no explicit subcategory was requested (`C5d`).

When any backward clause fires and actor/SQL budget remains, ECC withholds `ANSWER` and returns the deterministic list of violated contract obligations so the actor can execute the missing SQL check.

---

## 3. Experimental Design & Baselines

### 3.1 Benchmarks & Statistical Unit (`N = 390` Unique Tasks, `44` Databases)

To test dynamic schema-migration traps, clean cross-domain generalization, and dirty enterprise schemas without rule overfitting, we froze `ECC v2.1` (`SHA256: f1163747bba0a170b3551423b05e839817490254519355872bbcd7b130b3e7c0`) and evaluated across four benchmark suites totaling **390 unique SQLite tasks across 44 distinct databases**:
1. **CL-BENCH 40Q (`1` DB, 2-Stage Schema Migration)**: `40` multi-step e-commerce analytics tasks (`q00`–`q19` in Stage 1; `q20`–`q39` in Stage 2 after an announced schema migration altering partition assignments, column scales `prc`/`prc_usd`, verification flags `vrf`/`verified_status`, and legacy attribute feeds), max `15` environment SQL queries per question, evaluated under Shared-Prefix (SP), Step-0 End-to-End (E2E), and an 8-arm orthogonal `(F, B, S)` E2E factorial on `Gemma-4-31B-it`.
2. **Spider Blind-Transfer 100Q (`20` DBs)**: `100` cross-domain relational SQLite tasks across `20` distinct public Spider databases (`5` tasks per database, max `10` SQL queries).
3. **Spider Disjoint Holdout 150Q (`18` DBs)**: `150` additional cross-domain Spider tasks (`0` overlapping `db_id||question` pairs with Blind-100; `33` distinct Spider databases across the `250` Spider tasks).
4. **BIRD-SQL Mini-Dev 100Q (`10` Dirty Enterprise DBs)**: `100` deterministic scalar `WHERE`/`JOIN`/`HAVING` tasks across `10` official BIRD Mini-Dev SQLite databases (`california_schools`, `card_games`, `codebase_community`, `european_football_2`, `financial`, `formula_1`, `student_club`, `superhero`, `thrombosis_prediction`, `toxicology`; `81` challenging, `14` moderate, `5` simple; max `12` SQL queries), evaluated under both SP and Step-0 E2E (`1 + 33 + 10 = 44` distinct SQLite databases, zero database or question overlap across benchmarks).

**Models & Paired Statistical Protocol**: Every suite and arm was evaluated symmetrically on two open-weight reasoning model families:
- **`Qwen/Qwen3-8B`** (`enable_thinking=True`, temperature `0.0`)
- **`google/gemma-4-31B-it`** (thinking enabled, temperature `0.0`, **zero tuning or rule edits** after freezing `ECC v2.1`)

We report per-suite and per-model (`N = 390` and `N = 290` unique tasks) exact two-sided McNemar tests alongside symmetric two-family totals (**`N = 780` = `2 × 390`** and **`N = 580` = `2 × 290`** paired model-question evaluations) accompanied by **20,000-draw stratified task-cluster bootstrap 95% confidence intervals** that resample whole unique tasks while keeping both models' outcomes on task $i$ coupled.

### 3.2 Control Baselines

Every benchmark compares four matched arms under identical actor prompts, temperature (`0.0`), and native SQL query caps (`15` per episode):
1. **`native`**: Unmodified actor loop (`QUERY` / `ANSWER`).
2. **`single_query_guard` (Execution Guard)**: Deterministic simple control that blocks `ANSWER` only if zero non-error `SELECT` queries have succeeded or the latest SQL returned an execution error / empty error state (`0` verifier LLM calls).
3. **`free_llm_verifier` (Free-Form LLM Verifier)**: Invokes the same backbone LLM as an independent natural-language verifier on `(question, SQL_receipt_trace, candidate_answer)` before accepting `ANSWER` (`1+` extra LLM calls per submission attempt).
4. **`ecc_v2_1` (Frozen Bidirectional Epistemic Coverage Contract)**: Enforces `F1`–`F3` pre-query and `C1`–`C5`, `C3b`, `C4e`, `C5d` pre-answer with stage-scoped certificates (`0` verifier LLM calls).

---

## 4. Empirical Results

### 4.1 Stage 1 Offline Qualification Audit & Stage 2 Unthinking Ceiling

Before running large-scale Thinking campaigns, two diagnostic stages clarified ECC's operating boundaries:
- **Stage 1 Offline Audit (`160` historical CL-BENCH trajectories across `baseline_7b`, `14b_no_exp`, `14b_exp`, `32b_exp`)**: Replaying `ECC v1` (`C1`–`C5`) caught **`120/143` (`83.92%`)** voluntary wrong answers (`110` with remaining SQL budget) with `0/13` false rejections on certified passes (`3/16` uncertified/wrong-table Gettier passes flagged). Upgrading to `ECC v2.1` (`+C3b, C4e, C5d`) increased voluntary wrong-answer recall to **`133/143` (`93.01%`)** (`123` with remaining SQL budget: `36/36` on `7B`, `37/39` on `14B-no-exp`, `36/38` on `14B-exp`, `24/30` on `32B-exp`), with `0/8` false rejections on certified right-partition `32B` passes (`6/16` total historical passes flagged because those trajectories omitted `PRAGMA table_info` or over-filtered `main_cat`; online closed-loop repair prompts instruct the actor to run the missing check).
- **Stage 2 Unthinking Actor Ceiling (`Qwen/Qwen3-8B`, `enable_thinking=False`, CL-BENCH 40Q)**: Without reasoning tokens, Native scored `1/40`, Single-Query Guard `4/40`, Free LLM Verifier `5/40`, `ECC v1` `4/40`, and strict early `bi_ecc_v1` `2/40`. When an unthinking 8B actor cannot synthesize multi-join/anti-join repair SQL from structured error diagnostics, contract rejections alone cannot supply missing SQL synthesis capacity. Enabling native chain-of-thought reasoning (`Thinking`) unlocked closed-loop contract repair in Stages 3–5.

### 4.2 Main Per-Suite & Two-Family Accuracy Ledger (`ECC v2.1` Frozen)

| Suite / Pool | Native | Exec Guard | Free LLM Verifier (Calls) | **ECC v2.1 (0 Verifier Calls)** | ECC vs Native | ECC vs Guard | ECC vs Verifier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `Qwen3-8B` · CL-BENCH 40Q (Shared-Prefix) | 5/40 | 5/40 | 4/40 (82) | **8/40** | 3W/0L (`p=0.2500`) | 3W/0L (`p=0.2500`) | 4W/0L (`p=0.1250`) |
| `Qwen3-8B` · CL-BENCH 40Q (Step-0 E2E) | 5/40 | 5/40 | 2/40 (95) | **9/40** | 6W/2L (`p=0.2891`) | 5W/1L (`p=0.2188`) | **8W/1L (`p=0.0391`)** |
| `Qwen3-8B` · Spider Blind-100 (20 DBs) | 52/100 | 79/100 | 79/100 (140) | **81/100** | **29W/0L (`p=3.73e-09`)** | 3W/1L (`p=0.6250`) | 2W/0L (`p=0.5000`) |
| `Qwen3-8B` · Spider Holdout-150 (18 DBs) | 90/150 | 121/150 | 119/150 (211) | **123/150** | **33W/0L (`p=2.33e-10`)** | 3W/1L (`p=0.6250`) | 6W/2L (`p=0.2891`) |
| `Qwen3-8B` · BIRD Mini-Dev 100Q (SP, 10 DBs) | 14/100 | 29/100 | 32/100 (228) | 22/100 | 12W/4L (`p=0.0768`) | 1W/8L (`p=0.0391`) | 2W/12L (`p=0.0129`) |
| `Qwen3-8B` · BIRD Mini-Dev 100Q (Step-0 E2E) | 14/100 | 29/100 | 34/100 (225) | **31/100** | **22W/5L (`p=0.0015`)** | 9W/7L (`p=0.8036`) | 7W/10L (`p=0.6291`) |
| **`Qwen3-8B` Subtotal (E2E + Spider, 34 DBs)** | 147/290 (50.69%) | 205/290 (70.69%) | 200/290 (68.97%, 446) | **213/290 (73.45%)** | **68W/2L (`p=4.21e-18`)** | 11W/3L (`p=0.0574`) | **16W/3L (`p=0.0044`)** |
| **`Qwen3-8B` Full Pool (E2E + Spider + BIRD, 44 DBs)** | 161/390 (41.28%) | 234/390 (60.00%) | 234/390 (60.00%, 671) | **244/390 (62.56%)** | **90W/7L (`p=1.75e-19`)** | 20W/10L (`p=0.0987`) | 23W/13L (`p=0.1325`) |
| `Gemma-4-31B` · CL-BENCH 40Q (Shared-Prefix) | 17/40 | 17/40 | 12/40 (41) | **19/40** | 2W/0L (`p=0.5000`) | 2W/0L (`p=0.5000`) | **7W/0L (`p=0.0156`)** |
| `Gemma-4-31B` · CL-BENCH 40Q (Step-0 E2E) | 17/40 | 12/40 | 10/40 (39) | **20/40** | 3W/0L (`p=0.2500`) | **8W/0L (`p=0.0078`)** | **11W/1L (`p=0.0063`)** |
| `Gemma-4-31B` · Spider Blind-100 (20 DBs) | 95/100 | 96/100 | 95/100 (106) | **96/100** | 1W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) | 1W/0L (`p=1.0000`) |
| `Gemma-4-31B` · Spider Holdout-150 (18 DBs) | 140/150 | 141/150 | 141/150 (152) | **141/150** | 1W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) | 1W/1L (`p=1.0000`) |
| `Gemma-4-31B` · BIRD Mini-Dev 100Q (SP, 10 DBs) | 78/100 | 80/100 | 80/100 (100) | **80/100** | 2W/0L (`p=0.5000`) | 0W/0L (`p=1.0000`) | 0W/0L (`p=1.0000`) |
| `Gemma-4-31B` · BIRD Mini-Dev 100Q (Step-0 E2E) | 78/100 | 79/100 | 77/100 (99) | 74/100 | 6W/10L (`p=0.4545`) | 4W/9L (`p=0.2668`) | 5W/8L (`p=0.5811`) |
| **`Gemma-4-31B` Subtotal (E2E + Spider, 34 DBs)** | 252/290 (86.90%) | 249/290 (85.86%) | 246/290 (84.83%, 297) | **257/290 (88.62%)** | 5W/0L (`p=0.0625`) | **8W/0L (`p=0.0078`)** | **13W/2L (`p=0.0074`)** |
| **`Gemma-4-31B` Full Pool (E2E + Spider + BIRD, 44 DBs)** | 330/390 (84.62%) | 328/390 (84.10%) | 323/390 (82.82%, 396) | **331/390 (84.87%)** | 11W/10L (`p=1.0000`) | 12W/9L (`p=0.6636`) | 18W/10L (`p=0.1849`) |
| **Grand Symmetric Total A (SP + Spider, 34 DBs)** | 399/580 (68.79%) | 459/580 (79.14%) | 450/580 (77.59%, 732) | **468/580 (80.69%)** | **69W/0L (`p=3.39e-21`)** | **11W/2L (`p=0.0225`)** | **21W/3L (`p=0.0003`)** |
| **Grand Symmetric Total B (E2E + Spider, 34 DBs)** | 399/580 (68.79%) | 454/580 (78.28%) | 446/580 (76.90%, 743) | **470/580 (81.03%)** | **73W/2L (`p=1.51e-19`)** | **19W/3L (`p=0.0009`)** | **29W/5L (`p=3.86e-05`)** |
| **Grand Total Full A (SP + Spider + BIRD, 44 DBs)** | 491/780 (62.95%) | 568/780 (72.82%) | 562/780 (72.05%, 1060) | **570/780 (73.08%)** | **83W/4L (`p=3.02e-20`)** | 12W/10L (`p=0.8318`) | 23W/15L (`p=0.2559`) |
| **Grand Total Full B (E2E + Spider + BIRD, 44 DBs)** | 491/780 (62.95%) | 562/780 (72.05%) | 557/780 (71.41%, 1067) | **575/780 (73.72%)** | **101W/17L (`p=1.01e-15`)** | 32W/19L (`p=0.0919`) | **41W/23L (`p=0.0328`)** |

**Stratified Task-Cluster Bootstrap (`N = 390` and `N = 290` unique tasks, retaining both models per task)**:
- **Full 44-DB Step-0 E2E + Spider + BIRD (`N = 390` clusters / `780` evaluations)**:
  - `ECC v2.1 − Native`: **`+10.77 pp`**, 95% task-cluster CI **`[+8.33, +13.33] pp`**.
  - `ECC v2.1 − Execution Guard`: **`+1.67 pp`**, 95% task-cluster CI **`[+0.00, +3.33] pp`**.
  - `ECC v2.1 − Free LLM Verifier`: **`+2.31 pp`**, 95% task-cluster CI **`[+0.38, +4.23] pp`**.
- **34-DB Step-0 E2E + Spider (`N = 290` clusters / `580` evaluations)**:
  - `ECC v2.1 − Native`: **`+12.24 pp`**, 95% task-cluster CI **`[+9.66, +14.83] pp`**.
  - `ECC v2.1 − Execution Guard`: **`+2.76 pp`**, 95% task-cluster CI **`[+1.38, +4.31] pp`**.
  - `ECC v2.1 − Free LLM Verifier`: **`+4.14 pp`**, 95% task-cluster CI **`[+2.24, +6.03] pp`**.

### 4.3 Mechanism Decomposition: Execution Guard vs Epistemic Coverage vs Free LLM Verifier

Comparing static single-database tasks (Spider) against multi-partition migrated tasks (CL-BENCH) cleanly separates where simple execution guards suffice and where epistemic coverage contracts are essential:

1. **On static clean schemas (Spider 250Q), Execution Guard captures most of the Native gap, while ECC adds targeted anti-join & grounding precision without false rejections**:
   - `Qwen3-8B` Native frequently submits before fixing an initial SQL syntax error (`142/250`); `single_query_guard` recovers `200/250`, and `ECC v2.1` reaches `204/250` (`+4` additional rescues via `C4e` universal-exclusion anti-joins and `C1`/`C2` grounding, with `0` losses vs Native across all `250` Spider tasks).
   - `Gemma-4-31B` is near ceiling on Spider (`235/250` Native, `237/250` Guard, `237/250` ECC `v2.1`, **0 regressions**).
2. **On multi-partition & schema-migrated tasks (CL-BENCH 40Q Step-0 E2E), Execution Guard and Free LLM Verifier fail or actively harm strong models, whereas Bidirectional ECC improves both accuracy and token efficiency**:

| Model (`CL-BENCH 40Q Step-0 E2E`) | Arm | Passed | Mean Reward | Env SQL Queries | Pre-Query Interceptions | Verifier LLM Calls | Total Model Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `Qwen/Qwen3-8B` (Thinking) | `native` | 5/40 (12.5%) | 0.0867 | 165 | 0 | 0 | 448,400 |
| `Qwen/Qwen3-8B` (Thinking) | `single_query_guard` | 5/40 (12.5%) | 0.0850 | 218 | 0 | 0 | 718,111 |
| `Qwen/Qwen3-8B` (Thinking) | `free_llm_verifier` | 2/40 (5.0%) | 0.0317 | 228 | 0 | 95 | 1,048,668 |
| `Qwen/Qwen3-8B` (Thinking) | **`ecc_v2_1`** | **9/40 (22.5%)** | **0.1633** | **184** | **56** | **0** | **946,150** |
| `google/gemma-4-31B-it` (Thinking) | `native` | 17/40 (42.5%) | 0.1683 | 435 | 0 | 0 | 1,375,310 |
| `google/gemma-4-31B-it` (Thinking) | `single_query_guard` | 12/40 (30.0%) | 0.1350 | 423 | 0 | 0 | 1,281,465 |
| `google/gemma-4-31B-it` (Thinking) | `free_llm_verifier` | 10/40 (25.0%) | 0.0750 | 498 | 0 | 39 | 1,784,423 |
| `google/gemma-4-31B-it` (Thinking) | `ecc_v2_1_local` (`1,1,0`) | 16/40 (40.0%) | 0.0900 | 483 | 9 | 0 | 1,890,485 |
| `google/gemma-4-31B-it` (Thinking) | `stage_only` (`0,0,1`) | 22/40 (55.0%) | 0.2983 | 287 (`-34.0%`) | 0 | 0 | 747,274 (`-45.7%`) |
| `google/gemma-4-31B-it` (Thinking) | `forward_only_stage` (`1,0,1`) | 20/40 (50.0%) | 0.2933 | 274 (`-37.0%`) | 11 | 0 | 645,367 (`-53.1%`) |
| `google/gemma-4-31B-it` (Thinking) | **`backward_only_stage` (`0,1,1`)** | **25/40 (62.5%)** | **0.3317** | **292 (`-32.9%`)** | **0** | **0** | **708,330 (`-48.5%`)** |
| `google/gemma-4-31B-it` (Thinking) | **`ecc_v2_1` (`1,1,1`)** | **20/40 (50.0%)** | **0.2950** | **257 (`-40.92%`)** | **19** | **0** | **617,430 (`-55.11%`)** |

Why does `ECC v2.1` cut `Gemma-4-31B` tokens by more than half (`1.38M → 0.62M`) while increasing accuracy from `17/40` to `20/40` (and mean budget-efficiency reward from `0.1683` to `0.2950`)?
- Under `native`, `Gemma-4-31B` repeatedly re-queries `sqlite_master` and `PRAGMA` across the 20 questions within each stage (`435` total SQL queries) and occasionally commits cent/dollar (`C3b`), `main_cat` over-filtering (`C5d`), or uncertified partition (`C5c`) errors.
- Under `free_llm_verifier`, `39` ungrounded LLM verifier critiques derail `7` tasks that `native` solved (`10/40` vs `17/40`), inflating total tokens to `1.78M`.
- Under `ecc_v2_1`, stage-carried catalog/schema/partition certificates plus the Forward Pre-Query Gate (`19` zero-cost interceptions returning cached/certified catalog schemas immediately) eliminate redundant schema rediscovery across questions in Stage 1, automatically reset at the Stage 2 `NOTICE:` migration boundary, and trigger `4` precise pre-answer repairs—yielding `20/40` (`8W/0L` vs Guard, `11W/1L` vs Verifier) in `257` SQL queries and `617,430` tokens.

---

## 5. Limitations & Claim Boundaries

1. **Domain Scope (Structured Relational Receipts Only)**: `ECC v2.1` operates over structured SQL queries and tabular SQLite receipts where catalog completeness (`sqlite_master`), table schemas (`PRAGMA table_info`), row counts, `LIMIT` clauses, and aggregate projections are syntactically observable. It does **not** apply to unstructured text environments (such as ScienceWorld or ALFWorld) and does **not** alter this repository's negative confirmatory findings on multi-agent procedural experience or helper collaboration.
2. **Actor Reasoning Requirement**: As shown in Stage 2 (`enable_thinking=False` on `Qwen3-8B`), deterministic contract feedback tells an agent *which epistemic obligation is unmet*, not *how to write arbitrary multi-table SQL*. Actors without sufficient reasoning capacity hit an SQL-synthesis ceiling even when wrong answers are accurately intercepted.
3. **Partition & Unit Lexical Cues**: While `F1`–`F3`, `C1`, `C2`, `C3`, `C4a`–`C4e` are general relational SQL rules (validated zero-shot on `250` Spider tasks across `33` databases), `C5a`/`C5c`/`C5d` and `prc`/`prc_usd` sibling scale checks target partitioned multi-table schemas (`*_g1`, `*_g2`, `*_g3`) and unit-bearing columns (`price`/`cost`/`ts`/`status`). On single-table static schemas without partitions or unit siblings, those clauses remain cleanly inactive (`0` regressions on `Gemma-4-31B` across `250` Spider tasks).
4. **Wide-Table Metadata Pagination & Statistical Unit Accounting**: On BIRD-SQL `card_games` (`q-016`), `cards` has `>50` columns (`uuid` at `cid > 49`), where `Gemma-4-31B-it` paginates via SQLite's table-valued function `SELECT name FROM pragma_table_info('cards') WHERE cid > 49;`, treated by frozen `F2b` (`sqlite_master`/`sqlite_schema` only) as an unknown user table (`74/100` E2E vs `78/100` Native, `p = 0.4545`, non-significant; while `Qwen3-8B` BIRD E2E improves from `22/100` SP to `31/100`, `p = 0.0015`, `-23.3%` SQL vs Guard). All `N = 780` (`N = 580`) totals represent `2 × 390` (`2 × 290`) paired model-question evaluations across `Qwen/Qwen3-8B` and `google/gemma-4-31B-it` rather than independent tasks; inference relies on both exact paired McNemar tests and task-cluster bootstrap intervals resampling the `390` (`290`) unique tasks.

---

## 6. Offline Reproduction

Every table, win/loss count, exact McNemar $p$-value, and 20,000-draw stratified task-cluster bootstrap interval in this paper can be recomputed offline in ~5 seconds using only the Python standard library:

```bash
python paper/analysis/epistemic_coverage_contract.py --check
```

To run the production zero-LLM-call runtime walkthrough:

```bash
egab coverage-contract demo
```
