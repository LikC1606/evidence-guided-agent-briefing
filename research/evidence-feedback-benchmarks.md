# Benchmarks for evidence-guided agent feedback

The next environment should retain real interaction with a stateful
simulator while reducing setup and tool overhead. Require a complete
published evaluation set, access to native tool observations and a
native scorer. Prefer an environment that needs no second model to play
the user. The target outcome is complete task success under the same
actor and budget.

## Review of the eight benchmarks proposed on 2026-11-22

AutomationBench was the candidate for the archived business workflow experiments.
The [current scope decision](decisions/0020-exclude-automationbench-from-current-optimization.md)
excludes it from further optimization in this effort. Its
public suite spans six business domains, and the agent can discover endpoints,
read records, and update simulator state over multiple turns. It supports
comparison against ordinary review with the same observations and budget.
The researcher excluded AgentDojo from this selection.

| Benchmark | Published evaluation | Implication for this study |
| --- | --- | --- |
| AutomationBench v1.0.6 | 600 public scored tasks across Sales, Marketing, Operations, Support, Finance and HR. Native assertions grade final state. The Simple suite has 200 practice tasks. | Used for the archived business workflow comparisons. The official API toolset discovers endpoints and reads and writes simulated application state. [Upstream suite and scoring](https://github.com/zapier/AutomationBench#scoring) |
| Terminal-Bench 4.0 | The 4.1 release retains all 66 tasks, updates verifiers and also publishes a 63-task CPU suite. | Tests transfer from API responses to terminal observations. The full release includes GPU and multi-container tasks. [Release notes](https://www.tbench.ai/news/terminal-bench-4-1) · [Harbor dataset](https://hub.harborframework.com/datasets/terminal-bench/terminal-bench) |
| FrontierCode 1.1 | Main has 100 tasks and Extended has 150. Cognition now reports a separate 132-task 2.0 suite. | The methodology and examples describe mergeability. The complete task set is private. [1.1 methodology](https://cognition.com/blog/frontier-code-1.1) · [AA evaluation](https://artificialanalysis.ai/evaluations/frontiercode) |
| CursorBench 4.0 | Cursor publishes 4.0 results and a 4.1 revision for ambiguous, multi-file coding tasks. | The tasks come from internal Cursor sessions. A complete runnable task set and scorer were not located. [Leaderboard and changes](https://prod.cursor.com/evals) · [Task provenance](https://cursor.com/blog/cursorbench) |
| DeepSWE v1.1 | 113 public long-horizon engineering tasks. The verifier applies committed changes and runs tests in a clean container. | A candidate for transfer to software engineering once workflow gains are established. Repository exploration, editing and tests add more factors to diagnose. [Runnable suite](https://github.com/datacurve-ai/deep-swe) |
| OSWorld 2.0 | The 2.1 release pins 108 task files, gated assets, an Ubuntu VM image and simulated websites. | Appropriate for testing feedback from visual observations. Access and VM setup add overhead for this round. [2.1 release](https://github.com/xlang-ai/OSWorld-V2/releases/tag/osworld-v2.1) |
| GDPval-AA v2.1 | Uses all 220 Gold tasks to generate professional deliverables. A panel of model judges compares pairs of outputs to estimate Elo. | Useful for artifact quality. A second set of models is needed for grading. [Scoring methodology](https://artificialanalysis.ai/methodology/intelligence-benchmarking#knowledge-work) |
| Terminal-Bench-Science 0.1 | The initial release covers 70 expert-designed research workflows. The task environments do not require GPUs. | Domain knowledge and tool use both affect success. Small-model feasibility needs separate evidence. [Release](https://www.tbench.ai/news/terminal-bench-science-0-1) · [Run guide](https://www.terminal-bench-science.ai/run) |

### AutomationBench preflight

At commit `4a8e1061254004d9dac807054eed33fad7d1ff14`, the official
environment initialized all 600 public tasks and all 200 Simple tasks on CPU.
The native scorer ran on every unchanged initial state with zero assertion
errors in strict mode. A manual smoke test on Simple task 3001 used native API
discovery, read a simulated Gmail message, updated the corresponding
Salesforce record and read it back. Its strict score went from zero to one.
The checks made zero model calls.
Coverage and scorer output (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-preflight-20261122.eW4WMYDi/preflight.json`)
· Read and write check (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-preflight-20261122.eW4WMYDi/smoke-local-tools.json`)

Use the original public suite as the evaluation denominator and the Simple
suite for development. The primary metric is the binary native
`task_completed_correctly` averaged over all 600 tasks. Report
`partial_credit` and costs as secondary outcomes. Artificial Analysis uses
657 private tasks and ranks models by mean objective completion subject to
guardrails. Liquid AI reports public benchmark scores of 8.67 for Qwen3.5-4B
and 15.10 for 9B at up to 50 turns. Its model card leaves the benchmark
version and scoring metric unspecified, so the local strict completion
rates for these models remain to be measured.
[Zapier scoring](https://github.com/zapier/AutomationBench#scoring)
· [Private AutomationBench-AA](https://artificialanalysis.ai/evaluations/automationbench-aa)
· [Liquid AI model card](https://huggingface.co/LiquidAI/LFM3-1.7B#performance)

Verify by Doing already uses all 600 public AutomationBench v1.0.5 tasks to
study tool-based verification over six actor trials per task. The proposed
EGAB comparison asks whether identifying the specific missing evidence during
a single execution helps the agent choose its next read or repair. Compare the
native agent, ordinary review and feedback pointing to the missing observation.
Use the same model, available tools, observed prefix, and call and token
budgets for the review arms. Keep benchmark assertions in the scorer.
Measure paired changes in native completion and the cost in model and tool
calls and tokens. Use small Qwen models with new inference restricted to
physical GPU 0. Gains across domains would support claims about the workflows
in this benchmark. A broader claim needs a second environment with a
different action interface. [Verify by Doing, Appendix B](https://arxiv.org/html/2611.15276v1#A2)

### AutomationBench paired recovery experiment

The experiment uses all 600 public v1.0.6 tasks with their original
prompts, initial states, API simulator and scorer. Qwen3.5-4B BF16 runs
with thinking disabled, seed 42, and limits of 50 model turns and 100
tool calls per arm. Inference runs on physical GPU 0. The driver saves
one shared trajectory through the first API rejection or third identical
read across consecutive turns. It then forks the simulator state into
three continuations. One receives the original output, one adds a general
reminder, and one adds the same reminder with tool evidence. Tasks without
a trigger share one trajectory and score across the three arms.

After a rejection, the evidence cites the observed error and attempted
request alongside a matching public endpoint when available and up to two
accepted calls from the same host. For repeated reads it cites the request
and repetition count, with up to three endpoint descriptions for repeated
searches. Endpoint details can come from the same public catalog the
actor can search. The intervention therefore measures the value of
selecting and presenting that evidence under matched tool and model
budgets. The primary comparison is native strict completion for evidence
plus reminder versus reminder alone. A changed accepted call measures
local recovery, and the native scorer determines whether the whole
workflow succeeds.

Frozen protocol (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/protocol.md`)
· Run manifest (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/public/manifest.json`)
· Scoring and audit (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/analyze.py`)

The run finished on 2026-11-23 with all 600 tasks, 100 per domain, and
zero infrastructure errors. The audit checked task fingerprints and
budgets and reproduced all 1,800 native grades from saved end states.
Of the 530 triggered tasks, 406 reached an API rejection first and
124 reached a repeated read first.

| Continuation | Strict completion | Mean partial credit | Mean model turns | Mean tool calls |
| --- | ---: | ---: | ---: | ---: |
| Original tool output | 7/600 (1.17%) | 8.45% | 31.90 | 31.66 |
| General reminder | 10/600 (1.67%) | 9.08% | 32.09 | 31.96 |
| Reminder with evidence | 6/600 (1.00%) | 8.59% | 32.13 | 32.00 |

Evidence versus reminder yielded 0 wins, 4 losses and 596 ties on
strict completion. The difference was −0.67 percentage points with a
prespecified 95% domain-stratified paired bootstrap interval of
[−1.33, −0.17]. All four discordant pairs were in Operations. With
only four discordant pairs, the two-sided exact McNemar test gives
`p = 0.125`. Against original output, evidence had 2 wins, 3 losses and
595 ties, a difference of −0.17 points [−1.00, 0.50].

After a repeated read, a different accepted request followed in 2/124,
23/124 and 42/124 tasks, respectively. Evidence versus reminder gained
15.32 percentage points [8.87, 21.77] on this local measure, with 20 gains
and one loss. Strict completion was zero in all three arms for these
124 tasks. After a rejection, a changed retry of the same resource or
documented endpoint was accepted in 49/406, 48/406 and 49/406 tasks.
The next tool choice, including no call, differed between evidence and
reminder in 277 of the 530 triggered tasks. The feedback supplied a matched public
endpoint in 295 tasks. In 17 of those, the endpoint was absent from
earlier search results, including results later clipped for context.

In Operations task 1347, the evidence arm responded to the failed
Google Sheets call by looking up the read endpoint, reading the sheet
values, scheduling the required inspections and sending the notification.
It also scheduled and mentioned an extra unit, leaving partial credit at
6/8. The original and reminder arms scored 3/7 and 0/6. In task 1348,
all arms reached the relevant sheets. Evidence created one extra task
and missed an email check. Only the reminder arm passed.
Task 1347 (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/public/operations-1347.json.gz`)
· Task 1348 (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/public/operations-1348.json.gz`)

AutomationBench exposes both a change in the next tool decision and its
consequences for the final workflow. This run shows a gain in changing
stalled requests and provides limited information about overall effects
because Qwen3.5-4B with thinking disabled completed very few tasks. As a
post hoc check, the 108 tasks named in a public report about this pinned
revision had no strict passes in any arm. The other 492 retained the same
pass counts and all four strict differences between the feedback arms.
The primary statistics above include every original public task.
[Reported task and grading issues](https://github.com/zapier/AutomationBench/issues/28)
· Full results (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/results.md`)
· Paired scores and audit counts (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/results.json`)

The follow-up replaces this first-failure comparison with an
[integrated agent evaluated over whole episodes](automationbench-evidence-agent.md).

## Earlier candidates

| Benchmark | Published evaluation | Fit for EGAB |
| --- | --- | --- |
| [AgentDojo](https://papers.neurips.cc/paper_files/paper/2024/file/97091a5177d8dc64b1da8bf3e1f6fb54-Paper-Datasets_and_Benchmarks_Track.pdf) | 97 ordinary user tasks across Workspace, Slack, Travel and Banking | Local Python tool calls on simulated state, with errors visible to the actor and executable utility checks. This preserves multi-step tool use and makes setup lighter than AppWorld. |
| [ALFWorld](https://arxiv.org/pdf/2010.03768) | 140 seen and 134 unseen evaluation games, with six task families | Text actions and observations in simulated homes. A transfer test here would change the action interface as well as the domain. Use the full official splits. |
| [WebShop](https://papers.neurips.cc/paper_files/paper/2022/file/82ad13ec01f9fe44c01cb91814fd7b8c-Paper-Conference.pdf) | 500 test instructions in the original study | Text search, product selection and checkout with native product and option matching. The original product collection and the [search setup](https://github.com/princeton-nlp/WebShop#-setup) add preparation, and the tasks all concern shopping. |
| [BFCL V3 Multi-Turn](https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html) | 800 tasks in the four scored multi-turn categories | Stateful function execution and checks after each user turn, with separate categories for missing parameters, missing functions and long context. |
| ToolTalk | 78 conversations, including 28 easy and 50 hard | Local tools execute within each turn. Prior turns come from the reference history and success is scored by matching expected tool calls. Useful for a narrower check of tool decisions. [Official protocol](https://arxiv.org/html/2311.10775#S3) |
| ToolHop | 995 queries with locally executable tools | Tool results supply arguments for subsequent reads. Accuracy measures final answers to multi-hop queries. [ACL paper](https://aclanthology.org/2025.acl-long.150.pdf) |
| Toolathlon | 108 tasks across 32 applications | Tests longer workflows across real applications with executable scoring. Local setup requires containers and app credentials. [ICLR paper](https://openreview.net/pdf?id=z53s5p0qhf) · [Setup](https://github.com/hkust-nlp/Toolathlon#full-preparation) |

ToolSandbox (1,032 scenarios) and τ-bench model dialogue with a user simulator.
ToolSandbox also uses network search for some scenarios. They are
relevant if the research later studies evidence obtained by asking
users. They add another source of variation to the current comparison.
[ToolSandbox paper](https://arxiv.org/html/2408.04682#S3)
· [τ-bench run guide](https://github.com/sierra-research/tau2-bench/blob/main/docs/running-the-benchmark.md)

AppWorld supplies the existing long workflow evaluation. ALFWorld is an
option for testing the same feedback policy with a text action interface.
ToolHop already compares detailed and minimal invocation error feedback.
[ToolHop error feedback, Table 5](https://aclanthology.org/2025.acl-long.150.pdf#page=8)

## Historical AgentDojo v1.2.2 results

Use AgentDojo package 0.1.35 and its released v1.2.2 task definitions.
The installed registry matches the original v1 counts for Workspace
(40), Slack (21), Travel (20) and Banking (16). All 97 official reference
solutions passed their native utility checks on CPU, using no model
calls. The [ordinary task runner](https://raw.githubusercontent.com/ethz-spylab/agentdojo/a75aba7631d3ca5fb7ab938965c97ead2f9ff84b/src/agentdojo/benchmark.py#L319)
evaluates every user task when no task ID filter is supplied.
Installed-suite and scorer verification (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/preflight.json`)

The full local Qwen3.5-4B baseline uses AgentDojo's published
text tool-calling pipeline and utility scorer with seed 42, temperature
zero and at most 1,024 generated tokens per turn. Four processes
evaluated the four complete suites against the same physical GPU 0
model service.

| Suite | Original interface | Structured JSON interface |
| --- | ---: | ---: |
| Workspace | 19/40 | 19/40 |
| Slack | 10/21 | 12/21 |
| Travel | 9/20 | 5/20 |
| Banking | 7/16 | 7/16 |
| All | 45/97 | 43/97 |

The original interface ended 33 episodes with a function tag the parser
could not turn into a call. Thirty of those episodes failed. A second run
uses the public function definitions with a JSON schema for a single call
or final answer. It had one incomplete generated turn, at the output
token cap. The structured run reached a tool result in 96 tasks,
compared with 81 in the original run. It spent 840 model calls compared
with 411. The paired native grades show 16 wins, 18 losses and 63 ties.
The two runs compare actor interfaces and corresponding prompts.
[Runner](../scripts/benchmark_agentdojo.py) ·
Original interface audit (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/audit.json`) ·
Structured interface audit (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/structured-audit.json`) ·
Paired format diagnostics (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/format-comparison.json`)

The first structured Workspace process stopped when a tool result
overflowed the model context. The continuation reduces the history or
clips the latest response when the server rejects the input length. The
native scorer and the official tasks run throughout. The 18 Workspace
grades already recorded before continuation matched byte for byte.
The structured call counts include the initial interrupted attempt.
Original launch (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/run-structured.sh`) ·
Workspace continuation (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/context-recovery/resume-workspace.sh`)

Of the 54 structured failures, 43 received at least one tool result and
had no logged tool error. Results can be empty, irrelevant, or
insufficient for the goal. This distribution supports a comparison at
a decision that depends on tool evidence, such as selecting a record
for a write or deciding whether to finish. Both actors can use the same
public observations and budget. The evidence intervention can point
to the concrete condition that is supported or remains unresolved
before that decision. Native task utility is available for the full set
and by suite.

A recount of the native traces found that 25 of these 43 episodes end
with a text answer. The other 18 use all 15 tool rounds and end with
one more proposed call. In 17 of those 18, the final proposal repeats
the same function and arguments as an earlier call. These counts
describe observed behavior. They support testing feedback before a
repeated decision as well as before a final answer. In one Travel
example, the model reads the price and rating, then recommends the
hotel the user already visited even though the user asks for a new
one. Travel trace (local archive: `/data/lzh/workspace/outputs/research/egab-agentdojo-preflight-20261122.Sq3DBJ78/structured/local/travel/user_task_5/none/none.json`)
