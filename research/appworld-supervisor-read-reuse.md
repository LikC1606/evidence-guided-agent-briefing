# Reusing fixed supervisor responses in AppWorld

The Qwen agents often read AppWorld's supervisor profile and simulated
account records again after signing in or switching apps. The pinned
0.1.3.post1 engine keeps both records fixed for a task. The static
response cache can serve a repeated, argument-free GET to either
endpoint after the first successful native response. The cache belongs
to the episode's worker. Each hit still consumes the usual cell and
episode request budgets and appears in AppWorld's request log.

The current `--mode selective-page-receipts` enables this cache. The frozen
launchers pass `--reuse-supervisor-reads` explicitly.
The mode also includes pagination receipts, recovery from empty actions,
and the original documentation, page and detail caches. The comparison
below includes duplicate write rejection reuse in both cached arms.

Use the complete official AppWorld 0.1.0 Dev, Test Normal and Test
Challenge splits for Qwen3.5-4B and Qwen3.5-9B. Replay model replies from
the [matched pagination receipt study](appworld-matched-page-review.md)
from the original initial state. Both cached variants use the same
recorded replies, so the comparison isolates actual API dispatches.
Verify the model and tool trajectory, logical API log, final database
bytes and official grades for every task. Compare the new dispatch
counts against the archived replay with the previous caches.

Frozen code and run records (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW`) ·
Previous cache audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-matched-response-reuse-20261121.UnFbe9i6`)

## Audited results

| Model | Official split | Tasks passed in all three variants | Native dispatches without caches | With previous caches | With supervisor reuse | Additional requests avoided |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 21/57 | 2,532 | 2,370 | 2,165 | 205 |
| Qwen3.5-9B | Dev | 29/57 | 2,896 | 2,609 | 2,554 | 55 |
| Qwen3.5-4B | Test Normal | 56/168 | 6,172 | 5,018 | 4,861 | 157 |
| Qwen3.5-9B | Test Normal | 89/168 | 5,006 | 4,772 | 4,688 | 84 |
| Qwen3.5-4B | Test Challenge | 79/417 | 14,214 | 13,495 | 12,837 | 658 |
| Qwen3.5-9B | Test Challenge | 141/417 | 14,888 | 14,074 | 13,671 | 403 |
| Both models | Both test splits | 365/1,170 | 40,280 | 37,359 | 36,057 | 1,302 |

On the two official test splits, the new cache avoided 1,302
additional native requests, a 3.49% reduction from the earlier cache
configuration. All caches combined avoided 4,223 dispatches, a 10.48%
reduction from the uncached runs. Each cached arm recorded 40,446
logical requests, including attempts rejected at the cell limit.

Across the six full splits, all 1,284 replayed episodes preserved actor
replies, tool observations, logical request logs, final database bytes
and task pass flags. The previous 4B Challenge cache archive contains
one historical assertion count of 7/9 on a failing state. Both copies
of that state scored 5/9 when regraded with hash seed 42. The aggregate
records the matched regrade and the archived assertion counts.
Complete audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW/aggregate.json`)

## Combining action recovery and the response caches

Replay the complete Qwen3.5-9B action recovery treatment with all
response caches enabled. The source is the treatment from the paired
live control experiment, verified by its results hash. All 585 test
episodes preserved the treatment's actor replies, native request log,
final state and task grade. The completion differences come from fresh
generation after the same unusable reply. The dispatch differences
also include exact replay of the recovered trajectories with caching.

| Official split | Tasks passed, live control → recovery with caches | Task change, pp [95% CI] | Native dispatches, live control → recovery → recovery with caches |
| --- | ---: | ---: | ---: |
| Test Normal | 82/168 → 90/168 | +4.76 [1.19, 10.12] | 5,291 → 5,409 → 5,116 |
| Test Challenge | 131/417 → 138/417 | +1.68 [0.72, 2.88] | 14,455 → 14,299 → 13,053 |

The combined policy completes 15 more tasks and makes 1,577 fewer
native dispatches (7.99%) across the two test splits relative to the
live control. The new supervisor cache accounts for 483 dispatches
avoided on the recovered trajectories.
Paired outcome and dispatch audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW/verified-action-recovery/aggregate.json`) ·
[Live completion comparison](appworld-action-recovery-handoff.md)

## Recompute the replay audit

For a finished model and split, the frozen auditor recreates the
summary from the replay, its uncached source and the original AppWorld
task list. It independently counts supervisor cache hits from the
source's native request log.

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_ROOT="$AW_ARCHIVE/egab-appworld-agent-20261119"
AW_RUN="$AW_ARCHIVE/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW"
AW_MATCH="$AW_ARCHIVE/egab-appworld-matched-page-review-20261121.mzRoms10"
AW_PRIOR="$AW_ARCHIVE/egab-appworld-matched-response-reuse-20261121.UnFbe9i6"
AW_CASE=qwen3.5-4b/test_normal
AW_AUDIT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-supervisor-audit.XXXXXXXX")
(cd "$AW_RUN" && sha256sum -c frozen.sha256)
test "$(cat "$AW_RUN/$AW_CASE/cached.exit")" = 0 &&
  "$AW_ROOT/.venv/bin/python" -B "$AW_RUN/frozen/audit/appworld_api_doc_reuse_results.py" \
    --data "$AW_ROOT/data" --control "$AW_MATCH/$AW_CASE/commit-page-check-receipt" \
    --treatment "$AW_RUN/$AW_CASE/cached" --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" \
    --out "$AW_AUDIT"
cmp "$AW_AUDIT" "$AW_RUN/$AW_CASE/audit.json"
jq -s 'map(.counts.native_dispatches_after)' "$AW_PRIOR/$AW_CASE/audit.json" "$AW_AUDIT"
```

Run `"$AW_ROOT/.venv/bin/python" -B "$AW_RUN/compare_caches.py"` to audit
the incremental savings against the previous cache replay for all splits.
Add a split name to limit the comparison to one completed split.
Run `"$AW_ROOT/.venv/bin/python" -B "$AW_RUN/compare_action_recovery.py"`
to recompute the combined 9B comparison.
