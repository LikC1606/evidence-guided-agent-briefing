# Checking named data sources in AppWorld

In the complete AppWorld Dev runs for Qwen3.5-4B and Qwen3.5-9B, five
failed episodes used the Spotify catalog in place of the user's
libraries. Other episodes read personal Venmo transactions when the
request named the social feed, or proposed paying someone using
Splitwise activity when the request referred to a phone conversation.
The pagination review can locate additional pages of an observed
query. The source check addresses the choice of query before paging or
writing.

The runtime matches source phrases in the original instruction to names
in the public API documentation. Candidates are authenticated list
reads. It recognizes named collections such as a social feed and
coordinated phrases such as “song and album libraries.” A successful
GET covers that endpoint for the source check. The check operates once
per episode after a successful collection read in the same app with
none of the named sources read, or before the first eligible write or
submission while a named source still lacks a successful read. The
first cell may already propose a read of a missing source. In that
case the runtime leaves that read to the actor. The actor decides which
sources to read and which records support the task.

## Development comparison

Run both variants on all 57 original AppWorld Dev tasks for Qwen3.5-4B
and Qwen3.5-9B. Both retain Guided ReAct, pagination receipts and empty
action recovery, with response caches off. Use the official AppWorld
0.1.0 data and native 0.1.3.post1 environment and evaluator. Both variants
share seed 42, temperature zero, 30 actor turns, 1,536 generated tokens
per turn, 800 API attempts per episode and 200 native calls per cell.

Replay matching actor replies from each model's archived pagination
receipt run until the first source check, including the action proposed
at that turn. Both variants regenerate live after the same check.
`--source-review control` asks for a generic source check after the
competing read or provides the ordinary review message before the
commit. `--source-review receipts` adds the missing collection
endpoints and their public descriptions. Both hold the same proposed
write or submission if the source check fires before it.

Report total task completion and complete scenarios, with paired
intervals using scenario resampling. Also report successful reads of
the indicated sources before the next write or submission, logical API
attempts, physical dispatches, and inference cost. A source read can
improve grounding even if the task still fails the native grade.

Frozen driver and Dev runs (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-named-source-review-20261121.UeNmfUCY`) ·
[Archived pagination receipt controls](appworld-matched-page-review.md)

## Test protocol

Use the frozen Dev runner, both checkpoints, and the same paired
comparison on all 168 Test Normal and all 417 Test Challenge episodes.
Each split uses the previously archived pagination receipt rollout as
the source of the common prefix. Keep the supported source phrases,
eligibility, feedback, prompts, and budgets fixed. The primary outcome
is native task completion for each model and split. Use 10,000 paired
scenario bootstrap samples for the 95% intervals. Report scenario
completion, coverage of missing source reads, and API and model cost.

## Dev results

| Model | Tasks passed | Task change, pp [95% CI] | Scenarios passed | Read a listed source before the next action | Model calls | API attempts | Native dispatches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | 21/57 → 25/57 | +7.02 [0.00, 19.30] | 3/19 → 4/19 | 2/10 → 7/10 | 882 → 900 | 2,650 → 2,973 | 2,649 → 2,972 |
| Qwen3.5-9B | 29/57 → 31/57 | +3.51 [0.00, 10.53] | 6/19 → 6/19 | 1/8 → 6/8 | 851 → 884 | 2,970 → 3,107 | 2,846 → 2,983 |

Both models recovered tasks that asked for rankings across multiple
personal libraries. On 4B, one download task also passed after the
actor read the relevant personal collection. The two Dev intervals
touch zero. The controls clocked the same checkpoints and used fresh
model replies after those points.

4B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-named-source-review-20261121.UeNmfUCY/qwen3.5-4b/dev/audit.json`) ·
9B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-named-source-review-20261121.UeNmfUCY/qwen3.5-9b/dev/audit.json`)

## Full test results

| Model | Official split | Tasks passed | Task change, pp [95% CI] | Scenarios passed | Read a listed source before the next action | Model calls | API attempts | Native dispatches |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Test Normal | 57/168 → 58/168 | +0.60 [0.00, 1.79] | 9/56 → 9/56 | 2/8 → 5/8 | 2,929 → 2,974 | 6,127 → 6,111 | 6,126 → 6,110 |
| Qwen3.5-9B | Test Normal | 89/168 → 90/168 | +0.60 [−1.19, 2.38] | 16/56 → 17/56 | 0/7 → 4/7 | 2,918 → 2,923 | 5,023 → 5,030 | 5,023 → 5,030 |
| Qwen3.5-4B | Test Challenge | 79/417 → 79/417 | 0.00 [0.00, 0.00] | 6/139 → 6/139 | 0/2 → 0/2 | 8,739 → 8,742 | 14,218 → 14,220 | 14,207 → 14,209 |
| Qwen3.5-9B | Test Challenge | 141/417 → 143/417 | +0.48 [0.00, 1.44] | 25/139 → 25/139 | 0/3 → 2/3 | 9,199 → 9,210 | 15,042 → 15,054 | 14,888 → 14,900 |

The policy reached 20 of the 1,170 held-out model and task combinations.
Reads of listed sources before action rose from 2 to 11 in those 20
cases. The task gain is small and all four intervals include zero.
The source review remains opt-in.

The source review also runs with `--mode selective-page-receipts` and
`--reuse-rejected-writes`. On 1,284 strict replays across both models
and all official splits, the response caches preserved actor
trajectories, logical request logs, final databases and native grades.
On the held-out splits, they reduced native dispatches from 40,249 to
37,305 (7.31%) with the same logical API attempts.

| Model | Test Normal dispatches | Test Challenge dispatches |
| --- | ---: | ---: |
| Qwen3.5-4B | 6,110 → 4,944 | 14,209 → 13,490 |
| Qwen3.5-9B | 5,030 → 4,785 | 14,900 → 14,086 |

All paired and cache audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-named-source-review-20261121.UeNmfUCY`) ·
Frozen cache runner and evidence (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-source-review-reuse-20261121.ujXoM9Jt`)

## Recompute a full split

The audit reconstructs the first source check from the public
instruction, API documentation and tool receipts. It verifies the
shared prefix and live continuations, checks the native grades, and
reconciles logical attempts against requests dispatched by AppWorld.

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_RUN="$AW_ARCHIVE/egab-appworld-named-source-review-20261121.UeNmfUCY"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
AW_CASE="$AW_RUN/qwen3.5-9b/dev"
AW_AUDIT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-source-audit.XXXXXXXX")
"$AW_PY" -B "$AW_RUN/frozen/audit/appworld_source_review_results.py" \
  --control "$AW_CASE/control" --receipts "$AW_CASE/receipts" \
  --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" --out "$AW_AUDIT"
cmp "$AW_AUDIT" "$AW_CASE/audit.json"
```
