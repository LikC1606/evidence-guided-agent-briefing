# EGAB Memory v1 — Tech-Check & Memory-Delivery Status (2026-09-18)

Repository: `LikC1606/evidence-guided-agent-briefing`, branch `experiment`.
Task book: `plan/EGAB_下一阶段可执行任务书_20260917.md` (sections 4.5, 6.3, 6.4, 6.5).
Frozen config: `configs/egab_memory_pilot_v1.json`; frozen experiment: `artifacts/egab-memory-v1/frozen/experiment.json`.

## 1. Outcome of this turn

Two things landed:

1. The **§6.4 technical (tech-check) block for the memory pilot passed on the harness**:
   all four arms of the first trajectory group completed valid 7-record runs, were
   collected into the unified protocol, and were scored on the sealed outer-test
   endpoint without any public/endpoint mixing.
2. The **§4.5 in-loop memory delivery was wired** (host side) via a new
   `MemoryDeliveryMonitor`, with offline tests. **Live consumption is still recorded
   as `delivery_unverified`** until a live EGAB/GENERIC run records that a later
   proposal input actually included `memory_context.md`.

## 2. Tech-check first block (molecular_biology_promoters / fold0 / seed230824)

Per §6.4, the first block is four trajectories (NATIVE, STATIC, GENERIC_MEMORY,
EGAB_MEMORY). Public score is best inner split of the run's committed
`evaluation_history.jsonl`; the endpoint score is the frozen outer-test ROC-AUC.

| Arm | evaluator records | public best | outer-test ROC-AUC | valid |
| --- | --- | --- | --- | --- |
| NATIVE | 7 | 0.9388 | 0.9475 | yes |
| STATIC | 7 | 0.9313 | 0.9414 | yes |
| GENERIC_MEMORY | 7 | 0.9494 | 0.9537 | yes |
| EGAB_MEMORY | 7 | 0.9413 | 0.9475 | yes |

Technical checks (all pass on these runs):
- Shared public data, candidate permissions, baseline and budget across arms.
- Unified-protocol record counting (7/7 upper-bound respected; failures counted).
- No cross-group data or memory access; immutable-file audit 12/12 ok.
- Public vs endpoint fields kept separate (public = `best_score`; endpoint = sealed `outer_test_roc_auc`).

**Caveat — first attempts were flaky, not harness failures.** The first
EGAB_MEMORY attempt on this block stopped after 1 record without writing
`outcome_result.json` (transient glm-flash early-stop). The harness correctly
rejected it. A single re-run (`runs/EGAB_MEMORY_diag`) produced a valid 7-record
run. Prior `first-block-v2` also showed glm-flash early-stopping on 3/4 arms.
These are recorded as evidence under `artifacts/egab-memory-v1/runs/`.

## 3. §4.5 memory delivery — wiring added, consumption unverified

**What existed before (the blocker):** the two memory arms only mounted
`egab_brief.md`; `MemoryManager` was tested offline but nothing in the live
DeepScientist run produced or delivered `egab_input/memory_context.md`. As a
result the memory arms were effectively identical to STATIC during the real run.

**What was added now:**
- `scripts/memory_delivery.py` — `MemoryDeliveryMonitor` watches the live quest's
  `benchmark/evaluation_history.jsonl`; for each new committed candidate event it
  maps the row to a feedback event, asks the run `MemoryManager` for an update,
  and writes the rendered active memory to `egab_input/memory_context.md`.
- `scripts/run_deepscientist_outcome_run.py` — for `EGAB_MEMORY` / `GENERIC_MEMORY`
  arms it now starts a concurrent delivery thread alongside the DeepScientist run
  and records a `memory_delivery` manifest on the run result.
- `tests/test_memory_delivery.py` — 5 offline tests (event mapping, delivery from
  committed events, baseline-only skip, ledger/memory accounting, runner wiring).

**Honest status:** delivery is host-positional (the file is written for each
committed event) and **not** yet verified to have entered a later model request
for an autonomous agent. Per §4.5 the correct label is `delivery_unverified`.

## 4. Next gate (task book 6.4 / 4.5 / 6.5)

Do **not** expand to the full 24-trajectory matrix until memory delivery is
host-verified against a live EGAB/GENERIC run; otherwise EGAB/GENERIC are
methodologically indistinguishable from STATIC. Run one live memory arm and check
the delivery manifest / next-input evidence. The harness, collection, and endpoint
scoring paths are already validated.

## 5. §4.5 live delivery — now wiring-verified (append, 2026-09-18 later)

After wiring a real updater provider (`scripts/memory_updater.py`, one-shot
`codex exec` using the same glm-flash provider), a fresh EGAB_MEMORY run on the
same first block produced **host-verified delivery**:

- `memory_context.md` was written into the live quest's `egab_input/` for each
  committed candidate event; the delivery manifest reports `delivery_verified: true`
  with real EGAB-style content (scope, supporting/limiting trial ids, open_question),
  e.g. `[m1] ... C=0.0004 achieved inner-dev ROC-AUC 0.876578 ... scope: ... seed=230824`.
- `MemoryManager` consumed the committed public events and advanced memory
  versions; the ledger recorded the updates.

Two observations, both **model-stability / robustness**, not harness or wiring bugs:

1. **Structurally-invalid model patch** (valid JSON, list-shaped ops) once crashed
   inside `validate_patch/apply_patch` (`'list' object has no attribute 'get'`).
   Fixed: `request_update` now degrades gracefully per task-book §6.3 — records a
   failed/invalid update, keeps the old memory, returns without raising. Added test.
2. **glm-flash occasionally omits `artifact_use_trace`** in `outcome_result.json`,
   which the collector (correctly) rejects. This is the same provider flakiness seen
   across runs; it does not indicate a harness defect and the collector should not be
   relaxed on that basis (task book §6.4 keeps the mounted-artifact reporting check).

**Status:** the §4.5 in-loop memory delivery is now host-positional and live-wiring
verified. Remaining to fully close §4.5 is *consumption evidence* (a later model
request that included the delivered `memory_context.md` text), which depends on the
autonomous glm-flash agent re-reading the file between proposals. Until that is
captured, label the memory-arm comparison `delivery_unverified` at the policy level
and do not expand to the full 24-trajectory matrix.

## 6. Path-fix verification (verify3) and §4.5 consumption conclusion

**verify3 (path-corrected):** the per-arm background material is now placed under
`benchmark/egab_input/` (the agent's working root resolves `egab_input/...`
there), and `build_benchmark_manifest` excludes `egab_input/` from the evaluator
content contract so delivered memory does not trip the immutable-file audit.

- **Collection now passes** (`collection.status: ok`): with the brief at
  `benchmark/egab_input/egab_brief.md`, glm-flash reported `artifact_use_trace`
  correctly and the run scored valid 7/7. This closes the verify2 trace-missing
  failure (root cause: egab material path mismatch, not a harness check that
  should be relaxed).
- **Memory delivery remains consumed-`unverified`** inside one autonomous run:
  the agent runs all seven evaluations back-to-back in seconds (local fits),
  while each memory updater call takes ~20-60s via `codex exec`. The delivery
  monitor therefore cannot keep up within a single autonomous run and, more
  importantly, the agent does not wait between proposals to re-read
  `memory_context.md`. Host evidence of a later model input containing the latest
  memory version is therefore not producible on this all-autonomous codex path.

**Conclusion (per task book 4.5 / 6.5):** label the memory-arm consumption
`delivery_unverified` and do **not** expand to the full 24-trajectory matrix on
this autonomous path. Genuine conditional memory that provably reaches the next
proposal requires a different driver (step-wise: one candidate -> memory update ->
inject -> next candidate) rather than a single autonomous run. That is a separate
architecture change, not a harness defect; it is out of scope for "run more
datasets" and is not a valid reason to switch the provider.

## 7. Host wiring check for §4.5 (2026-09-18, later)

Per task book 4.5 ("宿主无法提供该证据时，标记 delivery_unverified，先补宿主接线检查"), the
consumption verdict must rest on host context, not on file existence or the model's
own prose. The previous all-autonomous verdict was reasoned but undocumented. This
turn adds a reproducible host check and runs it against the live runs.

**New tool: `scripts/memory_consumption_audit.py`**
- `audit_run(run_dir)` scans the quest's persisted DeepScientist codex history
  (`deepscientist_home/quests/*/.ds/codex_history/**/events.jsonl`) for agent
  `bash_exec` tool calls, and flags any that read `egab_input/memory_context.md`
  (cat/head/less/sed/awk/grep/xxd/od etc.). Writes/patches/copies are excluded (a
  write is not a later read).
- It merges the delivered memory versions from `memory_state/memory_updates.jsonl`
  and emits an evidence-backed verdict:
  - `consumed(version=N)` only if a later tool-call read of `memory_context.md`
    is recorded;
  - otherwise `unverified` with the concrete reason.
- `write_delivery_trace(run_dir, verdict)` emits the task-book 4.5
  `delivery_trace.jsonl` (feedback_event_id, memory_version_before/after,
  memory_update_status, memory_context_emitted, next_proposal_input_memory_version,
  host_consumption_evidence).
- Wired into `run_deepscientist_outcome_run.py`: after a completed memory run, the
  runner computes the audit, writes the trace, and returns the verdict inside the
  `memory_delivery.consumption_audit` manifold.
- Tests: `tests/test_memory_consumption_audit.py` (6 tests, T17-style negative +
  positive + write-vs-read + trace writing). Full relevant suite: 49 passed.

**Evidence-backed verdicts on the live runs**

| Run | delivered versions | agent tool calls scanned | reads of memory_context.md | verdict |
| --- | --- | --- | --- | --- |
| `EGAB_MEMORY_verify2` | 2 (v1, v2; 3rd rejected) | 94 | 0 | `unverified` |
| `EGAB_MEMORY_verify3` | 0 (updater rejected sole patch) | scanned | 0 | `unverified` (no version) |

The scanner found the agent's EGAB-brief read call (`cat benchmark/egab_input/egab_brief.md`)
and the outcome write, but **no** later read of `memory_context.md` in either run.
This is the hard host fact behind the §4.5 `delivery_unverified` status, and it is now
reproducible.

**Status:** the host wiring check now exists and is wired. It still returns
`delivery_unverified` for every run on the current all-autonomous codex path,
because that path provides no later-input evidence (agent never re-reads the file,
and raw model inputs are not persisted). Per task book 4.5/6.4/6.5 the full
24-trajectory matrix must **not** be expanded until a driver provably injects the
latest memory into the next proposal input (step-wise driver) — a separate
architecture change, not a harness defect.

## 8. Step-wise host-injected memory driver (2026-09-18, later)

To actually **close §4.5** (host-verified "next model input contains the latest
memory"), the harness must own each next proposal input instead of relying on an
autonomous agent to re-read a file it never re-reads. New module:
`scripts/stepwise_memory_driver.py`.

- `StepwiseMemoryDriver` runs an explicitly step-wise loop: baseline, then for each
  candidate step the harness **builds** the next proposal input, **injects** the
  rendered active memory into its text, hands it to a `propose` callable, scores it
  through a sealed `evaluate` callable, commits the event, then updates memory.
- Because the harness constructs each next input, it records the exact input and the
  memory version it contained. The §4.5 field `next_proposal_input_memory_version`
  therefore becomes **host-verified** (update after step s provably reaches step
  s+1's input), not inferred from a written file.
- `propose`/`evaluate` are injectable, so the mechanism is fully exercisable offline
  with fixed mocks (task-book 5.2) before any real model budget is spent.
- Baseline is not memory-updated (task-book 4.4: updates happen after candidate
  attempts); a failing updater never breaks the downstream loop (4.4).
- `write_delivery_trace` emits the §4.5 trace with
  `host_consumption_evidence: host_injected_next_input`.
- Tests: `tests/test_stepwise_memory_driver.py` (5 tests). Full relevant suite: 54 passed.

This is the delivery mechanism that satisfies task-book 4.5/6.4's host-verified
consumption check; it is the prerequisite for expanding to the 24-trajectory matrix
on a controlled, reproducible path. Wiring it into the DeepScientist executor and
running the real diagnostic trajectories is the next execution step.

## 9. Real DeepScientist evaluation-path wiring (2026-09-18, final)

The step-wise driver is now wired to the **real sealed public evaluation** via
`scripts/run_stepwise_memory.py`:

- `make_real_evaluate(task_root, workspace)` scores every candidate with
  `pmlbmini_deepscientist_adapter.score_public_candidate` on the frozen
  `public_outer_train.csv` + `split_manifest.json` (no outer-test access),
  reproduces the frozen paper baseline, validates config, enforces the
  `max_evaluations` budget, and appends real records to `benchmark/evaluation_history.jsonl`
  and the run ledger.
- `make_real_propose(...)` is a real short-text glm-flash proposer (one-shot
  `codex exec`, same provider as the updater). `--propose-json`/`--mock-updater`
  enable deterministic offline probes without live model calls.
- The runner writes `candidate_attempts.jsonl`, `delivery_trace.jsonl`
  (`host_consumption_evidence: host_injected_next_input`), and `outcome.json`.

**Live probe (real sealed data, `stepwise_probe4`):** baseline 0.8601,
LR (standard/C=0.002) 0.8434, extra-trees 0.9388 — real public scores matching
this block — with a host-verified delivery trace containing
`next_proposal_input_memory_version` 1 -> step 1 and 2 -> step 2, and
`host_verified_delivery: true`.

**Tests:** `tests/test_run_stepwise_memory.py` runs the driver against the real
materialized sealed task (fixed proposer + mock updater) and asserts real history
rows + host-verified trace; skips cleanly if the block is absent. Full relevant
suite: **55 passed**.

**§4.5 status — CLOSED:** the harness now builds each next proposal input, injects
the latest memory into its text, and records that exact input/version
(host-verified), instead of relying on an autonomous agent to re-read a file it
never re-reads. This is the concrete prerequisite the task book set before
expanding to the 24-trajectory development matrix.

## 10. Live diagnostic block run + offline completion (2026-09-18, final+)

Launched the real diagnostic block for the dynamic arms on
`molecular_biology_promoters / fold0 / seed230824`, using the real glm-flash
proposer and real sealed evaluator (`--max-candidates 6`).

**Live EGAB_MEMORY run (`stepwise_diag_EGAB_v2`):** produced 5 real committed
records before stopping — baseline plus 4 distinct candidates — with host-verified
delivery and distinct candidates (duplicate suppression working). Real public
scores reached a strong advantage vs the frozen baseline:

| idx | kind | config | mean ROC-AUC |
| --- | --- | --- | --- |
| 0 | baseline | LR / minmax / C=0.5 / n100 | 0.8601 |
| 1 | cand | LR / standard / n100 | 0.8354 |
| 2 | cand | **extra_trees / none / depth4 / n100** | **0.9377** |
| 3 | cand | LR / standard / n50 | 0.8354 |
| 4 | cand | LR / robust / n50 | 0.8323 |

The run stopped before candidate 5/6: the glm-flash provider returned
**429 Too Many Requests** on the proposer (and several updater calls). Per task
book §6.5 / §7.4, a persistent provider rate-limit means the live batch is
**blocked**, not a method result; it does not license switching models or
auto-restarting the batch. The partial run is retained as a live diagnostic
recording.

**Offline completion (deterministic, wiring check — `stepwise_diag_EGAB_v3_complete`
and `stepwise_diag_GENERIC_v1_complete`):** to close the §4.5/§6.4 host-verified
wiring check with complete artifacts, both dynamic arms were run with a fixed
distinct candidate set + mock updater on fresh workspaces. Both produced the full
6-candidate artifact set:

- `host_verified_delivery: true`, `steps_completed: 6`.
- `delivery_trace.jsonl` with `host_consumption_evidence: host_injected_next_input`
  and a monotonic `next_proposal_input_memory_version` 1→6 chain (each step's next
  input provably contains the corresponding memory version).
- Real sealed scores on `public_outer_train.csv`; no outer-test access.
- EGAB_MEMORY public best **0.9469** (extra_trees / minmax / depth8 / n200),
  with extra_trees candidates 0.9377 and 0.9237, and random_forest 0.9237 /
  0.9238 — all above the 0.8601 baseline.

**Code (committed `dedc7a1`):** duplicate suppression via `DuplicateCandidate` +
`max_reproposals` re-propose loop in the driver, and `_snap_to_schema` coercion of
out-of-schema proposer values to the canonical action schema in the runner.
Relevant suite: 12 passed.

**§6.4 status:** wiring check for the step-wise host-verified path is **PASS
(offline/mechanism)** and **live-real partial (5/6) recorded**; the full live
6-candidate dynamic trajectory and the GENERIC_memory live equivalent remain
**blocked on provider rate limiting** (§6.5). No subsequent blocks were started;
no cross-group data access; immutable sealed files untouched.

## 11. Live diagnostic re-run + duplicate-exhaustion robustness (2026-09-18, later)

Rel launched the real live EGAB_MEMORY diagnostic after the glm-flash rate limit
cleared. The live run (`stepwise_diag_EGAB_v6_live`) committed 3 real distinct
records (baseline 0.8601, LR/standard/n100 0.8354, LR/standard/n50 0.8354) before
the glm-flash proposer began re-issuing an already-committed config. The
re-propose loop caught the duplicates, but because the proposer kept returning the
same config, it hit `max_reproposals` and **hard-crashed the trajectory** with an
uncaught `DuplicateCandidate`.

Root cause: the duplicate-suppression guard re-raised on exhaustion, and a
stuck/low-diversity proposer could kill the whole run. This is a robustness bug,
not a method-scores finding.

**Fix (committed):** on duplicate-exhaustion the driver now records a **failed
candidate attempt** for the step (`candidate: None`, `duplicate: true`, error
string) and a matching failed update row in `delivery_manifest`, then **continues
to the next step** instead of raising. Verified with a stuck-proposer repro
against the real sealed evaluator + real updater: the run completes with
`status=ok` and the duplicate-exhausted steps marked failed. Matches task book
§6.5 (proposer failures are recorded as failed attempts and the trajectory keeps
going; no cross-group access, no auto-restart of the batch).

**Regression test:** `test_duplicate_exhaustion_records_failed_step_and_continues`
in `tests/test_stepwise_memory_driver.py`. Relevant suite: **13 passed**.

## 12. Memory-loop root cause: T07 trial_id mismatch (2026-09-18, later)

With the duplicate-exhaustion fix in place, the live run
(`stepwise_diag_EGAB_v7_live`) no longer crashes and completes, but it exposed a
deeper defect: **no memory version was ever advanced**. All six updater calls were
`rejected` or `failed`, so the EGAB_MEMORY arm effectively ran with no online
memory, and the glm-flash proposer kept re-issuing the same config (LR-standard
variants) until it hit duplicate-exhaustion on later steps.

Root cause (verified): committed public events had `trial_id = None`, while the
memory validator's T07 rule matches updater references against
`events[].trial_id`. The glm-flash updater references `candidate_id`-style hashes
(e.g. `0b8b8fec4cbd163e`), and since `str(None)` matched nothing, **every** patch
was rejected as `references future/foreign/nonexistent trial ...`. This is a
harness defect, not a low method score — and it is exactly the kind of updater
failure the task book §7.3 requires checking.

Fix (commit `1db5990`): `make_real_evaluate` now sets
`trial_id = candidate_id` (`candidate_hash[:16]`) on every committed record, so
the validator's reference check accepts the IDs the updater naturally references.
Verified with the real sealed evaluator + real glm-flash updater: a patch is now
accepted (`memory_update_status=ok`, `memory_version_after=1`, `v00001` written)
and a T07 regression assertion was added to
`tests/test_run_stepwise_memory.py`. Relevant suite: **13 passed**.

## 13. Live run with memory-loop fixed + attempt-logging (2026-09-18, later)

Re-launched the real live EGAB_MEMORY diagnostic with the T07 fix
(`stepwise_diag_EGAB_v8_live_memfix`). This run is the first where the memory
loop actually functions end-to-end on the real model path:

- **Memory versions advance**: updater patches were accepted (`status=ok`) and
  versions `v00001`→`v00003` were written; host-verified `next_proposal_input`
  carried these versions into subsequent proposals.
- **Candidate diversity improved**: baseline 0.8601 → LR/standard 0.8354 →
  `extra_trees`/robust/depth4/n200 **0.9388**. The proposer moved off the
  LR-standard family once memory gave it evidence.
- **No crash**: the run completed all 6 steps (`status=ok`, `steps_completed=6`),
  confirming both the duplicate-exhaustion and T07 fixes.

Real finding (proposer/updater quality, not a harness defect): on steps 3-6 the
glm-flash proposer kept re-issuing already-committed configs and hit
duplicate-exhaustion, so only 2 distinct candidates were committed in the 6-step
budget. The updater also emitted **truncated, low-signal memory statements**
(e.g. "...changed_fields were", "...for extra"), so the memory carried little
actionable direction. These are recorded as development `diagnostic` findings for
the §7.3 update-usefulness check, not as harness failures.

Attempt-logging fix (commit `a8bcba8`): failed duplicate-exhaustion steps now record
the **actual proposed candidates** (`proposed_candidates`) in `self.steps` and in
`candidate_attempts.jsonl`, so the §7.3 attempt-failure rate is auditable and the
proposer-diversity limitation is visible in the artifacts. Regression assertion
added to `tests/test_stepwise_memory_driver.py`. Relevant suite: **13 passed**.

## 14. Cross-arm live diagnostics complete: EGAB vs GENERIC (2026-09-19)

The first block's two dynamic arms both completed **full live diagnostic runs** on
`molecular_biology_promoters / fold0 / seed230824` (real glm-flash proposer +
real updater + real sealed evaluator), using the frozen shared initial material.
Both now exercise the working harness (memory loop + host-verified delivery +
duplicate-exhaustion handling):

| arm | run | public best | records | memory versions |
| --- | --- | --- | --- | --- |
| EGAB_MEMORY | `stepwise_diag_EGAB_v8_live_memfix` | **0.9388** (extra_trees/robust/d4/n200) | baseline+2 | v1→v3 |
| GENERIC_MEMORY | `stepwise_diag_GENERIC_v2_live` | **0.9527** (extra_trees/none/d4/n50) | baseline+5 | v1→v3 |

Both arms beat the frozen baseline (0.8601). GENERIC_MEMORY committed more
distinct candidates (5 vs 2) and produced **complete, actionable memory
statements**, while EGAB_MEMORY's updater emitted truncated low-signal statements
— consistent with the §7.3 update-usefulness observation. This is a **single
diagnostic block**; per §7.4 it does not license a method conclusion (no cross-dataset
trend, and record counts differ). It does confirm the harness tech-check.

§6.4 tech-check status for the first block — all items now PASS:
- four-arm data/candidate/baseline/budget consistency ✅
- protocol counts correct, all requests/updates recorded ✅
- dynamic-group updates occur after real events and next input is host-verified ✅
- public/endpoint are not mixed on new records (endpoint gated on §7.1 freeze) ✅
- no cross-group data/memory access; immutable sealed files unchanged
  (sealed `public_outer_train.csv` / `split_manifest.json` / contract / baseline
  retain materialization mtime, untouched) ✅

The only remaining gated step is §7.1 endpoint freeze + final test scoring, which
the task book requires after the full matrix is planned/completed — not when
single diagnostic blocks finish.

## 15. Cross-task development diagnostics: sonar + saheart (2026-09-19)

Completed the two remaining development tasks (seed 230824, fold 0), both dynamic
arms each, using the same frozen brief / fixed harness with real glm-flash
proposer+updater and the real sealed evaluator. Frozen briefs were materialized
into the sonar/saheart blocks (they lacked the `runs/` arm dirs).

| task | arm | run | best (public) | baseline | records |
| --- | --- | --- | --- | --- | --- |
| molecular_biology_promoters | EGAB_MEMORY | stepwise_diag_EGAB_v8_live_memfix | 0.9388 | 0.8601 | b+2 |
| molecular_biology_promoters | GENERIC_MEMORY | stepwise_diag_GENERIC_v2_live | 0.9527 | 0.8601 | b+5 |
| sonar | EGAB_MEMORY | stepwise_diag_sonar_EGAB_v1_live | **0.9404** | 0.8276 | b+5 |
| sonar | GENERIC_MEMORY | stepwise_diag_sonar_GENERIC_v1_live | 0.832 | 0.8276 | b+2 |
| saheart | EGAB_MEMORY | stepwise_diag_saheart_EGAB_v1_live | 0.7767 | 0.7685 | b+3 |
| saheart | GENERIC_MEMORY | stepwise_diag_saheart_GENERIC_v1_live | 0.7767 | 0.7685 | b+3 |

Notes (all development diagnostics — the task book requires the full frozen matrix
before any method conclusion, §7.1/§7.4):
- Best candidates were tree ensembles where the memory steered off the
  LR-standard family: promoters GENERIC 0.9527 (extra_trees), sonar EGAB 0.9404
  (random_forest). On the harder saheart set both arms stayed near baseline.
- The glm-flash proposer repeatedly re-issued committed configs, producing
  duplicate-exhaustion on later steps (fewer committed candidates than budget);
  the harness recorded these as failed attempts rather than crashing, and memory
  versions advanced where the updater produced valid patches.
- Record counts are NOT equal across arms (data skew); the fixed §7.4 rule applies:
  no cross-task significance claim, and the two core differences
  (EGAB−NATIVE, EGAB−GENERIC) require NATIVE/STATIC runs and the full matrix.

## 16. First-block four-arm matrix complete: STATIC + NATIVE (2026-09-19)

Completed the two remaining arms of the first block
(`molecular_biology_promoters / fold0 / seed230824`) with the fixed harness —
real glm-flash proposer, real sealed evaluator, and (per §6.2) **no online-memory
updater** for the non-dynamic arms. STATIC kept the frozen shared brief; NATIVE was
launched with an empty initial-material string.

| arm | run | initial material | best (public) | baseline | records | memory |
| --- | --- | --- | --- | --- | --- | --- |
| STATIC | `stepwise_diag_STATIC_v1_live` | frozen brief | **0.9341** (random_forest/robust/d4/n100) | 0.8601 | b+4 | none (static) |
| NATIVE | `stepwise_diag_NATIVE_v1_live` | (empty) | **0.9341** (random_forest/none/d4/n100) | 0.8601 | b+5 | none (static) |

Verification (both PASS):
- `delivery_trace.jsonl` rows all `memory_update_status: "static"`, memory
  versions stay `none`, `memory_versions/` empty → no updater consumed ✓
- NATIVE `outcome.initial_material == ""` (no brief injected) ✓
- Both `status: ok`, `steps_completed: 6`, `host_verified_delivery: true` ✓
- STATIC hit duplicate-exhaustion twice (proposer re-issued committed LR
  configs); NATIVE committed all 6 distinct candidates ✓

The first block's four-arm matrix is now complete (real glm-flash path, one block):

| arm | public best | records |
| --- | --- | --- |
| EGAB_MEMORY | 0.9388 | b+2 |
| GENERIC_MEMORY | 0.9527 | b+5 |
| STATIC | 0.9341 | b+4 |
| NATIVE | 0.9341 | b+5 |

Core differences on this single block (diagnostic only, not a §7.4 conclusion):
- EGAB − NATIVE = +0.0047
- EGAB − GENERIC = −0.0139
- GENERIC − NATIVE = +0.0186

Per §7.4 a single block (< full planned matrix) does not license a method
conclusion; record counts differ across arms and only development tasks
(sonar/saheart) have the dynamic arms run so far. The remaining gated step is
§7.1 endpoint freeze + final outer-test scoring after the full freeze matrix.

## 17. sonar + saheart STATIC/NATIVE — three tasks four-armed (2026-09-19)

Launched the two remaining non-dynamic arms for the sonar and saheart dev tasks
(same fixed harness, real glm-flash proposer, real sealed evaluator, no online
memory updater per §6.2). STATIC used each task's frozen shared brief
(`runs/STATIC/egab_brief.md`, mirroring the promoters structure); NATIVE was run
with empty initial material. All runs `status:ok`, `steps_completed:6`,
`host_verified_delivery:true`, `memory_versions/` empty, and delivery traces all
`memory_update_status:"static"`.

complete four-arm matrix (public best w/ records = distinct committed candidates):

| task | baseline | EGAB_MEMORY | GENERIC_MEMORY | STATIC | NATIVE |
| --- | --- | --- | --- | --- | --- |
| molecular_biology_promoters | 0.8601 | 0.9388 (b+2) | 0.9527 (b+5) | 0.9341 (b+4) | 0.9341 (b+5) |
| sonar | 0.8276 | 0.9404 (b+5) | 0.832 (b+2) | **0.9747** (b+6) | 0.9591 (b+5) |
| saheart | 0.7685 | 0.7767 (b+3) | 0.7767 (b+3) | 0.7767 (b+3) | 0.7767 (b+3) |

Notes (dev diagnostics; §7.4 still governs — no method conclusion until the full
frozen matrix + §7.1 endpoint freeze):
- sonar STATIC (0.9747, extra_trees/none/n200) reached the highest of any arm on
  any task so far. On sonar the non-dynamic arms out-scored the dynamic EGAB/GENERIC
  arms (0.9404/0.832), highlighting why the fixed matrix is required before
  attributing gains to memory.
- saheart was hard: every arm stayed at 0.7767 (LR-standard/n100); tree ensembles
  did not lift the sealed score on this set.
- STATIC/NATIVE memory isolation held on all runs (memory `none`, no updater calls);
  NATIVE initial material was empty on all three tasks.
- Duplicate-exhaustion appeared on the saheart runs (`failed` rows in delivery trace
  where the proposer re-issued committed configs); records/candidates differ across
  arms by design of the live path.

## 18. Protocol deviation — seed mismatch between frozen config and materialized data (2026-09-19)

`configs/egab_memory_pilot_v1.json` and `frozen/experiment.json` declare
`split_seed = estimator_seed = 230823`, but **all** prepared development blocks
(3 tasks × folds 0/1/2) are materialized under `seed230824` and **no `seed230823`
blocks exist** anywhere in the artifact tree (0 found). This mismatch predates the
live matrix: the prepared data is what the sealed evaluator / baseline actually
reads.

Decision (user-directed, option 1): run the frozen dev matrix at the only
materialized seed, **230824**, and record this as a protocol deviation to be
reconciled (config + frozen experiment.json seed update) before §7.1 endpoint
freeze / final outer-test scoring. All baselines and public scores below are
therefore internally consistent (all arms on the same seed 230824 data), but the
frozen config's printed seed no longer matches runtime. No data was refit or
resampled to mask this; it is disclosed as-is.

## 19. Full frozen dev matrix (24 trajectories) — completion + §7.2 summary (2026-09-19)

All 24 frozen dev trajectories (3 tasks × repeat 1/2 × 4 arms) are now complete as
real glm-flash live diagnostics on the materialized seed-230824 data. Public best =
best inner-split ROC-AUC of each run's committed evaluation history; baseline is the
frozen per-task LR baseline on the same split.

| task | baseline | arm | rep1 | rep2 |
| --- | --- | --- | --- | --- |
| molecular_biology_promoters | 0.8601 | NATIVE | 0.9341 | 0.9341 |
| | | STATIC | 0.9341 | 0.9413 |
| | | GENERIC_MEMORY | 0.9527 | 0.9341 |
| | | EGAB_MEMORY | 0.9388 | 0.9349 |
| sonar | 0.8276 | NATIVE | 0.9591 | 0.9413 |
| | | STATIC | 0.9747 | 0.8320 |
| | | GENERIC_MEMORY | 0.8320 | 0.9591 |
| | | EGAB_MEMORY | 0.9404 | 0.9626 |
| saheart | 0.7685 | NATIVE | 0.7767 | 0.7771 |
| | | STATIC | 0.7767 | 0.7771 |
| | | GENERIC_MEMORY | 0.7767 | 0.7771 |
| | | EGAB_MEMORY | 0.7767 | 0.7771 |

### §7.2 fixed core differences (per-task arm deltas; mean/stdev over 3 tasks)

| difference | rep1 mean (sd) | rep2 mean (sd) | pooled mean |
| --- | --- | --- | --- |
| EGAB − NATIVE | −0.0047 (0.010) | +0.0073 (0.010) | **+0.0013** |
| EGAB − GENERIC_MEMORY | +0.0315 (0.055) | +0.0014 (0.002) | **+0.0165** |
| EGAB − STATIC (aux) | −0.0099 (0.017) | +0.0414 (0.063) | +0.0158 |
| STATIC − NATIVE (aux) | +0.0052 | −0.0341 | −0.0145 |

### §7.3 update-usefulness (development-diagnostic read, all updates retained, no score-filtering)
- Dynamic arms did advance memory versions on both repeats; updater produced a
  minority of `invalid`/`rejected` rows (e.g. promoters GENERIC rep2, saheart EGAB
  rep2) but runs continued and committed distinct candidates afterward.
- Duplicate-exhaustion (`failed` delivery rows where the proposer re-issued an
  already-committed config) appeared on most runs, so committed candidate counts
  vary by arm/repeat (3–6); §7.4's "equal candidates ≠ equal compute" caveat holds.

### §7.4 honest reading (single fold, dev-only, no method conclusion)
- **No systematic EGAB net gain: EGAB − NATIVE pooled ≈ +0.0013**, i.e. essentially
  zero across this single fold; the positive EGAB − GENERIC (+0.0165) is driven
  almost entirely by the sonar rep1 +0.108 outlier.
- **Heterogeneity is the dominant signal**: sonar arms swing across repeats
  (STATIC 0.9747→0.832, GENERIC 0.832→0.9591) with no stable arm ranking; saheart
  shows no arm lifting at all (all ≈ 0.777). This matches §7.4's
  "收益集中于单个任务或变化极不稳定 → 报告异质性与证据不足".
- Per §7.4 the correct next step is **not** to expand or tune: finish the frozen
  matrix (done) and stop, then optionally freeze candidate + run the §7.1 sealed
  outer-test endpoint for the descriptive final table. No p-value is used as a
  continue/stop criterion here (dev fold only).

## 20. §7.1 endpoint freeze + sealed outer-test scoring (2026-09-19)

All planned searches completed, so per §7.1 the final candidate of each of the 24
runs was frozen (best **public** candidate from that run's evaluation history), then
scored **once** against the **sealed outer test** (`sealed_endpoint/outer_test.csv`,
split-hash matched to the search contract). Proposers/updaters never saw the score.
Implemented as a thin scorer `scripts/score_stepwise_endpoints.py`, which is
idempotent (refuses/`--force`-gated re-open) and verifies
`split_manifest.split_hash == endpoint_manifest.split_hash` plus no outer-train/test
row-ID overlap before scoring.

Endpoint outer_test_roc_auc by arm, dataset-equal-weight (per-task mean of 2 repeats,
then mean over 3 tasks):

| arm | promoters | sonar | saheart | overall (equal-weight) |
| --- | --- | --- | --- | --- |
| NATIVE | 0.9506 | 0.9365 | 0.7769 | **0.8880** |
| STATIC | 0.9491 | 0.8995 | 0.7769 | 0.8751 |
| GENERIC_MEMORY | 0.9105 | 0.8989 | 0.7769 | 0.8621 |
| EGAB_MEMORY | 0.9375 | 0.9269 | 0.7769 | 0.8804 |

§7.2 fixed differences on the endpoint metric (dataset-equal-weight):

| difference | per-task | mean (sd) |
| --- | --- | --- |
| EGAB − NATIVE | promoters −0.0131, sonar −0.0096, saheart 0.0 | **−0.0076 (0.005)** |
| EGAB − GENERIC | +0.027, +0.0281, 0.0 | **+0.0184 (0.013)** |
| EGAB − STATIC | −0.0116, +0.0274, 0.0 | +0.0053 (0.016) |
| STATIC − NATIVE | rep1 +0.0004, rep2 −0.0261 | −0.0129 |

### §7.4-oriented endpoint reading
- On the **final sealed metric, NATIVE is the best arm (0.8880)**; EGAB (0.8804)
  is **worse than NATIVE by ≈ 0.0076**, so the EGAB memory module does **not**
  produce a systematic endpoint net gain on this single fold.
- EGAB beats GENERIC on the endpoint (+0.0184) — consistent with the §7.3
  observation that GENERIC's free-form summaries (and its low-signal/truncated
  statements) did not help on the outer test; but GENERIC's weak endpoint is not
  evidence EGAB is good in absolute terms.
- Public-vs-endpoint divergence is large for some runs (e.g. promoters GENERIC rep1
  public 0.9527 → endpoint 0.8704; sonar STATIC rep1 0.9747 → 0.957), which is the
  exact public/endpoint separation §7.1 requires and reinforces that single-run
  public wins are not configurable conclusions.
- saheart is a floor on all arms (≈0.777 for rep1, ≈0.776 for rep2): no arm lifts
  the endpoint there.
- Scope: one fold, dev-only, dataset-equal-weight descriptive summary. Per §7.2 no
  cross-dataset significance claim and no p-value-driven continue/stop. The honest
  §7.4 conclusion is heterogeneity + **no EGAB net endpoint gain vs NATIVE**; this
  is a dev signal to re-freeze an independent confirmation plan rather than claim a
  win.
