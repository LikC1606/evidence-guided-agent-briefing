# Evidence-guided feedback for interactive agents

The research question is whether feedback grounded in tool evidence
helps the same agent complete more tasks across different types of work.
The agent sees a task, invokes tools, and decides the next action after
seeing the outcome. The feedback surfaces a concrete fact with its source
when the agent can use it to check or revise that action. The native
evaluator scores task completion from the resulting trajectory.
[Research decision](decisions/0011-evidence-guided-agent-feedback.md)

EGAB advises the host. A fresh discrepancy or an inconclusive check can add one short, cited fact to the ordinary tool result. The actor can ignore it, inspect the evidence, take its own next action or finish. Optional prediction metadata cannot veto an otherwise valid native request. Host permissions, tool schemas and budgets still apply. [Advisory role](decisions/0015-egab-advises-the-host-agent.md)

For scientific work, the Agent maintains its research notes within the current problem.
It can retrieve background before the first step, state a prospective check,
and use its actual result when choosing the next experiment. See the
[problem prior protocol and worked example](scientific-problem-prior.md).

Evidence is an actual tool request, an observed response or error, or a
constraint from the public interface. The feedback distinguishes a
confirmed response from an unresolved outcome. A 2xx response confirms
the request outcome with that endpoint and scope. It does not establish
that the user goal is satisfied. The actor has access to the original
tool observation. Feedback uses information available in the current
episode. Only evaluation reads the benchmark's hidden tests.

Evaluate on the complete original AppWorld splits, with Dev for method
development and the 168 Normal and 417 Challenge tasks for confirmation.
Measure native task and scenario completion, paired changes over
scenarios, and model and API costs. Check that measured gains cover
several task families. A result confined to one environment supports
claims about that environment. Generalization across environments
requires an independent benchmark with the same feedback rule.

The current AutomationBench adapter sends each actor-selected API call once to the official host. It stores returned evidence for optional inspection and does not initiate a target read or recovery search. The intended comparison remains the original API agent versus that agent with EGAB on the same 600 published tasks, with native scoring. The earlier [frozen official comparison](automationbench-official-baseline.md) used a controller that could hold writes and issue extra reads; its results do not measure this adviser. Use its frozen source for reproduction. [Earlier controller development](automationbench-evidence-agent.md)

## Evidence from prior experiments

The clearest current intervention adds the exact unknown page indices to
a feedback message. Model, checkpoint, budget, instructions and query
history match. Qwen3.5-9B passes 80 to 89 of 168 on Normal (+5.36
percentage points, 95% scenario interval [1.19, 10.12]). It passes 134 to
141 of 417 on Challenge (+1.68 points [−0.48, 4.08]) and completes one
fewer full scenario. Observed API attempts increase. This establishes an
effect for one specific kind of evidence in this setting.
[Matched page feedback](appworld-matched-page-review.md#matched-live-results)

Other studies help distinguish possible reasons for a gain. The 9B
empty-action repair improves completion by restoring executable tool
use. The named-source intervention raises follow-up reads, with no
clear improvement in native completion. The next-read ranking leaves all
585 test outcomes unchanged. Those observations bound what can be
claimed about the feedback system from each experiment.
[Action recovery](appworld-action-recovery-handoff.md)
· [Named-source feedback](appworld-source-review.md)
· [Next-read comparison](appworld-next-read.md#complete-held-out-comparison)

ACCORD uses a model to ground proposed writes with read-only observations.
BlackSwan asks a model to propose falsifiers and probe the environment
before releasing a write. These methods are relevant controls for claims
about agent verification. The initial comparison here asks what already
recorded evidence contributes with the same reminder and no separate
model turn to produce the feedback.
[ACCORD §3](https://arxiv.org/html/2606.16432v1#S3)
· [BlackSwan §3](https://arxiv.org/html/2611.02950v1#S3)

## Development comparison after a tool failure

Start with the archived Qwen3.5-4B receipt trajectory for every official
Dev task. At the first nonterminal cell with a recorded failed call to a
documented application endpoint, append feedback to the regular tool
output. The instruction arm reminds the actor to check the outcome. The
evidence arm adds the endpoint, method, path, recorded status or
exception, required public parameters, and a bounded list of acknowledged
requests from that cell. This tests contribution from execution evidence
beyond pagination, which both arms already use. The actor executes its
own next action.

Use the same model, initial state, checkpoint, seed 42 and total budgets
in both arms. Feedback consumes no model or API call. Replay matching
inputs and charge their original cost. Reuse continues until feedback
changes the prompt. Run the original 57 tasks and report every outcome.
Verify the checkpoint and recorded tool results before counting wins and
losses. Compare task and scenario completion and record API and model
costs. Mark this as a Dev comparison until there is a frozen test run.

| Qwen3.5-4B on full Dev | Tasks passed | Scenarios passed | Model turns | New model turns | API attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Instruction | 22/57 | 4/19 | 860 | 431 | 2,838 |
| Instruction and receipts | 18/57 | 4/19 | 905 | 476 | 2,235 |

The paired change was −7.02 percentage points with a 95% scenario
bootstrap interval of [−17.54, 1.75]. Receipts won two tasks and lost
six. Both arms shared the same executed checkpoint in 36 tasks and
preserved the full archived trajectory and score in the other 21.
The audit checked all 114 native grades, as well as the corresponding
57 grades and trajectories in the reference. All new inference used
physical GPU 0.

The next Python cell differed in 27 of the 36 cases. The next cell's
request records differed in 22. The original output contained a native
HTTP status in 35 cases, with 28 authentication rejections and seven
422 responses. The added packet reported the generic Python exception
and omitted that status in all 36. AppWorld raises before its caller
receives the response. This comparison tests whether the added
request summary helps when both actors already see the original error.
It does not establish the effect of feedback that exposes the specific
blocked prerequisite.

Frozen run and audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-tool-feedback-20261122.Z69kboNp/dev/audit.json`) ·
[Audit script](../paper/analysis/appworld_tool_feedback_results.py) ·
[Comparison of additional environments](evidence-feedback-benchmarks.md)
