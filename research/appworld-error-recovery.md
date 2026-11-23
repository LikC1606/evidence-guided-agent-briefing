# Repeated execution failures in the AppWorld Agent

Qwen3.5-2B repeated the same cell and error on 930 of the 954 turns after
a recovery hint. Each new failure also added another copy of the code and
traceback to the model context. Qwen2.5-7B-Instruct repeated 227 of 279.

`--recover-repeated-errors` adds guidance after two consecutive executions
of the same Python cell fail with the same error. `--compact-repeated-errors`
keeps only the latest pair in the model history when the two executions have
the same output, failed API receipts, and feedback. It reports how many times
the cell failed in succession. A successful API call in either turn keeps
both pairs, including successful writes before a Python error. Every code
cell still runs and appears in the trace. The actor and replay use the same
history reconstruction.

The Dev comparison covers all 57 official AppWorld tasks in each arm. Use
data release 0.1.0 and native engine 0.1.3.post1. Both models use BF16,
temperature 0, seed 42, a 32,768-token context, 30 actor turns, 1,536 output
tokens per turn, 800 API attempts per episode and 200 per cell. Keep the
Guided ReAct task and prompt fixed. Replay the hint-only run through the first
compacted failure, then continue using the same model checkpoint and serving
settings. The comparison used a separate H200 for both replicas so the
existing prompt experiment could finish independently.

There are two earlier controls. The first adds hints to the archived Guided
ReAct arm and replays through the first hinted failure. The second runs both
arms from scratch. `--repair-react-example` corrects the official example's
password selection and assigns the token it later uses. Both fresh arms run
without the separate hint and compaction options.

## Dev results

Each arm has 57 native task grades and 19 scenarios. The checks matched
both replay arms through their first intervention. A task without an
intervention kept its archived tool trajectory and native grade.

| Intervention | Model | Tasks passed | Identical failed turns | Unsubmitted at 30 turns | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Add a hint | Qwen3.5-2B | 0 → 0 | 1,120 → 991 | 56 → 56 | 951 → 1,058 |
| Add a hint | Qwen2.5-7B-Instruct | 4 → 5 | 443 → 296 | 25 → 19 | 2,679 → 2,949 |
| Compact failures with hints enabled | Qwen3.5-2B | 0 → 0 | 991 → 682 | 56 → 55 | 1,058 → 1,023 |
| Compact failures with hints enabled | Qwen2.5-7B-Instruct | 5 → 5 | 296 → 237 | 19 → 20 | 2,949 → 2,835 |
| Correct the example | Qwen3.5-2B | 0 → 0 | 954 → 895 | 55 → 55 | 1,021 → 985 |
| Correct the example | Qwen2.5-7B-Instruct | 3 → 2 | 307 → 404 | 19 → 23 | 3,139 → 2,470 |

Compaction preserves every task's success flag on both models. Across all
57 tasks, 2B input tokens fall from 16,506,431 to 13,971,355 (15.4%) and
generated tokens rise from 239,987 to 302,426. For 7B, input tokens fall from
8,678,087 to 8,548,207 (1.5%) and generated tokens rise from 267,192 to
294,712. There are 37 matched first compactions on 2B and 14 on 7B. On the
turn after that checkpoint, the counts of tasks with changed code are
17 → 22 and 11 → 13, respectively. No arm completes all tasks in a scenario.

The comparison evaluates the combined policy of removing duplicate failure
messages and reporting the failure count. It uses one seed per model on Dev.
In the 2B hint arm, 21 tasks end with an undefined authentication variable and
16 end with a protected endpoint's 401 response without a successful login
to that app. These failures remain a target for a separate capability test.

2B compaction audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-error-compaction-20261121.r0304sLL/qwen3.5-2b/compaction-audit.json`) ·
7B compaction audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-error-compaction-20261121.r0304sLL/qwen2.5-7b-instruct/compaction-audit.json`)

## Session recovery

After the first authentication failure associated with an app, the runner
can offer the documented login sequence as Python code or as a one line
tool call. The actor decides whether to run it. Both policies replay the same
compacted control through the first eligible failure. The counts of successful
protected calls refer to the first affected app and include only calls after
that failure. Each arm includes all 57 official Dev tasks.

| Model | Login feedback | Tasks passed | Tasks with a protected app call after the failure | Input tokens | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Compaction alone | 0 | 2/46 | 13,971,355 | 1,023 |
| Qwen3.5-2B | Code | 0 | 15/46 | 11,258,857 | 986 |
| Qwen3.5-2B | Tool | 0 | 30/46 | 11,531,926 | 2,544 |
| Qwen2.5-7B-Instruct | Compaction alone | 5 | 19/38 | 8,548,207 | 2,835 |
| Qwen2.5-7B-Instruct | Code | 5 | 35/38 | 5,541,673 | 2,700 |
| Qwen2.5-7B-Instruct | Tool | 4 | 11/38 | 8,962,509 | 3,232 |

The 7B code arm has one paired win and one loss against compaction. Its
input tokens fall by 35.2%, model calls by 32.1% and API attempts by 4.8%.
All arms have zero full scenarios. The audits verify the native grade and
shared first failure in each comparison. Frozen runner, launch script and six paired audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-session-recovery-20261121.0EWM3rm7`)

## Reproduce the compaction comparison

With the native benchmark paths and model server from the main reproduction
guide, `AW_HINT` is a complete `--mode react --guided --recover-repeated-errors`
Dev run for the same checkpoint. Run from the project root.

```bash
"$AW_PY" scripts/benchmark_appworld_agent.py \
  --root "$AW_ROOT" --prompt "$AW_PROMPT" --image "$AW_IMAGE" \
  --api-base "$AW_API" --model "$AW_MODEL" --jobs 24 --seed 42 \
  --split dev --mode react --guided --steps 30 --apis 800 --step-apis 200 \
  --output-tokens 1536 --recover-repeated-errors --compact-repeated-errors \
  --model-replay "$AW_HINT" --out "$AW_COMPACT"
"$AW_PY" paper/analysis/appworld_error_recovery_results.py \
  --data "$AW_ROOT/data" --control "$AW_HINT" --treatment "$AW_COMPACT" \
  --out "$AW_COMPACT/audit.json"
```

[Main reproduction guide](../paper/acl-appworld/REPRODUCE.md) ·
[Runner](../scripts/benchmark_appworld_agent.py) ·
[Audit script](../paper/analysis/appworld_error_recovery_results.py) ·
Hint and example run archive (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-error-recovery-20261121.Aj12inlP`) ·
Compaction run archive (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-error-compaction-20261121.r0304sLL`)
