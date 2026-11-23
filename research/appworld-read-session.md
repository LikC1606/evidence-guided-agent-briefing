# Reusing an established app session for reads

Qwen3.5-4B sometimes signs in successfully and omits the token from a later
protected GET. The Guided ReAct Dev archive has 29 such HTTP 401 attempts
in 13 of the 57 tasks on endpoints classified as read-only. The broader
GET count is 36 attempts in 16 tasks, including player state endpoints.
The original example and the public API documents ask the actor to pass the
token.

`--reuse-read-session` keeps the token from a successful login the actor
made for the task's current simulated user. It fills the missing argument
on a public GET that requires a token and is classified as read-only by
the runner. The same app supplies the token. An explicit token takes
precedence, and a login or logout call clears the previous session for
that app. The runtime sends one native request with the original filters
and endpoint. Each proposed read and all later actions count toward the
standard episode budgets.

Compare Guided ReAct with and without this policy on the pinned
Qwen3.5-4B checkpoint. Use every original task in Dev, Test Normal and
Test Challenge. Both arms use the official ReAct example, AppWorld data
0.1.0, native engine 0.1.3.post1, decoding seed 42, temperature 0 with
thinking disabled, 30 actor turns, 1,536 output tokens per turn, 800 API
attempts per episode, and 200 native calls per cell.

The two additional Dev comparisons use the fresh original-example
controls for Qwen3.5-2B and Qwen2.5-7B-Instruct. Those controls include
error feedback, compaction, and session code. The 2B control also uses
native binding for an undefined session variable. Learning a reusable
session is limited to a login made while executing the actor's cell.
[Original-example controls](appworld-small-model-runtime.md#worked-examples)

The treatment replays the archived control replies while the actor input
matches. The audit checks the trajectory through the model's proposal of
the first affected call, including the requests earlier in that cell.
Generation continues live after the observations diverge. Grade all
episodes with the official scorer. Record paired task and scenario
completion, 95% intervals from resampling scenarios, recovered reads and
model and API costs. Use Dev to diagnose the policy and the official test
splits for aggregate estimates.
[Small-model configuration](appworld-small-qwen.md) ·
[Benchmark runner](../scripts/benchmark_appworld_agent.py)

## Dev results

Each row pairs all 57 original tasks. The treatment preserves every task's
native pass flag across the three checkpoints.

| Checkpoint | Tasks passed | Tasks affected | Successful reused reads | API attempts | Input tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | 11/57 → 11/57 | 13 | 30 | 1,528 → 1,339 | 6,987,699 → 6,699,141 |
| Qwen3.5-2B | 0/57 → 0/57 | 1 | 28 | 1,472 → 1,472 | 12,127,504 → 12,148,024 |
| Qwen2.5-7B-Instruct | 2/57 → 2/57 | 6 | 32 | 4,287 → 4,209 | 6,051,906 → 5,780,417 |

The 4B model used 12.4% fewer API attempts and 34 fewer model turns.
The 7B model used 24 fewer model turns. All 28 reused reads on 2B
occurred within one episode. Scenario completion was 1/19 for 4B and
0/19 for the other two checkpoints in both arms.
4B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/qwen3.5-4b/dev/audit.json`) ·
2B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/qwen3.5-2b/dev/audit.json`) ·
7B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/qwen2.5-7b-instruct/dev/audit.json`)

## Full test results for Qwen3.5-4B

The native evaluator scored both arms on all 168 Test Normal and 417 Test
Challenge tasks. The confidence intervals use 10,000 paired bootstrap
samples over scenarios. Wins and losses count tasks that changed their
native pass flag.

| Official split | Task completion | Wins / losses | Task change, pp [95% CI] | Scenario completion | Scenario change, pp [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: |
| Test Normal | 46/168 → 39/168 | 1 / 8 | −4.17 [−8.33, −1.18] | 5/56 → 3/56 | −3.57 [−8.93, 0.00] |
| Test Challenge | 64/417 → 72/417 | 25 / 17 | +1.92 [−1.68, +5.52] | 6/139 → 9/139 | +2.16 [−2.16, +6.47] |

Session reuse affected 59 Normal tasks and 234 Challenge tasks. It supplied
a token to 277 Normal reads and 1,498 Challenge reads. Of those, 246 and
1,379 returned successfully, respectively. Normal API attempts fell from
4,096 to 4,041 while actor turns fell from 2,634 to 2,610. Challenge API
attempts rose from 10,296 to 10,500 while actor turns fell from 8,213 to
7,961. Both turn totals include replayed turns.

The drop on Normal and the uncertain gain on Challenge favor keeping the
policy opt-in. The 2B and 7B comparisons cover Dev only.
Test Normal audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/qwen3.5-4b/test_normal/audit.json`) ·
Test Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/qwen3.5-4b/test_challenge/audit.json`)

## Reproduction

The run archive records the original control directories, serving
settings and frozen driver. The 4B service loaded the pinned BF16
checkpoint with the original serving flags and a new local port.
Frozen launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/run.sh`) ·
Driver and protocol checksums (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-session-20261121.XEL8MVbF/frozen.sha256`)

To recompute a pair offline, set `AW_CONTROL` and `AW_TREATMENT` to
the complete run directories and `AW_REPORT` to a new JSON path.
The auditor checks native grades, request provenance, budgets and the
shared prefix through the first affected request.
[Audit code](../paper/analysis/appworld_session_reuse_results.py)

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_ROOT="$AW_ARCHIVE/egab-appworld-agent-20261119"
AW_RUN="$AW_ARCHIVE/egab-appworld-read-session-20261121.XEL8MVbF"
"$AW_ROOT/.venv/bin/python" paper/analysis/appworld_session_reuse_results.py \
  --data "$AW_ROOT/data" --control "$AW_CONTROL" --treatment "$AW_TREATMENT" \
  --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" --out "$AW_REPORT"
```
