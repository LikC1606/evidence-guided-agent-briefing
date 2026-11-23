# EGAB cross-app agent evaluation

Status: frozen for the first held-out AppWorld comparison, 2026-11-19.
This comparison measures a specific pagination intervention and its cost.

An episode starts from the original task instruction and initial state.
The actor chooses successive tool actions using the public observations
from that episode and decides when to call the native completion API.
The scorer evaluates the recorded terminal state independently. Only its
task-level success flag determines goal completion. The completion API
signals termination and is tracked separately.

Use AppWorld data release 0.1.0 and the native environment and scorer.
Use all 57 official dev tasks to develop the harness and diagnose
failure modes. The final comparison uses every task in Test Normal
(168) and Test Challenge (417), each starting with a fresh world.
Keep the official task, tools, initial state, and terminal tests.
Only the scorer loads task ground truth. The actor sees the original
public API documents and tool observations. See the
[AppWorld paper](https://aclanthology.org/2024.acl-long.850/) and
[official evaluation instructions](https://github.com/StonyBrookNLP/appworld#-evaluating-experiments).

Start with the official ReAct code prompt and native Python execution.
Match backbone, sampling, API and model-call ceilings, and context
management between variants. Compare the proposed policy to the ReAct
reference and a strong control that uses the same feedback and budget.
Report native task and scenario goal completion per split, paired
differences with scenario-level uncertainty, and model calls, tokens,
API calls, and elapsed time. A scenario is complete only if all its
instances pass the native evaluator. A normally terminated failure
stays in the denominator. Report infrastructure errors separately and
resolve them before claiming full coverage.

The development and held-out runs use the same local Qwen3.5-27B BF16
checkpoint with thinking disabled, temperature 0, seed 42, at most 30
model turns and 1,536 generated tokens per turn. The harness keeps the
initial official ReAct prompt and trims recent history at 42,000
characters. Every policy has a budget of 800 API attempts per episode and
AppWorld's limit of 200 native API calls per executed cell.

The first eligible decision is a proposed write or final submission in a
collection request with a full observed page and an unchecked successor.
An ordinary write considers receipts from its destination app. Final
submission considers all apps. Each policy starts in the same original
state and replays the ReAct cells up to that decision. Replaying saves
physical model calls while retaining their cost in the episode budget.
The comparison runs five policies on both complete test splits:

1. ReAct executes the proposed cell directly.
2. Generic review sees the pending cell and receipts and can acquire
   additional evidence.
3. Targeted review receives the same evidence and highlights the unchecked
   pages. The model makes any additional reads.
4. Automatic reads add up to eight native GETs for the unchecked
   successors and expose the rows in the Python session.
5. Automatic reads with reuse also serve a matching actor GET from that
   response once, before the next non-GET request. This arm uses the same
   model message as automatic reads. The repeated actor request still
   counts against the episode's API attempt limit.

The primary comparison is automatic reads with reuse against generic
review, measured by the paired change in task goal completion separately
on each split. Targeted review controls for the identified evidence gap.
Automatic reads with reuse versus automatic reads tests the contribution of
transparent reuse. Include all official tasks in each comparison. Also
report trigger counts, the number of native follow-up reads and cache hits,
and API attempts and native dispatches separately. Use a paired bootstrap
that resamples scenarios for descriptive 95% intervals.

Record the driver, prompt, split, and environment versions before running
the held-out comparison. The development results inform this protocol.
Earlier SQL review results and collaboration studies retain their own
protocols.

The later [next-read study](appworld-next-read.md) uses a separate frozen
comparison with Qwen3.5-4B, the same AppWorld splits, and a budget of one
additional read at a shared checkpoint.
