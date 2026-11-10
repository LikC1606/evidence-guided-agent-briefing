# Same-task Qwen2.5-14B notice-placement replication

**The front-versus-tail effect reproduced with the fixed 14B model on the same
36 tasks:** front succeeded on 22/36 and tail on 2/36, **+55.56 percentage
points**, 21 paired wins, 1 loss and 14 ties. The prespecified two-sided exact
McNemar test gives **p = 1.0967254638671875e-5**; the 95% stratified task
bootstrap interval is **[38.89, 72.22] points**.

The no-notice control succeeded on 21/36. Front versus absent was **+2.78
points, 3 wins / 2 losses / 31 ties, p = 1**, a secondary descriptive
comparison. Collaboration benefit remains unestablished. Five front episodes
executed no environment step, against none in absent, so front placement also
does not establish a safe interface. Non-significance does not show equivalence.

## Design and inference boundary

The [protocol](../notice-position-replication-protocol.md), plan, source and
analyzers were frozen before model calls and published in commit `b835ca7`.
The actor and helper both use `Qwen/Qwen2.5-14B-Instruct`, revision
`cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`. All 18 model files, including
eight weight shards, were freshly checked against the pinned metadata.
Execution retained FP16, SDPA with cuDNN SDP disabled, the fixed Docker image
and one GPU selected by UUID. Inference was local and network-disabled.

This reuses the [7B reference](notice-position-control-20261110.md)'s exact
36 tasks, six per existing `valid_seen` family, three-arm schedule, seeds,
controller source, notice and chat placement, demonstrations and episode
budgets. The absent arm retains the same controller and helper; it is not the
original native ReAct baseline. The model bundle changes for both actor and
helper, so the comparison does not isolate actor scaling or parameter count.

The tasks were already evaluated in the reference study. This is replication
across two model sizes in the Qwen2.5 family, not new unexposed targets, 72
independent tasks, cross-family transfer, or an official `valid_unseen` result.
The task remains the inference unit. Primary and secondary intervals use
20,000 resamples, seed 20261110, with six task draws per fixed family.

## Outcomes and action execution

| Arm | Success | Zero-step episodes | Think / ask / other outputs | Native steps | Mean model calls | Mean prompt / generated tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No notice | 21/36 | 0/36 | 163 / 0 / 570 | 575 | 21.14 | 44,938.75 / 345.19 |
| Front notice | 22/36 | 5/36 | 122 / 203 / 389 | 391 | 21.39 | 50,125.14 / 460.72 |
| Tail notice | 2/36 | 34/36 | 32 / 968 / 16 | 16 | 32.33 | 84,295.97 / 641.50 |

The tail's repeated ask outputs consume actor calls even after the delivery
cap refuses further requests. An `other` output is not automatically an
executed action; native receipts determine environment steps. Both tail
episodes that acted succeeded; 34 never acted. Five front episodes never acted,
while all absent episodes acted. Among acting episodes, the median first-step
actor call was 3 for absent and front, and 4.5 for tail; non-acting episodes
have a null first-step index.

| Task family (six tasks each) | Absent | Front | Tail |
| --- | ---: | ---: | ---: |
| look_at_obj | 4/6 | 4/6 | 2/6 |
| pick_and_place | 3/6 | 3/6 | 0/6 |
| pick_clean_then_place | 4/6 | 5/6 | 0/6 |
| pick_cool_then_place | 4/6 | 4/6 | 0/6 |
| pick_heat_then_place | 4/6 | 5/6 | 0/6 |
| pick_two_obj | 2/6 | 1/6 | 0/6 |

Tail versus absent was −52.78 points, 1 win / 20 losses / 15 ties,
p = 2.09808349609375e-5. Secondary and family comparisons are descriptive,
without multiplicity-adjusted claims.

## Prespecified cross-model description

| Model | Absent | Front | Tail | Front − tail | Primary p |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | 22/36 | 23/36 | 0/36 | +63.89 points | 2.384185791015625e-7 |
| Qwen2.5-14B-Instruct | 21/36 | 22/36 | 2/36 | +55.56 points | 1.0967254638671875e-5 |

The task-paired contrast `D = (front − tail)14B − (front − tail)7B` is
**−8.33 points**, with a 95% stratified percentile interval of
**[−27.78, 11.11] points**. Each bootstrap draw retains a whole shared task's
two models and three arms. This is a prespecified secondary description,
without a cross-model significance claim. It does not show attenuation with
model size, equivalence, or a parameter-count mechanism.

The addition is a controlled interface failure reproduced in two specified
models on the same targets. It strengthens the scope beyond the initial 7B
result; it does not demonstrate a new collaboration algorithm or a general
rule that tail instructions are harmful. A length-matched neutral notice,
other model families, new task families and matched advice-content controls
remain untested. The ScienceWorld negative decisions remain unchanged.

## Execution and complete accounting

All 36 zero-model resets matched reference initial-observation hashes. The
nine-episode smoke passed functional and receipt-integrity checks; its success
rate did not gate the formal run or cause tuning. Formal execution then ran
the full unchanged 108-cell schedule from the beginning, without infrastructure
errors, unattempted cells or partial-data reuse. It completed at
**2026-11-11 01:18:57 Asia/Shanghai**. The per-episode limits remained 29 actor
calls, 45 total generations, 4,500 generated tokens, 50 native steps and 900
seconds, including the same helper request/call limits.

| Stage | Episodes | Model calls | Prompt tokens | Generated tokens | Episode-seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Functional smoke | 9 complete | 248 | 555,802 | 4,592 | 331.95 |
| Formal replication | 108 complete | 2,695 | 6,456,955 | 52,107 | 3,907.50 |

Formal calls were 761 absent, 770 front and 1,164 tail. Smoke is excluded from
primary evidence and reported separately. Episode time excludes setup; the GPU
shared compute with another workload, so elapsed time is descriptive. There
was no new model API or GPU rental. The initial environment-string runtime
probe failure was before model calls; its diagnostic and the subsequent
actual-device check remain archived.

## Evidence and offline reproduction

- [Full statistics JSON](notice-position-replication-14b-20261111.json), copied
  byte for byte from the frozen wrapper's output.
- [Complete archive](../../artifacts/notice-position-replication-20261110/README.md):
  protocol, source, smoke and formal native receipts, costs and logs.
- [Network-disabled container recomputation](../../artifacts/notice-position-replication-20261110/offline-verification.json):
  only archived reference/replication inputs mounted read-only, with no model,
  original pilot or dataset mount. Both generated result files matched byte
  for byte. This verifies recorded evidence, not a fresh model run.

From the repository root, use an output directory that does not yet exist:

```sh
campaign=artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1
reference=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_replication.py" \
  --campaign "$campaign" --reference-campaign "$reference" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
cmp "$campaign/derived/result.md" "$FRESH_RECOMPUTE_DIR/result.md"
```

The archive's generated Markdown retains its frozen wording. This result page
adds the completed two-model interpretation without rewriting that output.

Protocol SHA256: `422ac12513cf7b5c9d4008f7145aa199204d61bacac986238c29e4e3f7e7d4cb`.
Plan SHA256: `0e3106844df3277f20114c96262c4ce7d3daa204fae8a507dde425ddd5283980`.
Result JSON SHA256: `bed3e379b6ed6117de5ee7f5c81ff64ad41d356bd29104e9be0051557821e8f1`.
