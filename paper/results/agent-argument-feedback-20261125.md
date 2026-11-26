# Evidence from rejected tool arguments

The adviser associates a native JSON parsing error with the argument that
produced it. If decoding succeeds with unescaped control characters
allowed, it can also show the same object with valid JSON escaping.
It retains the original failure and lets the actor decide whether to
retry. The candidate requires a complete object with unique keys.
The same diagnostic and candidate builder handles a JSON-valued API
argument and a text-form tool request. [Implementation](../../scripts/tool_argument_feedback.py)

All new inference ran on Qwen2.5-7B-Instruct on physical GPU 0. The
experiments reused the original model prompts, tools, sampling and turn
budgets. The task set and verifier stayed fixed.

| Evaluation | Archived original | Error location | Repair candidate |
| --- | ---: | ---: | ---: |
| AutomationBench strict success | 0/600 | 0/600 | 0/600 |
| AutomationBench native partial credit | 1.40% | 1.27% | 1.34% |
| SciBench numeric correctness | 42/578 | 44/578 | 62/578 |

In AutomationBench the location experiment found 119 trigger points
and the candidate experiment found 35. The experiments verified and
continued 77 and 23 exact prefixes, respectively. The remaining
42 and 12 emitted different native IDs or timestamps during replay
and were run from the original initial state with the adviser. These
fresh episodes contribute to suite scores and are excluded from
claims about a matched intervention. Each full comparison independently
regraded 1,200 terminal states. On the 77 exact location-feedback
pairs, the first subsequent attempt at the same request target passed
JSON validation in 15 original versus 36 advised traces, and the
simulator accepted 6 versus 14. In the candidate experiment's 23
exact pairs, those counts were 3 versus 4 and 0 versus 1.

In SciBench the location experiment resumed 333 archived episodes
with a malformed text-form tool request and a remaining model turn.
The candidate experiment changed 299 of those feedback messages and
reused the other 34 location-only trajectories. The other 245
original trajectories are included as ties in both comparisons.
After feedback, 11 versus 79 episodes successfully ran Python under
the location and candidate conditions. Compared with original output,
the candidate arm gained 21 and lost 1 correct answer. Compared with
location only it gained 20 and lost 2. Of the 21 gains over the
original, 20 successfully ran Python after the feedback. This is
a development result from an archived 7B actor and a fixed benchmark
configuration.

The stronger archived SciBench configuration scored 178/578 with
schema-validated multiline call recovery already enabled. Adding
parser feedback only when that recovery failed gave 163/578 in a
fresh treatment run (25 gains, 40 losses). Only nine of its 58
feedback episodes shared the archived prefix. In a separate
comparison, all 61 eligible archived prefixes were reproduced
before adding the parser evidence to the existing format reminder.
This gave 177/578 (two gains, three losses). Parser feedback remains
optional in the stronger configuration.

An exploratory comparison of consecutive retries with changed arguments
and identical failures found no strict gains in either environment.
AutomationBench used 57 exact continuations, 525 unchanged archived
trajectories and 18 replay mismatches. Its 582 matched scores were
0 strict passes in both arms with partial credit of 1.33% and 1.27%.
SciBench continued 11 episodes and stayed at 42/578. That retry
comparison remains in the evaluation harness for reproduction.

Feedback about a missing prerequisite was also tested. A workspace
without a connected account and a Python interpreter with a missing
module use the same suggestion to check another available capability.
On AutomationBench the rule triggered on 266 of 600 archived tasks.
Of these, 251 continued from verified prefixes and 15 ran from the
original initial state. The other 334 reused their original trajectory.
In the 251 exact pairs, repeated requests to the same host that returned
another missing-account error fell from 60 to 51. Accepted requests to
a different host moved from 67 to 68. Across all 600 tasks, strict
success stayed at zero and partial credit went from 1.40% to 1.30%.
Both arms were regraded. The SciBench archive had one eligible
missing-module receipt and its score was unchanged.

The result supports repair of structured execution in SciBench. In
AutomationBench a parsed request can still fail because its arguments
or prerequisites are wrong, and a locally accepted request can still
leave the workflow unfinished. The shared implementation therefore
has evidence of use in two environments and evidence of task-level
improvement in one.

The local archives under `/data/lzh/workspace/outputs/research/` hold
the transcripts, scripts and output summaries.

| Archive | Result file |
| --- | --- |
| `egab-retry-feedback-20261125.96BjqL7J` | `results.json`, `scibench-results.json` |
| `egab-argument-feedback-20261125.SVzuyB8X` | `complete-suite-results.json`, `recovery.json`, `scibench-argument-results.json` |
| `egab-argument-candidate-20261125.0FuLrWUN` | `complete-suite-results.json`, `recovery.json` |
| `egab-argument-candidate-20261125.LKXLU8yq` | `scibench-argument-results.json` |
| `egab-grounded-argument-strong-scibench-20261125.2ypGSSwT` | `paired.json`, `matched-results.json` |
| `egab-capability-feedback-20261125.HRcjKiqN` | `complete-suite-results.json`, `recovery.json`, `scibench-capability-results.json` |

## Checking a supplied value against the required argument

When a native validation error identifies one omitted required field
and the rejected request supplies one extra field, the adviser cites
the receipt and both field names. It asks the Agent to check whether
the value already in the request fits the documented role. The
Agent chooses the value and whether to retry.

Six of 57 AppWorld Dev tasks qualified. The first retry of the affected
endpoint returned HTTP 200 in five of six advised continuations and
zero of six archived controls. The native task score moved from 5/57
to 4/57. Across the split, API attempts went from 2,700 to 2,553 and
model calls went from 665 to 624. One task lost its pass after an
accepted write was followed by a Python field access error. The actor
reissued the write and eventually worked on a different target.
Continuation used Qwen2.5-7B-Instruct on physical GPU 0.

The complete BFCL Multi-Turn baseline and existing EGAB archives each
had zero eligible tasks out of 800. In the existing EGAB archive,
125 unexpected-keyword receipts had a visible schema and all required
fields were already supplied. This variant remains experimental.

AppWorld replay audit (local archive: `/data/lzh/workspace/outputs/research/egab-argument-binding-20261125.ax83hnbo/appworld-audit.json`)
· BFCL coverage audit (local archive: `/data/lzh/workspace/outputs/research/egab-bfcl-argument-binding-20261125.I0amFxpd/REPORT.md`)
