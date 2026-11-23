# Recovering from an empty AppWorld action

In a complete Dev run, one episode produced 19 consecutive replies
without a complete Python cell and ended at the 30-turn limit. The runner
fed each reply back to the model with an empty execution result.

`--repair-empty-action` skips execution when a reply contains no complete
nonempty Python cell. It keeps the last successful interaction in the
prompt and asks the actor to start the next response with a short, fenced
Python cell. The reminder lasts until the actor returns a cell. Every
generation, including an unusable reply, counts toward the turn budget.

The live comparison uses `--mode selective-pages --repair-empty-action`
with the archived merged-pagination run as the source of matching model
replies. An earlier audit established that enabling the response cache
reproduces those trajectories and their grades across all three splits.
After the first empty action, the treatment generates live replies with
the same Qwen3.5-27B checkpoint and turn, token, and API budgets. It starts
from the official initial state and uses the native scorer. The actor
only sees the original instruction, API docs and its own observations.

Use all 57 official Dev tasks, 168 Test Normal tasks, and 417 Test
Challenge tasks. Check that each treatment episode matches the archived
trajectory through the first unusable reply, or through completion if
every reply contains code. Report task and scenario completion, empty
actions, recoveries to an executable next cell, and model and API costs.
Report test results in aggregate. Report the cost of all model turns,
including matched replay, separately from the live calls used to run the
experiment.

## Results

| Official split | Tasks completed in either arm | Empty actions before and after | Model turns before and after | API attempts before and after |
| --- | ---: | ---: | ---: | ---: |
| Dev | 42/57 | 19 → 6 | 773 → 771 | 3,015 → 3,023 |
| Test Normal | 130/168 | 3 → 1 | 2,411 → 2,403 | 4,983 → 4,932 |
| Test Challenge | 228/417 | 10 → 3 | 8,055 → 8,046 | 15,947 → 15,947 |

All episodes containing an empty reply returned to proposing Python
cells under recovery. This occurred in one Dev, one Normal and three
Challenge episodes. The original Dev stall ended after 19 consecutive
unusable replies. With recovery it executed additional cells and still
failed the task. Every task kept its original success flag. On both test
splits together, the recovery policy used 17 fewer model turns, 14,373
fewer generated tokens and 51 fewer API attempts.

Recovery is enabled by default in `selective-pages`. Use
`--no-repair-empty-action` for the original pagination and cache policy.

[Audit script](../paper/analysis/appworld_action_recovery.py) ·
[AppWorld run instructions](appworld-selective-pages.md) ·
Run archive and per-split audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-recovery-20261120`)

## Small Qwen models with pagination receipts

On official Dev, Qwen3.5-4B and Qwen3.5-9B produced 24 and 121 empty
actions in the existing pagination receipt arm. Five 9B episodes
exhausted the turn limit after at least 14 consecutive empty actions.
Add `--repair-empty-action` to `--mode commit-page-check-receipt` to
recover while keeping the same page gap review policy. This works when
the unusable reply came from the Guided ReAct prefix or from a later
receipt review. The unusable reply consumes its model turn and tokens.

Replay the original receipt run through the first unusable reply and
generate live from the next turn for triggered episodes. Keep the
original AppWorld data and native scorer, checkpoint, seed, prompt,
30 model turns, 1,536 output tokens per turn, 800 API attempts and
200 per-cell native calls. Each original task contributes one paired
grade. Report 95% intervals from 10,000 paired scenario resamples.

| Checkpoint | Official Dev, 57 tasks | Empty actions | Triggered episodes returning to code |
| --- | ---: | ---: | ---: |
| Qwen3.5-4B | 22 → 23 | 24 → 6 | 4/4 |
| Qwen3.5-9B | 26 → 28 | 121 → 12 | 9/9 |

A Dev ablation prefills the start of the Python fence during the
recovery turn. It also passed 23/57 and 28/57 on 4B and 9B, respectively.
The complete test splits use the ordinary recovery instruction.
4B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2/qwen3.5-4b/dev/audit.json`) ·
9B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2/qwen3.5-9b/dev/audit.json`) ·
Prefill ablation (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-code-prefill-20261121.AaM6H8jf`)

For 9B, the regenerated control also uses the original replies through
the first unusable reply and starts live generation from the next turn
on the same model service. It keeps the original behavior for empty
actions. This comparison tests the effect of the recovery intervention
with both continuations generated live.
Treatment launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2/run.sh`) ·
Regenerated control launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-live-control-20261121.FceFL4Po/run.sh`) ·
[Complete results and reproduction commands](appworld-action-recovery-handoff.md)
