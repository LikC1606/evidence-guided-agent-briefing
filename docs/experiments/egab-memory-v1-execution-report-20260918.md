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
