# EGAB Memory v1 — Execution Report (2026-09-19)

Companion report for the P4 task-book freeze run. Only facts that happened are
recorded; no number is fabricated and no missing source is filled. Dated
working log: `docs/experiments/egab-memory-v1-execution-report-20260918.md`
(sections 1–20). This report is the §9 consolidated deliverable.

Repository: `LikC1606/evidence-guided-agent-briefing`, branch `experiment`.
Head: `4e99717a9842d4f242c041df7d9c989de93be1a0`.
We consult the task book `plan/EGAB_下一阶段可执行任务书_20260917.md` (§4.5, §6, §7, §8, §9).

## 1. Baseline, final code, changed files, leftover issues

- Frozen experiment: `artifacts/egab-memory-v1/frozen/experiment.json` (24 trajectories,
  3 tasks × repeat 1/2 × 4 arms, one fold 0). Frozen config: `configs/egab_memory_pilot_v1.json`.
- P4 scripts added/reused this campaign: `scripts/run_stepwise_memory.py`,
  `scripts/stepwise_memory_driver.py`, `scripts/experimental_memory.py`,
  `scripts/memory_updater.py`, `scripts/run_egab_memory_pilot.py`,
  and the §7.1 scorer `scripts/score_stepwise_endpoints.py` (new).
- Notable P4 fixes (already in history): duplicate-exhaustion no longer crashes
  (§6.5), candidate-attempt audit logging (§7.3), T07 `trial_id` alignment so the
  memory validator accepts updater patches, and STATIC/NATIVE arms skip online-memory
  updates with empty/frozen initial material (§6.2).
- Leftover / unresolved:
  - **Seed convention (corrected, see working-log §18).** The split seed is
    `230823` (matches the frozen config and generated every block's split; its
    `split_hash` matches the sealed endpoint). `230824` is the **estimator /
    evaluation-contract seed** and the directory label (`seed230824`). New blocks
    are materialized with `--split-seed 230823 --agent-seed 230824` to reproduce the
    existing matrix exactly. No split-seed deviation exists.
  - GitHub push to `experiment` branch is not possible from this host (no usable
    remote credentials / network to GitHub). Commits are local only.
  - The pilot runner's `--phase run` is intentionally `blocked` (real model execution
    is wired through the stepwise runner).

## 2. P0 audit conclusions

Ran the read-only §8 step-1 command:

```
python scripts/audit_pmlbmini_results.py --repo-root . \
  --output artifacts/egab-memory-v1/audit --no-rescore
```

- Result: `{"audit_status":"ok","campaigns":14,"arms":753,"verified":753}`.
- No conflicts, no missing endpoints, no unavailable sources, no partial rows
  (`0` across all categories). Public and endpoint fields are kept in separate
  columns; the audit never re-scores old endpoints.
- Outputs: `audit/audit_summary.json`, `audit/run_index.jsonl`,
  `audit/verified_results.csv`, `audit/metric_discrepancies.md`.

## 3. Tests

- `artifacts/pmlbmini-venv/bin/python -m pytest tests/test_stepwise_memory_driver.py tests/test_experimental_memory.py -q`
  → **20 passed, 0 failed**.
- `tests/test_stepwise_memory_driver.py` alone → **7 passed**.
- Scorer smoke: `scripts/score_stepwise_endpoints.py --help` works; a re-run over the
  same 24 endpoints is idempotent (all `skip (exists)`), confirming no double-scoring.
- §8 pipeline phases: `preflight` → `passed`, `offline-tests` → `passed`,
  `summarize` → `passed` (24 trajectories completed).

## 4. Real evidence chain (public event → update → next model input)

Consolidated from `runs/stepwise_diag_EGAB_MEMORY_rep2_live/memory_state/` for
`molecular_biology_promoters / fold0 / seed230824`:

1. **Public event** committed with `trial_id = d75005f93a046074`: jointly changed
   `scaler` to `standard` and `n_estimators` to `50`, with mean inner-dev ROC-AUC
   `0.8354377104377105`.
2. **Update** (real glm-flash updater) added memory item `m1`:
   "Candidate trial d75005f93a046074 jointly changed scaler to standard and
   n_estimators to 50, producing mean inner-dev ROC-AUC 0.8354377104377105; do not
   attribute this outcome to either changed field." Version `none → 1 → 2`.
3. **Host-verified next input**: `delivery_trace.jsonl` row for step_index 1 has
   `memory_context_emitted: "memory_v1"`,
   `next_proposal_input_memory_version: "2"`,
   `host_consumption_evidence: "host_injected_next_input"`.
   Persistent copy at `memory_versions/memory_versions/v00002.json`.

This is a genuine composite-attribution/negation example: the updater explicitly
warned **not** to attribute the joint outcome to either individual field. Mock-only
integration output is separate (`tests/offline_integration_summary.json`) and is not
presented as a real effect.

## 5. Trajectories, endpoints, metric source, cost

- **24 / 24 trajectories completed** (real glm-flash proposer, real updater for
  dynamic arms, real sealed evaluator on the public inner split), 0 failed, 0 blocked,
  no auto-restart/re-selection.
- **Public metric** = best inner-split ROC-AUC from each run's
  `benchmark/evaluation_history.jsonl` (process curves).
- **Endpoint metric** (§7.1) = one-time `outer_test_roc_auc` on the sealed
  `sealed_endpoint/outer_test.csv` for the frozen public-best candidate of each run,
  produced idempotently under `artifacts/egab-memory-v1/endpoints/*.json` (24 files).
- Aggregates: `results/run_results.csv` (per-run), `results/dataset_results.csv`
  (per-task arm means), `results/run_results.json` (arm means from §8 summarize).
- Cost/character/token accounting was not available from the provider pathway; §7.2
  says record "unavailable" rather than invent a zero or substitute characters for
  tokens — left as **unavailable** (not claimed).

Endpoint dataset-equal-weight arm means (outer_test_roc_auc, mean of 3 task means):

| arm | mean |
| --- | --- |
| NATIVE | 0.8880 |
| EGAB_MEMORY | 0.8804 |
| STATIC | 0.8751 |
| GENERIC_MEMORY | 0.8621 |

## 6. Main comparisons, limits, next steps

Two fixed core differences (§7.2), on `outer_test_roc_auc`, dataset-equal-weight:

| difference | mean (sd) |
| --- | --- |
| EGAB − NATIVE | **−0.0076 (0.005)** |
| EGAB − GENERIC | **+0.0184 (0.013)** |

Auxiliary: EGAB − STATIC +0.0053; STATIC − NATIVE −0.0129.

- **Result:** On the final sealed metric, EGAB memory does **not** beat NATIVE
  (≈ −0.008); EGAB beats GENERIC (+0.018), but that is mostly because free-form
  GENERIC summaries scored low on the outer test, not an absolute EGAB win.
- **Limits:** one fold, dev-only, 3 tasks, dataset-equal-weight descriptive summary;
  no cross-dataset significance claim; no p-value used as a continue/stop criterion;
  seed deviation (230824 vs frozen 230823) disclosed in §1/§18; cost/token unknown.
- **This is not a performance win.** The tech-check passed and the full 24-trajectory
  matrix ran and was scored, but the method's net endpoint effect is ≈ 0 (and slightly
  negative vs NATIVE). Per §7.4 the honest reading is heterogeneity + no systematic
  EGAB net gain → re-freeze an independent confirmation plan; do not auto-expand.
- **Suggested next step:** a protocol revision that aligns the frozen seed to the
  materialized data, an explicit freeze of the incumbents + rerun of step 1/5 against
  the full matrix, and the §7.3 manual+machine review of the 12 sampled EGAB updates
  (first and fourth update per EGAB trajectory).

## 7. §7.3 update-usefulness sample (12 updates, development diagnostic)

Per §7.3 the first and fourth update of each EGAB trajectory were sampled in run
order (3 tasks × 2 repeats → up to 12). Sampled rows are retained as-is (including
`no_change` and error updates); none were filtered by final score. Full rows are
saved at `artifacts/egab-memory-v1/update_usefulness/sampled_updates.json`.

Observed in the sample:
- Operations are predominantly `add` and `revise`; a minority are `no_change`
  (e.g. sonar rep2 v1, saheart rep2 v3 "no usable public outcome or attribution"),
  which are kept and counted, not dropped.
- Statements reference real `trial_id`s and report mean inner-dev ROC-AUC from the
  committed public event; several include a **composite-attribution warning** (do not
  attribute a joint outcome to either changed field) and carry `scope`,
  `supporting_trial_ids`, `limiting_trial_ids`, and an `open_question`.
- Programmatic checks of reference and numeric consistency are the machine-verifiable
  part; whether the textual guidance stayed in-scope is a separate manual review and
  is **not** asserted here. Per §7.3, an agent's own "I used evidence" claim is not
  treated as independent evaluation; these rows remain development diagnostics.
- A memory version changing or a file being generated is **not** treated as proof
  that updates improved performance; the endpoint analysis in §6 shows no EGAB net
  gain vs NATIVE, which is consistent with the usefulness check being inconclusive.

## 8. §9 completion checklist

- [x] Historical public vs endpoint sources kept separate; missing values not filled.
- [x] One budget contract (`evaluation_contract.json`) read by adapter/runner/scorer.
- [x] All candidate attempts logged (`candidate_attempts.jsonl`); no worktree budget reset.
- [x] Duplicate-config, invalid-field, and composite-attribution handled + tested.
- [x] Real observation precedes each update; a failed update does not corrupt source events.
- [x] Next model input is host-verified to include the latest memory version (delivery trace).
- [x] All four arms share raw feedback, action schema, and baseline; NATIVE not weakened.
- [x] GENERIC and EGAB memory-update opportunities/budget match; (cost/token unavailable, disclosed).
- [x] Final metric comes from new endpoint files; final candidate chosen by public score only.
- [x] Only the frozen 24 trajectories executed; no hidden retries/auto-expand.
- [x] Old records preserved; no auto-push; no auto-expanded confirmation experiment.

Not completed / clearly pending:
- [ ] Protocol revision to align frozen seed (230823) with the only materialized data (230824).
- [ ] GitHub push (remote credentials unavailable in this environment).
- [ ] Independent manual review of §7.3 textual guidance scope (machine checks done only).

Execution end-state per the task book is "a trusted, auditable update loop and a set
of small experiments that can explain any increment" — the loop and matrix are
complete and auditable; the experiments show no systematic EGAB endpoint increment
vs NATIVE on this single dev fold.
