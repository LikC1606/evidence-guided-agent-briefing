# Pagination receipts with action recovery in both arms

The earlier AppWorld comparisons measured completion after a review
that pointed out unchecked successor pages. The actor now also recovers
from unusable model replies. This follow-up measures the effect of
listing successor indices when both agents have that recovery behavior.

Use the complete official AppWorld 0.1.0 splits, with 57 Dev tasks, 168
Test Normal tasks, and 417 Test Challenge tasks. The two checkpoints are
Qwen3.5-4B and Qwen3.5-9B in BF16. Each arm starts the native AppWorld
0.1.3.post1 environment from the original initial state. Use the same
checkpoint, prompt, inference service, seed 42, temperature zero, and
budgets for both arms of each pair. The budget is 30 actor turns, 1,536
output tokens per turn, 800 API attempts per task, and 200 native calls
per cell. The two arms run concurrently with 12 workers each on their
shared service. Disable the response caches so the contrast measures the
effect of the feedback.

Replay both arms from the same archived receipt-recovery run up to and
including the proposal at the first pagination review. Regenerate both
continuations live after the review message. The history control omits
the `unobserved_next_pages` field. Both messages contain the same
pagination instructions, request counts, query scopes, and observed
pages. Episodes without a review keep their recorded actor responses.
Replayed turns are charged at their original model and API cost.

Report task and scenario completion, paired 95% bootstrap intervals
over scenarios, matched review counts, and model and API budgets for
each split and checkpoint. Dev is the split for diagnosis. The test
splits contribute aggregate scores and cost. Verify through the
trajectory ledger that both arms share the same prefix and pending
proposal and that replies after that point are generated live.
The protocol was fixed after the first Dev comparison and before
starting the follow-up test runs.

Frozen runners and launchers (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-matched-page-review-20261121.mzRoms10`) ·
[Previous action-recovery study](appworld-empty-actions.md)

## Matched live results

The comparison adds successor indices to the scope history. Task differences
use 10,000 paired bootstrap samples over scenarios.

| Model | Official split | Tasks passed, history → receipt | Wins / losses | Task change, pp [95% CI] | Scenarios passed | First reviews | API attempts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 18/57 → 21/57 | 4 / 1 | +5.26 [−1.75, +14.04] | 2/19 → 3/19 | 37 | 2,140 → 2,533 |
| Qwen3.5-9B | Dev | 23/57 → 29/57 | 6 / 0 | +10.53 [+3.51, +19.30] | 5/19 → 6/19 | 25 | 2,272 → 3,020 |
| Qwen3.5-4B | Test Normal | 49/168 → 56/168 | 13 / 6 | +4.17 [0.00, +8.93] | 6/56 → 9/56 | 118 | 5,147 → 6,173 |
| Qwen3.5-9B | Test Normal | 80/168 → 89/168 | 10 / 1 | +5.36 [+1.19, +10.12] | 14/56 → 16/56 | 104 | 4,411 → 5,006 |
| Qwen3.5-4B | Test Challenge | 72/417 → 79/417 | 19 / 12 | +1.68 [−0.96, +4.56] | 7/139 → 6/139 | 292 | 13,041 → 14,225 |
| Qwen3.5-9B | Test Challenge | 134/417 → 141/417 | 19 / 12 | +1.68 [−0.48, +4.08] | 26/139 → 25/139 | 293 | 11,778 → 15,042 |

Each checkpoint's Challenge receipt arm gains seven individual tasks and
loses one complete scenario relative to its history arm. Both Challenge
task intervals include zero. The 9B Normal task interval lies above zero.

On Dev, the number of episodes that read an exact listed successor before
the next write or submission rose from 6 to 11 for 4B and from 4 to 6 for
9B. Counting coverage by a different page size on the same query gives
12 to 16 and 4 to 11, respectively. Of the 4B receipt arm's four newly
passing tasks, three had this coverage only with receipts. One of the
six newly passing 9B tasks had coverage only with receipts.

## Replaying the live runs with response reuse

`selective-page-receipts` accepts a completed run that regenerated its
continuation at the first review as a source for strict replay. Add
`--reuse-rejected-writes` to combine the page, detail, and documentation
caches with reuse of a known duplicate write rejection. A write hit
requires a prior successful write to the same target with the same
credential and an unchanged membership state. The runtime preserves
the rejection and charges the attempt against both budgets.
Each episode starts from its official state, reuses actor replies at
matching inputs, and gets a fresh native grade. The audit compares the
trajectory, logical request log, terminal databases, and grade.

| Model | Official split | Tasks passed in both runs | Native dispatches | Saved by duplicate write reuse |
| --- | --- | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 21/57 | 2,532 → 2,370 | 32 |
| Qwen3.5-9B | Dev | 29/57 | 2,896 → 2,609 | 175 |
| Qwen3.5-4B | Test Normal | 56/168 | 6,172 → 5,018 | 10 |
| Qwen3.5-9B | Test Normal | 89/168 | 5,006 → 4,772 | 0 |
| Qwen3.5-4B | Test Challenge | 79/417 | 14,214 → 13,495 | 9 |
| Qwen3.5-9B | Test Challenge | 141/417 | 14,888 → 14,074 | 0 |

Across both models and all three official splits, 1,284 replays matched
the original actor trajectories, logical request logs, final databases
and task pass flags. The two test splits saved 2,921 of 40,280 dispatches
(7.25%). Pages accounted for 1,528 of those savings, details for 1,233,
API documentation for 141 and duplicate write rejections for 19.

One 4B Challenge pair had identical trajectories, requests and database
bytes. Both episodes failed the task, with historical assertion counts
of 5/9 and 7/9. On the same saved state, Python hash seeds 1 and 2
reproduced those two counts. The native grader returned 5/9 for both
saved states with seed 42. The audit retains the original scores and
records the matched regrade. The current runner uses seed 42 for its
grading process.

Frozen replay launcher and costs (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-matched-response-reuse-20261121.UnFbe9i6`) ·
[Write reuse behavior](appworld-batch-write-feedback.md#runtime-reuse-of-proven-duplicate-rejections)

To recompute the paired statistics for a completed split, set `AW_CASE`
to its model and split directory. The audit also checks the shared first
proposal, recorded grades, actor budgets, and live continuation markers.

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_MATCH="$AW_ARCHIVE/egab-appworld-matched-page-review-20261121.mzRoms10"
AW_SOURCE="$AW_ARCHIVE/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
AW_CASE=qwen3.5-9b/test_normal
AW_AUDIT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-matched-review.XXXXXXXX")
"$AW_PY" -B "$AW_MATCH/frozen/audit/appworld_matched_page_review.py" \
  --run "$AW_MATCH/$AW_CASE" --driver "$AW_MATCH/frozen/benchmark_appworld_agent.py" \
  --source-driver "$AW_SOURCE/frozen/benchmark_appworld_agent.py" --out "$AW_AUDIT"
cmp "$AW_AUDIT" "$AW_MATCH/$AW_CASE/paired-audit.json"
```

Verify the response reuse replay for the same model and split from the
saved episodes.

```bash
AW_CACHE="$AW_ARCHIVE/egab-appworld-matched-response-reuse-20261121.UnFbe9i6"
AW_REUSE_AUDIT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-matched-reuse.XXXXXXXX")
"$AW_PY" -B "$AW_CACHE/frozen/audit/appworld_api_doc_reuse_results.py" \
  --data "$AW_ARCHIVE/egab-appworld-agent-20261119/data" \
  --control "$AW_MATCH/$AW_CASE/commit-page-check-receipt" \
  --treatment "$AW_CACHE/$AW_CASE/cached" \
  --driver "$AW_CACHE/frozen/benchmark_appworld_agent.py" --out "$AW_REUSE_AUDIT"
cmp "$AW_REUSE_AUDIT" "$AW_CACHE/$AW_CASE/audit.json"
```
