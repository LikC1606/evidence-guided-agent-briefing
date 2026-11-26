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

Development starts in the weakest environments. Identify shared failure modes
in original task trajectories and test the same adviser across hosts. Adapter
code translates native tool receipts and exposes public argument contracts.
[Evaluation priorities](decisions/0019-prioritize-weak-environments-with-shared-feedback.md)

The current optimization effort excludes AutomationBench. Its adapter and
archived experiments remain available for reproduction. The earlier
[frozen official comparison](automationbench-official-baseline.md) measured
a controller that could hold writes and issue extra reads. The adviser
comparison used the original API agent with native scoring on the 600
published tasks. [Scope decision](decisions/0020-exclude-automationbench-from-current-optimization.md)

## Evidence from prior experiments

A shared reminder distinguishes a failed tool request from a successful
request in the same batch. From complete original archives, matched
continuations with the existing EGAB adviser gained six native passes in
BFCL (17 to 23 over 148 pairs) and lost one strict final answer in ToolHop
(15 to 14 over 36 pairs). AppWorld Dev moved from 5 to 6 passes out of
57, with 559 additional API attempts. The common rule remains experimental.
It reached one of 101 episodes in the BixBench Python objective subset.
[Mixed tool results and scope recovery](../paper/results/agent-receipt-scope-20261125.md)

A focused version asks the actor to check one input or prerequisite.
AppWorld Dev retained the same additional pass and used 2,703 API
attempts, down from 3,332 under the earlier note and 2,773 in the control.
BFCL passes stayed at 18 of 148 and ToolHop strict final answers went
from 16 to 15 of 36. Later success on the same tool increased in both
environments. The comparison keeps the feedback experimental.
Rephrasing the sibling call as a separate observation corrected an
overclaim about success. The revised wording gained three matched
BFCL passes and lost one AppWorld task and six strict ToolHop answers
with the same archived controls. Neither wording established shared
improvement in whole-task completion.
[Focused recovery check and audit](../paper/results/agent-receipt-recovery-20261125.md)

The request comparison adviser cites a rejection and a later observation
with different inputs. ToolHop gained five strict final answers, while
BFCL lost nine native passes and AppWorld Dev lost one. Later usable
responses from the same tool increased in both BFCL and ToolHop.
The experiment gives completion and recovery counts separately.
[Observed request comparison](../paper/results/agent-receipt-recovery-20261125.md#matching-recovery-to-the-observed-request)

Feedback linking a rejected request to a later prerequisite receipt
kept AppWorld Dev at 5/57 with 129 fewer API attempts. BFCL lost one
native pass across 131 matched continuations. Archived BFCL actors
already retried promptly at 294 of 303 eligible checkpoints.
[Observed prerequisite comparison](../paper/results/agent-receipt-recovery-20261125.md#a-retry-after-an-observed-prerequisite-changes)

Evidence about a returned value that survives a later access error
increased next-cell reuse from 1 to 11 of 13 AppWorld Dev continuations.
API attempts fell by 135 across the split and task completion stayed
at 5/57.
[Preserved return comparison](../paper/results/agent-receipt-recovery-20261125.md#reusing-a-returned-value-after-a-later-access-error)

A separate rule surfaces the exact trailing expression from a Python
script that finished with empty stdout. The same option gained five
native passes in the 101-question BixBench Python objective subset and
three native passes across 578 SciBench questions from the older 7B
archive. SciBench explicit correct answers increased by six. The
comparisons reused the archived controls and verified the prefixes
before running the advised continuations. A second archived BixBench
configuration produced a gain from 9 to 13 on the same 101 questions.
On a second complete SciBench configuration with call repair and a
compact final request, native score moved from 153 to 155 of 578.
The next decision returned nonempty stdout more often, increasing
from 109 to 145 of 300 pairs. The standalone Agent exposes the
shared rule for inline Python commands.
[Silent script output and matched results](../paper/results/agent-silent-output-feedback-20261125.md)

A shared note reported when the executor received only part of the
Agent's proposed operations. AppWorld Dev held at 5/57 with 950
additional API attempts. BFCL Multi-Turn held at 177/800. The next
decision did not pick up more of the omitted operations in either
environment.
[Dispatch feedback comparison](../paper/results/agent-dispatch-evidence-20261125.md)

When a public contract defines a response field as indicating whether
the operation succeeded, the adviser can cite an explicit unsuccessful
value. The two BFCL configurations gained three and two whole-task
passes across 800 tasks. All gains came from one verification
operation. A replay variant that cites a nonzero Python exit in the
presence of stdout gained one correct SciBench answer in one
configuration and held steady in the other. The standalone Agent
supports the boolean check for any custom tool that declares its field.
[Explicit outcome comparison](../paper/results/agent-native-outcome-20261125.md)

The same budget reminder ran in AppWorld, BFCL, ToolHop and SciBench.
It reports the remaining decisions and asks which check still matters
given the observed results. ToolHop gained seven strict final answers
and used 109 fewer tool calls among 744 matched episodes. SciBench
gained one explicit correct answer with the same native score.
AppWorld and BFCL completion stayed flat. The standalone runtime
exposes the reminder as an option.
[Decision budget feedback comparison](../paper/results/agent-budget-feedback-20261125.md)

For Qwen2.5-7B, parser feedback with a repair candidate increased
SciBench numeric correctness from 42 to 62 of 578 over the original
actor. With existing multiline call recovery, the matched comparison
was 178 versus 177. AutomationBench strict success stayed at 0/600
with either parser guidance or missing-prerequisite feedback. The SDK
exposes the parser feedback with
`AgentConfig(tool_argument_feedback=True)`.
[Argument feedback comparison](../paper/results/agent-argument-feedback-20261125.md)

An argument note linking an undocumented field and an omitted required
field improved immediate AppWorld retries from zero to five of six
matched tasks. Native completion fell from 5 to 4 of 57. The same
trigger found no matching task in the 800-task BFCL archive.
[Argument binding comparison](../paper/results/agent-argument-feedback-20261125.md#checking-a-supplied-value-against-the-required-argument)

Argument feedback also links a missing required field to a single occurrence
of that field elsewhere in the rejected request. On AutomationBench the
next model turn issued an accepted query in 2 of 6 same-state continuations
without the note and 4 of 6 with it. Both groups completed zero tasks. The
ToolHop archive provided one independent case. The actor used the documented
argument after the note and the lookup still returned an unresolved value.
[Receipt feedback and matched results](../paper/results/agent-receipt-feedback-20261125.md)

The source discovery adviser distinguishes a search of the tool
documentation from a read of the requested source. On the full
AutomationBench archive, 108 episodes qualified for continuation.
Nonempty results from the suggested interfaces rose from 0 to 8 cases.
The complete task score stayed at 0/600. A separate comparison tested
using a previously observed identifier to repair a source read. It
increased reads of source contents in AutomationBench and in the
BixBench Python objective subset. The same binding rule also ran from
the original BFCL multi-turn actor's archived prefixes. The advised
actor read the target in 10 of 13 matched continuations, compared with
zero in the fresh control. Native completion went from zero to two.
One of those two had passed in the historical archive.
On the stronger BFCL archive, the same binding note improved
same-turn reads of the cited basename from 8 to 10 of 10 forks.
The native score reconstructed from all 800 tasks moved from 177 to 178.
Reconstructing the composed AutomationBench feedback on the archive
raised mean partial credit from 1.4011% to 1.5806%. Fresh continuations
from the 24 matched source and operation checkpoints lowered partial
credit from 2.34% to 0.49% when the operation reminder was added.
Strict completion stayed at zero in both comparisons.
[Source discovery and read recovery results](../paper/results/agent-source-discovery-20261125.md)

For a rejected local file read, BFCL can cite the matching move
receipt and the file name accepted by the read tool. Replacing the
generic movement history improved same-turn reads from 5 to 7 of
10 continuations in the later archive and held at 9 of 10 in the
earlier archive. Tool calls fell in both comparisons and native task
completion held at 177/800 and 163/800. AppWorld Dev had no matching
move cases. An AppWorld variant citing a confirmed write before a
Python error held at 5/57 and increased API attempts.
[Location and write recovery results](../paper/results/agent-state-change-20261126.md)

After a native rejection names a prerequisite, the BFCL adviser can
cite a single labeled setting from the public tool documentation.
The first retry was accepted in 20 → 108 of 130 and 21 → 106 of 125
matched continuations. Native completion increased by two and three
passes across the respective 800-task archives. Listing both labeled
ends of the range reduced first-retry success in both configurations.
All matches involved the same simulator operation.
[Documented prerequisite setting](../paper/results/agent-prerequisite-evidence-20261126.md)

When BFCL makes previously unavailable tools visible, naming the additions
increased accepted use from 114 to 161 and from 111 to 155 in the two archived
actor configurations. Native task completion moved from 163 to 165 and from
177 to 185 out of 800. An optional citation to the previous result reduced
exact retries from 7 to 3 of 25 and from 6 to 2 of 21 matched episodes.
Quoting the user request produced mixed task scores across BFCL, ToolHop,
and AppWorld.
[Tool catalog and prior result comparisons](../paper/results/agent-tool-catalog-change-20261126.md)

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
