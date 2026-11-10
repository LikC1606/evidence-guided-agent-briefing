# Controlled ALFWorld notice placement: 2026-11-10 result

**Moving the optional-tool notice from the continuation boundary to the front
improved success by 63.89 percentage points under one common controller.** The
front arm succeeded on 23/36 tasks and the tail arm on 0/36; the prespecified
two-sided exact McNemar test gives **p = 2.384185791015625e-7**, with 23 paired
wins, 0 losses and 13 ties. The prespecified 95% stratified task bootstrap
interval is **[50.00, 77.78] percentage points**.

The no-notice control succeeded on 22/36. Front versus absent was 5 wins,
4 losses and 27 ties, **+2.78 points, p = 1**, a secondary descriptive comparison.
Thus the placement effect is supported in this setup; a collaboration benefit
beyond the no-notice control is not established. Non-significance does not show
equivalence. The earlier ScienceWorld negative decisions remain unchanged.

**Follow-up completed 2026-11-11:** the same 36 tasks and controller settings
were [replicated with Qwen2.5-14B](notice-position-replication-14b-20261111.md),
with absent/front/tail success 21/36, 22/36 and 2/36. The front-minus-tail
effect reproduced (+55.56 points, exact p = 1.0967254638671875e-5).
This follow-up is reported separately; it does not create more independent
tasks, overturn the no-collaboration-benefit interpretation, or prove safety.

## Design and evidence boundary

The [protocol](../notice-position-control-protocol.md), target pool, model,
source, schedule and analysis were frozen before model calls. Thirty-six
targets were selected by a deterministic hash order, six per existing ALFWorld
`valid_seen` family, excluding the 30 targets found in checked prior exposure
manifests. Selection did not use task outcomes. This is not the official
`valid_unseen` test, cross-family transfer, or proof that all earlier exposure
is known.

All three arms use one `NoticePositionActor`, the same revision-5 controller,
helper, action parser, demonstrations, automatic consultation, refusal handling
and budgets. The front and tail arms relocate an identical notice block while
preserving the native transcript byte for byte and keeping chat history at the
same prefix location. The absent arm retains the helper and automatic
consultation, so it is **not the original native ReAct baseline**. The tail arm
also differs from historical rev5, which placed prior chat at the tail.

The local model is `Qwen/Qwen2.5-7B-Instruct`, pinned revision
`a09a35458c702b33eeacc393d103063234e8bc28`, with greedy generation and matched
task-derived seeds. Each episode allows 29 actor calls, 45 total generation
calls, 4,500 generated tokens, 50 native environment steps and 900 seconds;
at most four helper requests are delivered. Request-cap refusals continue under
the shared budget; the episode-ending hard ceiling is disabled. Each target's
three arms form a shuffled block. The independent inference unit is the task.

The complete primary record is `alfworld-notice-control-20261110-v3`, 108/108
episodes, no infrastructure errors. It is an administrative full replacement
after a documented runtime-capacity failure, not an independent replication of
an earlier complete study. No historical episodes or partial replacement data
enter the primary test. The frozen analyzer verified the complete schedule,
budgets, native receipts and every delivered actor prompt.

## Task outcomes and behavior

| Arm | Success | Zero-step episodes | Think / ask / other outputs | Total native steps | Mean model calls | Mean prompt / generated tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No notice | 22/36 (61.11%) | 0/36 | 173 / 0 / 537 | 541 | 20.97 | 44,595.97 / 375.03 |
| Front notice | 23/36 (63.89%) | 0/36 | 173 / 22 / 512 | 518 | 21.06 | 47,331.58 / 388.75 |
| Tail notice | 0/36 (0%) | 35/36 | 17 / 1,026 / 1 | 1 | 36.53 | 102,630.72 / 1,178.83 |

The tail arm spent most actor turns producing ask outputs, including refused
asks after the delivery cap. These attempts still consume actor calls and are
not additional delivered helper requests. An `other` output is not automatically
an executed action; native step receipts determine execution.

All 36 absent episodes and all 36 front episodes acted, with a median first
environment action at actor call 3 (range 2–3). Only one tail episode acted,
at call 3; the remaining 35 have no first-action event. The median longest
consecutive sequence of actor calls without an environment step was 2 for
absent, 2 for front and 29 for tail (ranges 1–2, 1–11 and 26–29).

| Task family (six targets each) | Absent | Front | Tail |
| --- | ---: | ---: | ---: |
| look_at_obj | 3/6 | 6/6 | 0/6 |
| pick_and_place | 4/6 | 3/6 | 0/6 |
| pick_clean_then_place | 4/6 | 4/6 | 0/6 |
| pick_cool_then_place | 3/6 | 3/6 | 0/6 |
| pick_heat_then_place | 5/6 | 5/6 | 0/6 |
| pick_two_obj | 3/6 | 2/6 | 0/6 |

The secondary tail-versus-absent comparison is −61.11 points, 0 wins,
22 losses and 14 ties, exact p = 4.76837158203125e-7. Secondary and family
comparisons remain descriptive, without multiplicity-adjusted claims. The
primary interval uses 20,000 resamples, seed 20261110, resampling six complete
task triples within each family and linear percentile interpolation. It
describes task uncertainty within this design, not uncertainty across models
or task families.

## Runtime interruption and complete cost accounting

The nine-episode smoke stage passed execution and integrity checks. Its success
rate was not an execution gate and did not cause a prompt or policy revision.
The original v2 confirmation stopped at scheduled episode 62 with `OSError 28`:
the isolated 2 GiB `/tmp` filled while FastDownward copied its shared library.
The failed episode made zero model calls. Its 61 completed episodes, one
infrastructure failure and 46 unattempted cells remain separately archived;
there is no partial primary analysis and no failed-cell replacement.

The [runtime amendment](../../artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/recovery/runtime-amendment.json)
increased only the temporary-directory limit to 8 GiB. A
[capacity probe](../../artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/recovery/capacity-probe.json)
reset all 108 scheduled environments in one process without model calls,
leaving at least 4,841,308,160 bytes free. Standard preflight reset all 36
targets again. v3 then ran the entire unchanged plan from the beginning.
The partial success aggregates were not inspected to select the replacement
design. These are the same preselected tasks, some already executed in the
interrupted attempt, not a newly unexposed task sample.

| Stage | Episode accounting | Model calls | Prompt tokens | Generated tokens | Episode-seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| v2 smoke | 9 complete | 261 | 611,590 | 6,259 | 248.76 |
| v2 interrupted confirmation | 61 complete + 1 infrastructure failure; 46 unattempted | 1,602 | 4,038,949 | 39,977 | 1,624.01 |
| v3 complete confirmation | 108 complete | 2,828 | 7,004,098 | 69,934 | 2,826.26 |

Confirmation calls are 755 absent, 758 front and 1,315 tail. Equal ceilings did
not yield equal actual consumption. Episode time excludes setup; the GPU was
shared, so these times are descriptive rather than an isolated efficiency
comparison. All model inference was local, with no new external model API or
GPU rental. Zero-model preflight and capacity records are separate from the
model-call totals above.

## What this adds, and what remains open

The [historical nine-campaign record](../alfworld-notice-position.md) could not
separate prompt layout from actor implementation. This study removes that
confound for a fixed notice/controller combination and confirms a large
placement effect on task success and action execution. It supports an
interface failure result, not a new general agent capability or a broad claim
that tail instructions are harmful.

It does not isolate the psychological cause, prove that damage requires the
first call, test recovery after closing the ask channel, or establish advice
quality. Realized helper requests and replies change with the trajectory;
holding helper configuration fixed does not hold every generated reply fixed.
Avoiding the tail failure is also not evidence of net improvement over the
no-notice control.

The next contribution should separate an interface's ability to preserve
action execution from useful advice content. The subsequent 14B same-task
replication is now complete, as linked above. A length-matched neutral notice,
other model families and source-derived versus matched neutral advice under
the same interface and computation budget remain unperformed tests.

## Evidence and offline reproduction

- [Machine-readable result](notice-position-control-20261110.json), copied
  byte for byte from the frozen supplementary analysis.
- [Campaign archive and manifests](../../artifacts/notice-position-control-20261110/README.md):
  smoke, interrupted v2, complete v3, frozen source, native receipts and logs.
- [Original protocol navigation](../notice-position-control-protocol.md) and
  [supplementary analysis source](../analysis/notice_position_control.py).

From the repository root, choose an output directory that does not yet exist:

```sh
campaign=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_control.py" \
  --campaign "$campaign" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
cmp "$campaign/derived/result.md" "$FRESH_RECOMPUTE_DIR/result.md"
```

This verifies the archived plan, source and receipts without loading the model.
The human interpretation on this page is additional to the unchanged generated
`derived/result.md`. Model weights, dataset installation and the GPU runtime
are not bundled; offline recomputation is not a fresh model replication.

Protocol SHA256: `fd632fe260599143c46a694c4f813057d7d1ddf695556e3a928c2b21e171d9f9`.
Plan SHA256: `065fcdc2192dc28d8ee71e27c73e63c09c7ebffe144f3c7e8e4eabc745db01f7`.
