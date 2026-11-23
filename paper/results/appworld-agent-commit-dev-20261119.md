# AppWorld Dev follow-up: tool receipts before write and completion

All four policies ran on the original AppWorld Dev split of 57 tasks and
19 scenarios. The native evaluator scored all 228 episodes. The actor
used Qwen3.5-27B BF16 without thinking. The previous pagination study
used its own [frozen protocol](../../research/PROTOCOL.md). This follow-up
used Dev for diagnosis and development. Its results are exploratory.

## What changed

The official ReAct prompt demonstrates a task that submits a count. It
also says to omit `answer` for requests that only ask for actions. An
offline Dev diagnostic used a conservative rule on the public task text
to identify action-only requests. Removing an unrequested answer from
the archived terminal state raised ReAct from 17 to 34 full completions,
with byte-identical change logs for all other apps. The same diagnostic
raised generic review and automatic reads with reuse to 40 and 41.
Both reached 11 of 21 cross-app tasks. This replay estimates sensitivity
to the completion argument with the preceding actions held fixed.
Diagnostic scripts, native scores, and state audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-dev-diagnostics-20261119/README.md`)

In the live follow-up all policies share a ReAct prompt with a public
endpoint index, an explicit example of submitting an action-only task,
and a reminder to inspect data before writing parsing logic. ReAct
executes each cell directly. The other policies can hold the first
proposed documented application write and the first proposed completion, once at
each stage when two turns remain after the proposal. Login and logout
are excluded. Each review arm returns control to the same actor, which
can read, revise, or repeat the cell.

- **Review** supplies the pending cell and asks the actor to check source
  records, destination targets, and completion against its observations.
- **Review with counts** adds native request counts by endpoint and status.
- **Review with receipts** also shows full pages whose successor has not
  been observed, across apps, and apps written to without a later successful
  read. A later read is only an observation, and can be unrelated to the write.

The four policies share the original tasks, app state, image, model,
sampling, and the limits of 30 model turns, 1,536 generated tokens per
turn, 800 API attempts per episode, and 200 native requests per cell.
The three review arms replay the guided ReAct prefix up to the same
proposal. The first checkpoint is a write in 33 tasks and completion in
23. One never triggers. Later checkpoints depend on each continuation.
The actor sees public API documentation and its tool observations.
Only separate scoring and analysis use native task labels or answers.
[Runner](../../scripts/benchmark_appworld_agent.py) · [Official development guidance](https://github.com/StonyBrookNLP/appworld#no_entry_sign-agent-development-restrictions)

## Results

TGC counts tasks that pass every native check. SGC counts scenarios where
all three variants pass. The cross-app subset uses the benchmark's
required-app labels. Model and API totals include the shared prefix.

| Policy | TGC | SGC | Cross-app TGC | Cross-app SGC | Model calls | Native API calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Guided ReAct | 32/57 | 8/19 | 11/21 | 2/7 | 689 | 2,722 |
| Review | 32/57 | 7/19 | 12/21 | 2/7 | 790 | 2,833 |
| Review with counts | 32/57 | 8/19 | 11/21 | 2/7 | 788 | 2,629 |
| Review with receipts | 40/57 | 10/19 | 14/21 | 3/7 | 834 | 2,896 |

Review with receipts wins nine tasks and loses one against each review
control. The net change is +14.04 percentage points. The descriptive 95%
interval from 10,000 paired scenario resamples is [0.00, 31.58] points
against either review control. Within the 21 cross-app tasks the receipt
arm wins three and loses one against plain review (+9.52 points,
interval [−9.52, 33.33]), and wins three with zero losses against counts
(+14.29 points, [0.00, 42.86]). Each interval describes variation across
scenarios within this explored Dev split and one seed.

The plain review and count arms stopped after the first page of payment
requests on two cross-app variants and sent no reminders. After reviewing
the receipts, the actor continued to 16 and 19 total requests for the list
and sent seven and 16 reminders, respectively. Native evaluation passed
both tasks. In another cross-app task, both receipt and count arms found
two missing recipients and sent the requested messages. The three
Spotify count variants and the three artist-following variants passed
only with full receipts in this comparison.

Review with receipts used 44 more model calls and 63 more native API
calls than plain review. Prompt and generated token totals were
7,144,579 and 122,778 with receipts, versus 6,572,607 and 111,717 for plain
review, and 6,618,442 and 121,723 with counts. Three receipt episodes ran
out of model turns, compared with two in each review control and one in
guided ReAct. On one cross-app task, plain review completed the required
operation and the receipt arm ran out of turns. No episode hit the API
attempt limit. The full-receipt comparison changes both the pagination
signal and the write/read signal, as well as the input length. It estimates
their combined policy effect under equal ceilings and observed costs.

BlackSwan already reviews omissions before writes and completion and can
probe the environment. Its ReAct uses a different prompt, an FP8
checkpoint, and different context management. The candidate here provides a
runtime summary over the actor's actual requests. The local controls
measure its incremental value in this actor. The external method remains
a relevant comparison for a later evaluation. [BlackSwan, §§3–4 and Appendix B](https://arxiv.org/html/2611.02950v1#S3)

[Audited JSON](appworld-agent-commit-dev-20261119.json) · [Audit script](../analysis/appworld_commit_results.py) · Archived runs and driver snapshots (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/dev-completion-v2`)
