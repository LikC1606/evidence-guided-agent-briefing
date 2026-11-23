# Feedback after a partially successful batch

In the complete Qwen3.5-27B pagination comparison on AppWorld Dev, the
receipt arm made 433 more API attempts than the instruction arm. Of
those, 132 were additional rejections of requests to like a Spotify song.
They repeated writes that had already returned success for the same
account and song. In two episodes the actor compared actual success
responses with a different success string, then retried the batch.

The runner observes the native HTTP result before AppWorld raises an
exception. The feedback triggers on the first cell per documented write
endpoint that receives both successes and rejections. It applies to
interrupted cells and to cells where the actor caught the exceptions.
Both variants tell the actor to distinguish completed targets from the
remaining targets. The receipt variant also shows status codes, native
messages and their counts. The actor chooses what to do next.

## Development comparison

For each model, use the completed pagination receipt policy as the
control. Run the feedback and receipt variants on all 57 original Dev
tasks with the same actor, task state, reference, budgets and native
evaluator. Replay the archived model responses while the actual inputs
match. At the first feedback, require the same executed cell, native
results and tool output in both variants, and generate new actor
responses. Count every model turn and API attempt. Report task and
scenario completion, paired changes, feedback coverage, and native
attempts before and after the first feedback. Measure repeat requests
where the logs can establish exact target and credential equality.

Use the complete Dev results to decide whether to recommend either
variant for regular use. Error analysis follows AppWorld's official
[split rules](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/README.md#-agent-development-restrictions).

## Follow-up with per-target outcomes

In the first comparison, Qwen with receipts finished one batch early
after AppWorld rejected a target that already had the desired state.
The count described the requests that ran. It gave no record of which
targets the cell had reached before the interruption.

The follow-up uses the same trigger and receipt. It flags an interrupted
cell and gives the actor a read-only function to retrieve write outcomes
for the same API and credential in that episode. Each outcome includes
the original arguments other than the credential, the native status and
the message. The actor can compare those arguments with its planned
targets and finish the remaining work. Each recorded outcome describes
the response at the time of the call.

Repeat the complete 57-task development comparison for each model
against the same archived control. Include the original instruction and
receipt results when reporting the trade-off between completion and
cost. Check whether the early submission recurs and whether the
other task outcomes change.

## Runtime reuse of proven duplicate rejections

Use the pinned AppWorld 0.1.3.post1 handlers for liking a Spotify song,
marking a song downloaded, and liking a Venmo transaction. Each handler
rejects an identical request if the target is already in the requested
state. Once the original handler has returned the documented success
response, the runtime can preserve the native duplicate rejection on a
matching later call without executing the handler again. Matching uses
the public endpoint, canonical target path, and the same access token.
A request that could invalidate that state clears the confirmations.
The actor receives the original HTTP rejection and both native attempt
limits still apply.

Use strict replay of the complete archived Qwen and Gemma pagination
receipt arms for Dev. Require identical actor observations, requests,
native logical request logs, token counts, and native grade assertions
for every task. Report logical attempts and actual native dispatches
separately. Once equivalence holds on Dev, apply that fixed policy to
both original official test splits and report aggregate equivalence and
cost. Generate no new model responses for this comparison.

## Results

The original instruction and receipt arms share the execution before
the first checkpoint. This includes every call in episodes that never
reach a checkpoint. The analysis verifies 228 native request logs and
counts calls after that checkpoint, including any later reviews.

| Model | Shared prefix | Attempts after checkpoint | Successful reads | Successful writes | Repeated confirmed like rejections | Remaining attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-27B | 2,361 | 495 → 928 | 124 → 285 | 221 → 375 | 59 → 191 | 91 → 77 |
| Gemma 4 31B IT | 3,871 | 89 → 158 | 25 → 89 | 32 → 38 | 0 → 0 | 32 → 31 |

Reads are successful documented GETs that leave app state unchanged.
Writes are successful documented application mutations by HTTP verb.
The remaining attempts include authentication, supervisor and
documentation calls, stateful GETs and unconfirmed calls other than
repeated likes. The native logs establish the earlier success and the
same credential and arguments for those repeated calls.

After the first checkpoint and before their next write or submission,
Qwen with instruction and with receipts read 3 and 26 of the exact
listed successors. Of the 26 reads, 25 returned rows. Gemma read 1 and
3 exact successors, all nonempty. These figures count each displayed
page once at the first checkpoint. They describe follow-up on the
listed scope and page size. For Gemma, one episode added 65 successful
song search pages and six subsequent queue writes. It switched from a
pass to a failure. The [search scope comparison](appworld-search-scope-review.md)
tests a way to check search relevance before gathering more pages.

[Qwen cost audit](../paper/results/appworld-dev-pagination-cost-qwen-20261120.json) ·
[Gemma cost audit](../paper/results/appworld-dev-pagination-cost-gemma-20261120.json)

| Model | Feedback after mixed write outcomes | Tasks passed | Model calls | API attempts |
| --- | --- | ---: | ---: | ---: |
| Qwen3.5-27B | Control | 44/57 | 782 | 3,289 |
| Qwen3.5-27B | Instruction | 44/57 | 777 | 3,272 |
| Qwen3.5-27B | Instruction and counts | 43/57 | 776 | 3,055 |
| Qwen3.5-27B | Instruction, counts, and per-target history | 44/57 | 780 | 3,383 |
| Gemma 4 31B IT | Control | 45/57 | 542 | 4,029 |
| Gemma 4 31B IT | Instruction | 45/57 | 543 | 4,027 |
| Gemma 4 31B IT | Instruction and counts | 45/57 | 543 | 4,027 |
| Gemma 4 31B IT | Instruction, counts, and per-target history | 45/57 | 546 | 4,026 |

The feedback variants shared a first trigger on 3 Qwen and 4 Gemma
tasks. Qwen repeated confirmed likes 191 times in the control and 33
times with counts. With counts, it submitted after completing only
part of a batch in one task. Per-target history recovered that task at
higher total API cost. The feedback variants remain opt-in.
Paired Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/batch-write-progress-dev.UMqKHZdT/audit.json`)

| Model | Official split | Tasks passed in both runs | Native dispatches, before → after |
| --- | --- | ---: | ---: |
| Qwen3.5-27B | Dev | 44/57 | 3,289 → 3,063 |
| Gemma 4 31B IT | Dev | 45/57 | 4,027 → 3,917 |
| Qwen3.5-27B | Test Normal | 128/168 | 5,057 → 5,057 |
| Gemma 4 31B IT | Test Normal | 107/168 | 5,574 → 5,574 |
| Qwen3.5-27B | Test Challenge | 226/417 | 14,707 → 14,699 |
| Gemma 4 31B IT | Test Challenge | 196/417 | 18,208 → 18,208 |

The fixed actor replays match final database bytes, task pass flags,
observations, request logs and model usage across all 1,284 episodes.
In two Challenge episodes with zero reuse, the historical and replay
sub-assertion totals differ. Paired native grading of those identical
final states gives equal scores under the same grader environment.
The optimization avoids 336 dispatches on Dev and 8 across the two
models' held-out splits. The held-out dispatch reduction is 0.02%.
This makes it an optional runtime optimization for repeated batches.
[Aggregate evidence](../paper/results/appworld-write-reuse-20261120.json) ·
Native behavior check (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/duplicate-write-replay.ktziKZPO/native-smoke.SFWUNrjb/smoke.json`)

A live Qwen run through `--mode selective-pages` used one reused
rejection. Reexecuting the same cells with reuse disabled produced
the same observations, final database and score of four out of five
native assertions. Both made 62 logical attempts. Actual dispatches
fell from 62 to 61. Live run and paired check (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/write-reuse-live.yvnMO5V3/paired-audit.json`)

## Run and reproduce

To reproduce the attempt decomposition, point at either model's complete
Dev comparison and pass its frozen pagination driver:

```sh
"$AW_PY" paper/analysis/appworld_cross_model_results.py \
  --data "$AW_ROOT/data" --run "$AW_MATCHED_DEV" --driver "$AW_PAGINATION_DRIVER" \
  --pagination-instruction --dev-api-costs --out "$AW_COST_AUDIT"
```

For a live Dev comparison, use `--batch-write-feedback instruction`,
`receipts`, or `progress` with the matching pagination receipt control
as `--model-replay`. The frozen campaign scripts load the model, prompt
and reference from the archived control manifest.
Instruction and counts run (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/batch-write-feedback-dev.BY9jKuBa/run.sh`) ·
Per-target history run (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/batch-write-progress-dev.UMqKHZdT/run.sh`)

Enable `--reuse-rejected-writes` on the AppWorld 0.1.3.post1 runner to
reuse known duplicate rejections. The flag can also be used with
`--mode selective-pages`. Individual duplicate attempts still appear
in the request log and consume budget. The summaries include both
`native_dispatches` and `reused_write_rejections`.

With a complete archived pagination receipt arm at
`$AW_RECEIPT_CONTROL`, rerun the fixed actor comparison:

```sh
"$AW_PY" paper/analysis/appworld_agent_replay.py \
  --driver scripts/benchmark_appworld_agent.py \
  --rejected-writes "$AW_RECEIPT_CONTROL" --out "$AW_REPLAY"
```

The six-run archive includes its frozen driver and replay script.
Recompute the aggregate and compare grades for any historical assertion
discrepancies with the pinned AppWorld scoring Python:

```sh
"$AW_PY" paper/analysis/appworld_write_reuse_results.py \
  --run "$AW_REUSE_ARCHIVE" --data "$AW_ROOT/data" --out "$AW_AGGREGATE"
```

Frozen write reuse run (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/duplicate-write-replay.ktziKZPO`) ·
[Batch feedback audit script](../paper/analysis/appworld_batch_write_feedback_results.py)
