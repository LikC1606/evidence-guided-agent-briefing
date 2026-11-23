# Bidirectional Epistemic Coverage Contracts for Relational Tool-Using Agents

**Status**: Working draft updated 2026-11-18 with evaluations of identifier changes, semantic migrations, and targeted feedback versus generic retry.
- **Production module & CLI**: [`scripts/epistemic_coverage_contract.py`](../scripts/epistemic_coverage_contract.py), exposed via `egab coverage-contract` and `from egab import EpistemicCoverageContract` (see [SDK/CLI guide](../docs/epistemic-coverage-contracts.md)).
- **Offline reproducible ledger**: [`paper/results/epistemic-coverage-contract-20261113.md`](results/epistemic-coverage-contract-20261113.md), [`paper/results/epistemic-coverage-contract-20261113.json`](results/epistemic-coverage-contract-20261113.json), [`paper/results/epistemic-coverage-contract-20261113-inputs.json`](results/epistemic-coverage-contract-20261113-inputs.json), verified via `python paper/analysis/epistemic_coverage_contract.py --check` (`0` model calls, Python stdlib only).
- **Identifier changes**: [Frozen protocol](ecc-matched-stage-protocol.md) and [results](results/ecc-matched-stage-20261118.md).
- **Semantic migrations**: [Frozen protocol](ecc-semantic-migration-protocol.md) and [results](results/ecc-semantic-migration-20261118.md) for adding ECC to the same execution guard.
- **Retry control**: [Frozen protocol](ecc-retry-control-protocol.md) and [results](results/ecc-retry-control-20261118.md) for targeted and generic feedback under the same trigger.
- **Scope separation**: All earlier confirmatory and replication findings in ScienceWorld (`not_supported`, `p = 0.125`; 13-target `p = 0.461`), ALFWorld collaboration (`front − absent` `p = 1`; revision 6 `0/30`), and multi-agent LLM helper variants in [manuscript.md](manuscript.md) and [experiments/README.md](../experiments/README.md) remain unchanged and unpooled in their respective scopes.

---

## Abstract

SQL can execute successfully after a database migration and still return a value in the wrong unit or under a stale filter. We study **Bidirectional Epistemic Coverage Contracts (ECC v2.1)**, a deterministic wrapper that retains SQLite receipts within a schema stage, checks queries before execution, and checks the evidence for proposed answers. ECC uses no verifier model calls; a rejection can still cost the actor extra queries and tokens.

Across 390 tasks with Qwen3-8B and Gemma-4-31B-it, ECC answered 575/780 model-question pairs correctly versus 491/780 for the unmodified agent, 557/780 for an LLM verifier, and 562/780 for a simple execution guard (`p = 0.0919` against the guard). In a separate Spider test that only changed identifiers, replacing the guard with ECC under a common cache gave 190/222 versus 195/222 (`p = 0.125`, database-level exact test).

With the execution guard fixed, adding ECC increased correct answers from 29/60 to 41/60 on previously evaluated BIRD migrations (six databases, exact `p = 0.0625`). On a controlled dollars-to-cents change in ten additional databases, the guard, generic retry, and targeted ECC answered 13/80, 38/80, and 59/80 correctly. The two review policies shared the trigger and budget limits (targeted versus generic: +26.25 percentage points, database-level exact `p = 0.015625`); Qwen3-8B accounted for 19 of 21 gains. With unchanged units, all three scored 80/80 and both review policies used more queries and actor tokens than the guard.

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

### 3.1 Initial Evaluation (390 Unique Tasks, 44 Databases)

To test dynamic schema-migration traps, clean cross-domain generalization, and dirty enterprise schemas without rule overfitting, we froze `ECC v2.1` (`SHA256: f1163747bba0a170b3551423b05e839817490254519355872bbcd7b130b3e7c0`) and evaluated across four benchmark suites totaling **390 unique SQLite tasks across 44 distinct databases**:
1. **CL-BENCH 40Q (`1` DB, 2-Stage Schema Migration)**: `40` multi-step e-commerce analytics tasks (`q00`–`q19` in Stage 1; `q20`–`q39` in Stage 2 after an announced schema migration altering partition assignments, column scales `prc`/`prc_usd`, verification flags `vrf`/`verified_status`, and legacy attribute feeds), max `15` environment SQL queries per question, evaluated under Shared-Prefix (SP), Step-0 End-to-End (E2E), and an eight-arm E2E comparison on `Gemma-4-31B-it`.
2. **Spider Blind-Transfer 100Q (`20` DBs)**: `100` cross-domain relational SQLite tasks across `20` distinct public Spider databases (`5` tasks per database, max `10` SQL queries).
3. **Spider Disjoint Holdout 150Q (`18` DBs)**: `150` additional cross-domain Spider tasks (`0` overlapping `db_id||question` pairs with Blind-100; `33` distinct Spider databases across the `250` Spider tasks).
4. **BIRD-SQL Mini-Dev 100Q (`10` Dirty Enterprise DBs)**: `100` deterministic scalar `WHERE`/`JOIN`/`HAVING` tasks across `10` official BIRD Mini-Dev SQLite databases (`california_schools`, `card_games`, `codebase_community`, `european_football_2`, `financial`, `formula_1`, `student_club`, `superhero`, `thrombosis_prediction`, `toxicology`; `81` challenging, `14` moderate, `5` simple; max `12` SQL queries), evaluated under both SP and Step-0 E2E (`1 + 33 + 10 = 44` distinct SQLite databases, zero database or question overlap across benchmarks).

**Models & Paired Statistical Protocol**: Every suite and arm was evaluated symmetrically on two open-weight reasoning model families:
- **`Qwen/Qwen3-8B`** (`enable_thinking=True`, temperature `0.0`)
- **`google/gemma-4-31B-it`** (thinking enabled, temperature `0.0`, **zero tuning or rule edits** after freezing `ECC v2.1`)

The 390-task aggregate combines step-0 CL-BENCH and BIRD episodes with shared-prefix Spider continuations. We report exact two-sided McNemar tests and **20,000-draw stratified task-cluster bootstrap 95% confidence intervals** for the two-family totals. The bootstrap keeps both models' outcomes for a question together; the 780 model-question pairs contain 390 distinct questions (580 pairs contain 290 questions in the CL-BENCH + Spider subset).

### 3.2 Control Baselines

The initial evaluation uses four primary arms. Within each suite the arms start with the same actor prompt, temperature (`0.0`), and SQL budget. ECC can carry stage certificates between episodes.
1. **`native`**: Unmodified actor loop (`QUERY` / `ANSWER`).
2. **`single_query_guard` (Execution Guard)**: Deterministic simple control that blocks `ANSWER` only if zero non-error `SELECT` queries have succeeded or the latest SQL returned an execution error / empty error state (`0` verifier LLM calls).
3. **`free_llm_verifier` (Free-Form LLM Verifier)**: Invokes the same backbone LLM as an independent natural-language verifier on `(question, SQL_receipt_trace, candidate_answer)` before accepting `ANSWER` (`1+` extra LLM calls per submission attempt).
4. **`ecc_v2_1` (Frozen Bidirectional Epistemic Coverage Contract)**: Enforces `F1`–`F3` pre-query and `C1`–`C5`, `C3b`, `C4e`, `C5d` pre-answer with stage-scoped certificates (`0` verifier LLM calls).

### 3.3 Identifier Changes with the Same Stage Evidence

The [frozen follow-up protocol](ecc-matched-stage-protocol.md) selected 111 scalar questions from 20 Spider development databases outside the earlier EGAB pools. The builder renamed tables and selected columns and verified that every reference answer stayed the same. Both Qwen3-8B and Gemma-4-31B-it started each arm from step 0 on the post-migration database, with the same rendered schema, cached metadata, 12-query budget, and 20-call budget. Both could reuse exact SQL queries. We replaced the simple execution guard with the frozen ECC policy, which also consumed the shared receipts to initialize its checks. Each task got the same starting evidence regardless of what the actor did in prior tasks.

The unit of inference for this comparison is the database cluster. We use 20,000 database bootstrap draws and a two-sided exact sign-flip test on the database-level accuracy differences. The protocol requires a positive accuracy interval and `p <= 0.05` for superiority. To claim efficiency, it requires the lower accuracy bound to exceed `-3` percentage points, at least 10% observed SQL savings, and a confidence interval with positive lower bound for those savings.

### 3.4 Adding ECC under Semantic Migration

The [semantic migration protocol](ecc-semantic-migration-protocol.md) keeps the same cache, execution guard, and budgets in both arms. It samples each actor action once while the policies agree. Both branches receive the same action at the first policy difference and only then continue independently. Both agents see the historical schema and the same change notice, and can query the same live database and metadata cache. Only current metadata seeds the checks.

We replay all 30 post-migration questions from the previously evaluated BIRD-Migration suite across six databases, including currency, timestamp, and status changes. In a separate pilot, we write 12 new questions using natural currency column names on two Spider databases absent from prior EGAB evaluations. Both pilot conditions have the same schema and answers; in one, a formerly dollar-valued column now stores cents. We verify before rollout that the original SQL returns a wrong scalar on each scaled task and that both an explicit conversion and the new dollar column reproduce the gold. We report paired differences by condition and compute exact tests by database, keeping both models together within each cluster.

### 3.5 Matching the Retry Trigger

The [frozen retry protocol](ecc-retry-control-protocol.md) extends the controlled currency change to 40 newly written scalar questions on ten [Spider](https://aclanthology.org/D18-1425/) training databases absent from the recorded EGAB evaluation pools. Each question runs with and without scaling the original column to cents. The two versions have identical schema, prompts, metadata, and gold. In the scaled version the original SQL still executes and gives the wrong answer. Either the added dollar column or explicit scaling restores the original value.

Each model runs three policies with the same cache, execution guard, and SQL, call, and rejection limits. We disable forward ECC in all three arms because all gains in the previous comparison started at a backward rejection. When the frozen backward check flags a guard-acceptable answer, the guard-only arm submits it, the generic arm asks for a recheck without identifying a gap, and the targeted arm reports the specific gap. Neither review sees the gold. The three arms share model actions and tool observations through the first such answer. The two reviews then continue on their own histories, with the same trigger applied to each history. The primary comparison is targeted versus generic feedback after scaling, using a two-sided exact sign-flip test over ten database clusters. Actual SQL and token use can differ under the equal caps.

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

### 4.3 Results by Suite and the Eight-Arm CL-BENCH Comparison

On the 250 shared-prefix Spider questions, the execution guard captured most of the improvement over Native. Qwen went from `142/250` with Native to `200/250` with the guard and `204/250` with ECC. Gemma scored `235/250` with Native and `237/250` with either policy.

On CL-BENCH, the eight Gemma arms compare variants with and without stage evidence, the execution guard, and the LLM verifier. They do not cover all combinations of forward checks, backward checks, and stage evidence.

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

Stage evidence alone scored `22/40`, compared with Native's `17/40`, while using 34.0% fewer SQL queries and 45.7% fewer tokens. The variant with backward checks and stage evidence had the highest score (`25/40`). Full ECC used the fewest queries and tokens (40.92% and 55.11% below Native) and scored `20/40`. Comparisons with Native therefore combine changes to evidence reuse and checking; they do not establish the checks' contribution beyond a cache with an execution guard.

### 4.4 Results after Identifier Changes

All 444 episodes completed without infrastructure errors. ECC won 0 model-question pairs, lost 5, and tied 217. Across the two models, the accuracy difference was **-2.25 percentage points** (95% database-cluster bootstrap interval **[-4.50, -0.45]**; two-sided exact database sign-flip **`p = 0.125`**).

| Outcome | Cache + execution guard | Cache + ECC v2.1 |
| --- | ---: | ---: |
| Qwen3-8B Thinking, correct | 99/111 | 97/111 |
| Gemma-4-31B-it Thinking, correct | 96/111 | 93/111 |
| All pairs, correct | 195/222 (87.84%) | 190/222 (85.59%) |
| Scored environment SQL queries | 321 | 354 |
| Actor tokens | 570,832 | 733,695 |
| Answer rejections | 10 | 48 |

ECC used 10.28% more SQL and 28.53% more actor tokens. The SQL counts exclude 200 shared metadata reads that built the snapshot of 100 catalog and column receipts. Both arms used zero verifier calls. Neither pre-specified success criterion was met. See the [result ledger](results/ecc-matched-stage-20261118.md) for the cost and inference details.

### 4.5 Results under Semantic Migration

All 108 model-condition pairs completed without infrastructure errors. The table reports each policy's online costs, including its share of the common trajectory.

| Condition | Correct: guard / +ECC | Wins / losses | Exact database-level p | SQL: guard / +ECC | Actor tokens: guard / +ECC |
| --- | ---: | ---: | ---: | ---: | ---: |
| BIRD post-migration (6 databases) | 29/60 / 41/60 | 12 / 0 | 0.0625 | 125 / 187 | 562,411 / 856,651 |
| Currency changed to cents (2 databases) | 9/24 / 24/24 | 15 / 0 | 0.5 | 42 / 71 | 96,620 / 220,337 |
| Currency unchanged (same 2 databases) | 24/24 / 24/24 | 0 / 0 | 1.0 | 32 / 62 | 85,979 / 179,534 |

The BIRD gain was 20.0 percentage points; seven of the 12 wins came from `student_club`. The currency gain was 62.5 points with the scale change and zero without it. On scaled questions Qwen improved from 0/12 to 12/12 and Gemma from 9/12 to 12/12. All 27 wins started with a backward answer rejection. On `wine_1`, the guard accepted a value of 8,500 cents as dollars; ECC asked the actor to inspect both price columns, and it revised the answer to 85 dollars. In the unchanged condition, ECC withheld a gold-matching answer in 21 of 24 episodes; all eventually answered correctly. The [result ledger](results/ecc-semantic-migration-20261118.md) reports per-model results, the shared cost, and intervention examples.

### 4.6 Targeted Feedback versus Generic Retry

All 160 three-arm comparisons completed with no infrastructure errors. The table reports each arm's full online cost, including its share of the common trajectory.

| Condition | Correct: guard / generic / targeted | Executed SQL | Actor tokens |
| --- | ---: | ---: | ---: |
| Dollars to cents, ten databases | 13/80 / 38/80 / 59/80 | 100 / 157 / 193 | 249,568 / 523,798 / 515,300 |
| Dollars retained, same ten databases | 80/80 / 80/80 / 80/80 | 81 / 195 / 147 | 231,382 / 641,410 / 416,652 |

Targeted feedback gained 26.25 points over generic feedback after scaling, with 21 wins and no losses (exact database-level `p = 0.015625`; seven databases improved and three tied). Qwen3-8B moved from 8/40 to 27/40; Gemma-4-31B-it moved from 30/40 to 32/40. Targeted feedback used 22.9% more SQL and 1.6% fewer tokens than generic feedback after scaling. In the unchanged condition the two policies initially withheld 56 correct answers each. All subsequently submitted a correct answer. See the [retry control ledger](results/ecc-retry-control-20261118.md) for costs by arm and a trajectory example.

---

## 5. Discussion and Limitations

The initial comparison shows that simple execution checking accounts for most of the accuracy gap on shared-prefix Spider. The CL-BENCH results show that carrying stage evidence can improve the accuracy-cost tradeoff relative to the unmodified actor. The identifier test did not establish a benefit from replacing the execution guard with ECC. The additive study shows when checking can help: on the same currency questions, accuracy rose after a change of units and stayed unchanged when the original units were retained. Actor tokens rose in both conditions.

A [retrospective trajectory audit](results/ecc-matched-stage-20261118.md#what-changed-in-the-trajectories) found that parsed actions matched through submission in 148 of 222 pairs. In 62 pairs, including four of the five losses, parsed actions first differed before any difference in policy feedback. In the other 12 pairs, the policies returned different feedback first. In the one loss in that group, Gemma's `spider-dev-0218`, ECC rejected the reference answer `0` and the actor found three records by trimming a padded airport code. Gemma's `spider-dev-0220` also ended with `3`, consistent with normalizing spaces in city names and airport codes. The frozen Spider SQL uses literal comparisons, so both are scored as losses. The reference score alone cannot tell whether the policy made a mistake about the question's meaning. The database bootstrap interval favors the control in this sample, but the pre-specified exact test did not reject at 0.05.

The additive study measures the full intervention, including the opportunity to retry. In the ten-database study, generic rechecks recovered 25 scaled answers over the guard, and targeted feedback recovered another 21 over generic rechecks. The latter gain was concentrated in Qwen3-8B. This design tests which message helps once the same check triggers; it does not compare retry triggers or hold realized SQL cost fixed. Of the 21 residual errors under targeted feedback, 18 were on trajectories that never triggered a review. The BIRD questions were previously evaluated, and partition changes and live migration detection remain untested by these controls.

1. **Domain Scope (Structured Relational Receipts Only)**: `ECC v2.1` operates over structured SQL queries and tabular SQLite receipts where catalog completeness (`sqlite_master`), table schemas (`PRAGMA table_info`), row counts, `LIMIT` clauses, and aggregate projections are syntactically observable. It does **not** apply to unstructured text environments (such as ScienceWorld or ALFWorld) and does **not** alter this repository's negative confirmatory findings on multi-agent procedural experience or helper collaboration.
2. **Actor Reasoning Requirement**: As shown in Stage 2 (`enable_thinking=False` on `Qwen3-8B`), deterministic contract feedback tells an agent *which epistemic obligation is unmet*, not *how to write arbitrary multi-table SQL*. Actors without sufficient reasoning capacity hit an SQL-synthesis ceiling even when wrong answers are accurately intercepted.
3. **Lexical rules and evaluation scope**: Some checks depend on column and table names, including the partition and unit rules. The controlled currency studies retain the source column names and add an equivalent dollar column. The ten-database questions use four templates and a consistent suffix for the added column. The Spider databases are public and may have appeared in model pretraining. We score scalar answers rather than official Spider Text-to-SQL accuracy.
4. **Wide-Table Metadata Pagination & Statistical Unit Accounting**: On BIRD-SQL `card_games` (`q-016`), `cards` has `>50` columns (`uuid` at `cid > 49`), where `Gemma-4-31B-it` paginates via SQLite's table-valued function `SELECT name FROM pragma_table_info('cards') WHERE cid > 49;`, treated by frozen `F2b` (`sqlite_master`/`sqlite_schema` only) as an unknown user table (`74/100` E2E vs `78/100` Native, `p = 0.4545`, non-significant; while `Qwen3-8B` BIRD E2E improves from `22/100` SP to `31/100`, `p = 0.0015`, `-23.3%` SQL vs Guard). All `N = 780` (`N = 580`) totals represent `2 × 390` (`2 × 290`) paired model-question evaluations across `Qwen/Qwen3-8B` and `google/gemma-4-31B-it` rather than independent tasks; inference relies on both exact paired McNemar tests and task-cluster bootstrap intervals resampling the `390` (`290`) unique tasks.

---

## 6. Offline Reproduction

The initial per-question accuracy ledger, McNemar tests, and stratified task bootstrap can be recomputed offline with Python's standard library:

```bash
python paper/analysis/epistemic_coverage_contract.py --check
```

The follow-up comparisons can be recomputed from the repository's per-task metrics:

```bash
python -B paper/analysis/ecc_matched_stage_results.py \
  --inputs paper/results/ecc-matched-stage-20261118-inputs.json \
  --check paper/results/ecc-matched-stage-20261118.json
python -B paper/analysis/ecc_semantic_migration_results.py \
  --inputs paper/results/ecc-semantic-migration-20261118-inputs.json \
  --check paper/results/ecc-semantic-migration-20261118.json
python -B paper/analysis/ecc_retry_control_results.py \
  --inputs paper/results/ecc-retry-control-20261118-inputs.json \
  --check paper/results/ecc-retry-control-20261118.json
```

To run the production zero-LLM-call runtime walkthrough:

```bash
egab coverage-contract demo
```
