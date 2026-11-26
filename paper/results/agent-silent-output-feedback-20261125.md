# Evidence from successful scripts with empty output

When a script exits with code zero and empty stdout, EGAB can cite the
trailing Python expression that produced no visible output. For example,
a batch script ending in `df.head()` evaluates the expression and does not
automatically display it. The adviser identifies the expression from
the submitted code and suggests explicitly displaying a relevant value
or a small sample. It appends one note per episode while another tool
decision is available. The host executes the original script and the
actor decides whether to run another one.

We evaluated the same rule with Qwen2.5-7B-Instruct on physical GPU 0.
We scanned the complete 101-question BixBench Python objective subset
used in the existing study and all 578 questions in the SciBench
quantitative benchmark. Both comparisons replayed the archived EGAB
prefix, verified the messages at the fork, and generated only the
continuation with the added note. The original tools, settings, and
native scorers stayed in place. SciBench uses the earlier 7B archive
without automatic display of final expressions. Its later 7B archive
with automatic display has zero comparable triggers.

| Measure | Matched / scanned | Matched control → evidence | Score including untouched tasks | Wins / losses |
| --- | ---: | ---: | ---: | ---: |
| BixBench Python objective subset, native score | 62/101 | 6 → 11 | 6 → 11 | 5 / 0 |
| SciBench native score | 183/578 | 33 → 36 | 47 → 50 | 15 / 12 |
| SciBench explicit correct answer | 183/578 | 30 → 36 | 39 → 45 | 15 / 9 |

In BixBench, the actor obtained nonempty stdout from a successful Python
call on the next decision in 39 of 62 continuations, up from 33 in the
archive. The next script put the cited expression inside a `print` call
in 28 of 62 continuations, up from 15. The five additional correct
answers cover four capsules.
The two-sided exact paired test gives p = 0.0625 for BixBench native
score, p = 0.701 for SciBench native score, and p = 0.307 for SciBench
explicit answers. The BixBench test treats questions as pairs and does
not account for shared capsules. Scores including untouched tasks are
reconstructed from the archives and the new native grades.

Both runners expose `--cite-silent-output`. The option leaves task and
tool budgets in place. It uses the shared
[receipt and expression check](../../scripts/output_evidence.py).
Frozen replay, paired scores, and continuations (local archive: `/data/lzh/workspace/outputs/research/egab-output-evidence-20261125.cv6RkE2E`)

## Replication with a second archived configuration

We replayed the same 101 questions from the earlier round 4 archive
and kept its actor configuration. All 56 eligible forks matched, with
no exclusions. Native score rose from 9 to 13 of 101. The matched
continuations went from 8 to 12 correct, with six wins and two losses
(two-sided exact paired p = 0.289). The next decision yielded nonempty
stdout from a successful Python call in 37 of 56 continuations, up
from 18. Thirty-nine questions triggered in both rounds and two of
them gained a correct answer in both. The replication uses the same
questions under a different archived configuration.
Replication archive (local archive: `/data/lzh/workspace/outputs/research/egab-silent-output-replication-20261125.LusLA58D/bix-summary.json`)

The standalone Agent also exposes `--silent-output-feedback` for the
built-in workspace command tool. It uses the same expression and
receipt check for inline Python commands, emits at most one note per
run when another tool decision is available, and leaves execution to
the actor.

## Replication with tool call repair and a summary of executed outputs

The earlier SciBench archive with structured call repair and a compact
final request provides a second configuration without automatic
display. We scanned all 578 quantitative tasks and continued all 300
eligible forks. The native score went from 153 to 155 out of 578,
with 22 wins and 20 losses. Explicit correct final answers went
from 151 to 152, with 21 wins and 20 losses. We reused the archived
control and kept task and tool budgets fixed.

The next decision returned nonempty stdout in 145/300 advised
continuations, compared with 109/300 archived controls. It printed the
exact cited expression and returned nonempty stdout in 14/300, up
from 1/300. The outcome differences are small compared with their
paired variability. The two-sided exact paired p-values are 0.878
for native score and 1.000 for explicit correct answers.
Replication native grades (local archive: `/data/lzh/workspace/outputs/research/egab-silent-scibench-replication-20261125.a6ndpfjs/scibench/summary.json`)
· Next decision audit (local archive: `/data/lzh/workspace/outputs/research/egab-silent-scibench-replication-20261125.a6ndpfjs/local-recovery.json`)

## Suggesting the exact display expression

We separately tested a note containing the specific `print(...)` line.
On the same 56 matched BixBench forks, the reconstructed score was
9 → 13 of 101, with five wins and one loss. On the 300 matched SciBench
forks from the configuration above, the proposed print line raised
exact displays on the next decision from 1 to 48 and nonempty stdout
from 109 to 159. Across all 578 tasks, native score fell from 153 to 150
and explicit correct answers fell from 151 to 145. The standalone
Agent uses the shorter note that cites the expression and lets the
actor choose how to inspect it.
Print-line candidate results (local archive: `/data/lzh/workspace/outputs/research/egab-silent-print-candidate-20261125.puczrmia`)

## Feedback when a draft has no visible calculation output

An alternative waits until the Agent proposes a final numeric answer.
It cites the latest silent script when no successful calculation has
shown any output and two decisions remain under the existing limit.
The Agent may keep its answer or use a tool and then submit. We replayed
the exact trace through the draft and used the original task scorer.

| Complete SciBench configuration | Matched | Native score / 578 | Explicit correct answers / 578 | New visible outputs | Additional decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 7B adviser | 49 | 47 → 47 | 39 → 40 | 25 | 94 |
| 7B adviser with call repair and compact final request | 77 | 153 → 155 | 151 → 153 | 49 | 161 |

The original configuration had seven strict wins and six losses.
The stronger configuration had six strict wins and four losses.
Both configurations reuse the same 578 questions. The feedback
remains experimental because its effect on completion is small
relative to the additional decisions it uses.
Original configuration (local archive: `/data/lzh/workspace/outputs/research/egab-review-missing-output-20261125.eav_cbwj/original/summary.json`)
· Compact final request (local archive: `/data/lzh/workspace/outputs/research/egab-review-missing-output-20261125.eav_cbwj/compact/summary.json`)

In a live standalone smoke test, the Agent received the note on a
successful inline command with empty stdout. The task asked for a
value observed in stdout. The Agent chose to print the expression
on its next call and returned the observed value, 28.5. With the same
initial command and no explicit stdout requirement, another run
received the note and returned an incorrect value directly. The
advice makes the evidence gap visible, and the actor can disregard it.
Standalone demonstration (local archive: `/data/lzh/workspace/outputs/research/egab-workspace-output-demo-20261125.hyzJ5gTu/run/events.jsonl`)
· Unsupported final answer trace (local archive: `/data/lzh/workspace/outputs/research/egab-workspace-output-demo-20261125.gTNhwZir/run/events.jsonl`)

## Preserving feedback when the receipt exceeds the history limit

The standalone runtime keeps the advice and receipt status in a
structured message when a long tool result exceeds the configured
history limit. It shortens the attached excerpt and keeps the
pre-compaction tool receipt in the trace. A regression test runs
a real Python command that writes to stderr and verifies that the
next decision receives the advice and receipt within 450 characters.
A smoke test on Qwen2.5-7B-Instruct delivered the advice in 491 of
600 characters. The actor still skipped the requested display
call and answered 53.5 for an expression that evaluates to 28.5.
Smoke test trace (local archive: `/data/lzh/workspace/outputs/research/egab-feedback-history-smoke-20261125.h3F0kq6o/events.jsonl`)

## Related transport experiment

We also tried citing the tool name when the actor wrote one identifiable
function call as text and the executor received no structured call. BFCL
issued a structured call next in 20 of 27 continuations and passed 2 in
each arm. ToolHop passed 1 of 3 under its native metric and 0 of 3 under
the strict metric in each arm. SciBench passed 0 of 7 in each arm. The
ToolHop and SciBench checks added the tool name to an existing review.
The transport feedback stays in the experimental archive.
Evaluation code and paired scores (local archive: `/data/lzh/workspace/outputs/research/egab-unexecuted-action-20261125.cp3G8zvj`)
