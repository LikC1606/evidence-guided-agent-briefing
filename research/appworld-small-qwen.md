# AppWorld pagination receipts with small Qwen models

Protocol fixed on 2026-11-20 as an extension of the
[matched pagination comparison](appworld-pagination-prompt.md).
Test how the same actor policy and pagination feedback behave with
Qwen3.5-2B, Qwen3.5-4B, and Qwen3.5-9B. Use the archived Qwen3.5-27B
as the same-generation reference. Qwen3-8B provides a previous-generation
comparison with a similar parameter count to Qwen3.5-9B.

| Checkpoint | Hugging Face revision |
| --- | --- |
| Qwen/Qwen3.5-2B | `15852e8c16360a2fea060d615a32b45270f8a8fc` |
| Qwen/Qwen3.5-4B | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Qwen/Qwen3.5-9B | `c202236235762e1c871ad0ccb60c8ee5ba337b9a` |
| Qwen/Qwen3-8B | `b968826d9c46dd6066d109eabc6255188de91218` |

For each checkpoint, generate a new Guided ReAct trajectory for every
task on the official Dev (57), Test Normal (168), and Test Challenge
(417) splits. Replay that checkpoint's guided execution to the same
first qualifying proposal in `commit-page-check`, `commit-page-check-history`,
and `commit-page-check-receipt`. Each matched comparison uses the same
model, initial state, trigger, instruction, and episode budget. The
history arm shows the observed scopes and page positions. The full receipt
also shows the unchecked successor indices.

Use AppWorld data 0.1.0 and the native AppWorld 0.1.3.post1 engine, the
frozen Qwen instruction and page-history runners, and the official ReAct
prompt with the same guided additions as the prior comparison. Serve
the released weights in BF16 on H200 with vLLM 0.25.0, a 32,768-token
context, eager execution, and prefix caching. Use temperature 0, seed
42, thinking disabled, 30 model turns, a 1,536-token output limit, 800
episode API attempts, and 200 native calls per cell. Use 24 runner
workers and keep the serving configuration fixed within each model.

Report whole-split task and scenario goal completion, paired wins and
losses and 95% scenario bootstrap intervals, cross-application completion,
and model tokens, calls and API attempts. Use the two primary contrasts
of full receipt versus instruction and versus query history. Report the
number of episodes that reached the shared review checkpoint per model,
including zero effects and any regressions. Inspect follow-up page reads
only on Dev. Test Normal and Challenge are used for aggregate evaluation.
These are single-seed checkpoint comparisons with generation, tuning,
and service scheduling as potential sources of between-model differences.
