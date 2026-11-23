# Bounded reasoning after an AppWorld review

The AppWorld Agent can put a proposed write or submission on hold when
the request history shows an unread successor page. Its next action
can use the same Qwen checkpoint in thinking mode. The runtime enables
this once per hold and sets a budget of 512 reasoning tokens within
the ordinary 1,536 output token limit. The next turn then returns to
direct generation. The actor receives the same review text in both
variants. AppWorld grades the resulting state.

In Dev, some proposed writes retained fixed lists of targets copied
from partial collections. The review identifies unread pages, but
changing the action can also require recognizing which collection
matters, gathering its evidence, and recomputing the target list.
This experiment measures whether using the model's reasoning mode
on the action following a review improves that decision.

## Full Dev comparison

Use all 57 original Dev tasks, Qwen3.5-4B and Qwen3.5-9B, official
AppWorld data 0.1.0, and the native 0.1.3.post1 environment and
evaluator. Both variants start with the existing pagination receipt
policy and empty action recovery. They replay the same archived
action recovery episode through its first pagination review, then use
live inference for both continuations. Episodes with no review retain
their original replies. The continuation uses the same inference
service for both variants. Enable the vLLM `qwen3` reasoning parser so
the API returns the executable reply separately from thinking.

Both variants use seed 42, temperature zero, 30 actor turns, 1,536
output tokens per turn, 800 API attempts per episode and 200 native
calls per cell. Keep the normal pagination gate, review content,
context trimming and execution rules. The control generates directly
after the hold and the treatment sets `--review-thinking-budget 512`.
The spent reasoning tokens count within each model call's output cap.

Report paired official task and scenario completion, 95% intervals
from 10,000 paired scenario resamples, the number of actions after a
hold, those containing a complete Python cell, and the cost in model
calls, tokens, logical attempts and native dispatches.

## Full test replication

Run both variants on all 168 Test Normal and 417 Test Challenge tasks
for each checkpoint. Freeze the 512-token budget, the inference
services, and the review policy used on Dev. Compare the continuations
on task and scenario completion and cost using both official splits.
4B tests whether the cost change in Dev carries across splits. The 9B
comparison also tests whether the Dev completion increase replicates.

Frozen launch and serving records (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reasoning-20261121.KUnbyRQE`) ·
[Qwen3.5 model card](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/README.md) ·
[vLLM 0.25.0 thinking budget documentation](https://docs.vllm.ai/en/v0.25.0/features/reasoning_outputs/#thinking-budget-control)

## Audited results

The arrows compare direct generation with bounded reasoning after the
same review. The 95% intervals resample the official scenarios.

| Checkpoint | Official split | Tasks passed | Task change, pp [95% CI] | Wins / losses | Scenarios passed | Native dispatches | Model turns |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 24/57 → 24/57 | 0.00 [−5.26, 5.26] | 3 / 3 | 5/19 → 5/19 | 2,631 → 2,251 | 883 → 911 |
| Qwen3.5-9B | Dev | 27/57 → 30/57 | +5.26 [−1.75, 12.28] | 5 / 2 | 5/19 → 7/19 | 3,151 → 2,841 | 851 → 875 |
| Qwen3.5-4B | Test Normal | 60/168 → 61/168 | +0.60 [−3.57, 5.36] | 8 / 7 | 12/56 → 10/56 | 5,472 → 5,138 | 2,905 → 2,967 |
| Qwen3.5-9B | Test Normal | 88/168 → 90/168 | +1.19 [−2.38, 4.76] | 8 / 6 | 16/56 → 16/56 | 4,919 → 4,972 | 2,922 → 2,996 |
| Qwen3.5-4B | Test Challenge | 80/417 → 82/417 | +0.48 [−1.92, 2.88] | 15 / 13 | 9/139 → 8/139 | 13,946 → 13,798 | 8,803 → 9,159 |
| Qwen3.5-9B | Test Challenge | 138/417 → 141/417 | +0.72 [−1.92, 3.36] | 17 / 14 | 25/139 → 24/139 | 14,459 → 13,980 | 9,200 → 9,285 |

All four test task intervals include zero. On Test Normal, 4B used
6.10% fewer native dispatches and 4.79% more completion tokens. 9B used
1.08% more native dispatches and 7.14% more completion tokens. On Test
Challenge, native dispatches fell by 1.06% for 4B and 3.31% for 9B.
Completion tokens rose by 9.92% and 7.41%, respectively. The treatment
remains optional.

The 9B Challenge control had three inference timeouts. The continuation
replayed each saved prefix before resuming live generation. The audit
verified that completed episodes retained their original scores and
that all 834 native grades were present for each model.
4B Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reasoning-20261121.KUnbyRQE/qwen3.5-4b/test_challenge/audit.json`) ·
9B Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reasoning-20261121.KUnbyRQE/qwen3.5-9b/test_challenge/audit.json`)

## Recompute a pair

The audit reads every official grade and verifies the shared execution
through the first pagination review. It also checks that both actors
generated fresh replies after the fork and that the configured thinking
budget appears only on the turn following a hold.

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_RUN="$AW_ARCHIVE/egab-appworld-review-reasoning-20261121.KUnbyRQE"
AW_SOURCE="$AW_ARCHIVE/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
AW_CASE="$AW_RUN/qwen3.5-9b/test_normal"
AW_AUDIT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-reasoning-audit.XXXXXXXX")
(cd "$AW_RUN" && sha256sum -c frozen.sha256 && sha256sum -c study.sha256)
test "$(cat "$AW_CASE/control.exit")" = 0 &&
  test "$(cat "$AW_CASE/reasoning.exit")" = 0 &&
  "$AW_PY" -B "$AW_RUN/frozen/audit/appworld_review_reasoning_results.py" \
    --run "$AW_CASE" --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" \
    --source-driver "$AW_SOURCE/frozen/benchmark_appworld_agent.py" --out "$AW_AUDIT"
cmp "$AW_AUDIT" "$AW_CASE/audit.json"
```

For the recovered 9B Challenge pair, use the audit shipped in
`timeout-recovery` and point it at the recovered control. The script
checks the original results and the resumed prefixes.

```bash
AW_CASE="$AW_RUN/qwen3.5-9b/test_challenge"
test "$(cat "$AW_CASE/finish.exit")" = 0 &&
  PYTHONPATH="$AW_RUN/frozen/audit" "$AW_PY" -B \
    "$AW_RUN/timeout-recovery/appworld_review_reasoning_results.py" \
    --run "$AW_CASE" --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" \
    --source-driver "$AW_SOURCE/frozen/benchmark_appworld_agent.py" \
    --recovered-control "$AW_CASE/control-recovered" --out "$AW_AUDIT"
cmp "$AW_AUDIT" "$AW_CASE/audit.json"
```
