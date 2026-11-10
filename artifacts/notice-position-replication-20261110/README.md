# Same-task 14B replication, complete

The formal campaign completed **108/108 episodes with no infrastructure errors**, at 2026-11-11 01:18:57 Asia/Shanghai. Absent/front/tail success is **21/36, 22/36 and 2/36**. Front minus tail is +55.56 percentage points, exact p = 1.0967254638671875e-5, 95% stratified task interval [38.89, 72.22] points. [The result page](../../paper/results/notice-position-replication-14b-20261111.md) gives interpretation, costs and limits; front versus absent remains p = 1, and five front episodes never acted.

## Separate stages

| Stage | Records | Role and accounting |
| --- | --- | --- |
| Nine-episode smoke, complete | [Plan](alfworld-notice-replication-14b-20261110-v1-smoke/plan.json), [lock](alfworld-notice-replication-14b-20261110-v1-smoke/protocol-lock.json), [verified receipts](alfworld-notice-replication-14b-20261110-v1-smoke/run/analysis.json), [costs](alfworld-notice-replication-14b-20261110-v1-smoke/attempt-accounting.json) | Functional/integrity gate only; nine complete, zero infrastructure errors; excluded from primary evidence |
| Formal replication, complete | [Plan](alfworld-notice-replication-14b-20261110-v1/plan.json), [lock](alfworld-notice-replication-14b-20261110-v1/protocol-lock.json), [analysis identity](alfworld-notice-replication-14b-20261110-v1/replication-lock.json), [native analysis](alfworld-notice-replication-14b-20261110-v1/run/analysis.json), [derived result](alfworld-notice-replication-14b-20261110-v1/derived/result.json), [costs](alfworld-notice-replication-14b-20261110-v1/attempt-accounting.json) | All 108 planned cells, no unattempted or unclosed cells, no failed-cell replacement or partial pooling |

The [protocol](../../paper/notice-position-replication-protocol.md) and plans were frozen at 2026-11-10 16:00:21 UTC (2026-11-11 00:00:21 Asia/Shanghai), before model calls, then published as commit b835ca7. The directory date follows preparation and UTC identity. Smoke began at 16:07:09 UTC. Its success rate did not gate continuation or change the design. The [execution gate](alfworld-notice-replication-14b-20261110-v1/execution-gate.json) opened after integrity checks; the formal run began at 16:13:13 UTC and reran all scheduled tasks from the beginning.

Actor and helper both use Qwen2.5-14B-Instruct, revision cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8. The same 36 previously evaluated tasks, six existing valid_seen families, controller, schedule, seed, demonstrations and episode budgets match the [7B reference](../notice-position-control-20261110/README.md). The models do not provide 72 independent tasks, model-family transfer or a pure parameter-count intervention.

## Checks and costs

[Fresh full-file verification](preparation/model-verification.json) checked all 18 files, including eight weight shards. [The runtime probe](preparation/runtime-probe-validated.json) checked one visible GPU UUID, CUDA computation and 8 GiB executable scratch. The runtime changes NVIDIA_VISIBLE_DEVICES to void after device injection; the initial string-assertion failure and actual-device diagnostic remain archived. Both CUDA and nvidia-smi saw only the requested GPU. That failure preceded model calls and changed no model/controller settings. Shared compute makes elapsed time descriptive.

[Offline integration](preparation/offline-integration-check.json) used reused 7B receipts with the prospective plan, made zero model calls, and supplied only software verification. Its synthetic outputs are excluded. [Final container recomputation](offline-verification.json) used only archived reference and replication trees mounted read-only, without network, original model, pilot or dataset mounts. The final JSON and Markdown matched original outputs byte for byte. [A separate receipt check](receipt-verification.json) reconstructed native success, zero-step counts, costs, exact paired tests and the joint-task cross-model interval without importing the frozen analyzer.

Smoke used 248 model calls, 555,802 prompt tokens and 4,592 generated tokens. Formal replication used 2,695 calls, 6,456,955 prompt tokens and 52,107 generated tokens. All inference was local; no new API or GPU rental. Attempt accounting retains stage-level usage and all rows. No new model job is scheduled by this archive.

The [controller](preparation/campaign_controller.py), [launch identity](preparation/controller-launch.json), [event history](preparation/controller-events.jsonl) and [final status](preparation/controller-status.json) bind the run and completion. [The launch check](launch-verification.json) and prior status copy remain historical snapshots. The controller completed and its model container exited; other services were left running.

## Preservation and reproduction

Source, plan, protocol, receipts, analyses and costs retain original bytes. Runtime shell commands, logs, machine-specific preparation helper and model-path text use reversible original-text JSON records; encode original_text as UTF-8 to reconstruct their original files. Local paths are execution provenance, not portable defaults. Models, datasets and installed runtime are not bundled.

[The current manifest](manifest.json) covers published files except itself. [The pre-model manifest](pre-model-manifest.json) preserves the initial freeze; prior snapshot manifests describe their historical publication state and are not current-file checks. Original 7B and historical evidence bytes remain unchanged. From the repository root, choose a fresh output directory:

```sh
campaign=artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1
reference=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_replication.py" \
  --campaign "$campaign" --reference-campaign "$reference" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
cmp "$campaign/derived/result.md" "$FRESH_RECOMPUTE_DIR/result.md"
```

This recomputes archived evidence; it is not a fresh model run. The generated Markdown retains its frozen wording, while the paper result page explains the completed two-model scope.
