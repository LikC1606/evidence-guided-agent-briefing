# Matched continuations after mixed tool results

An agent can receive successful and failed tool results in one batch. The
experimental adviser cites the failed receipt and a successful sibling from
a different operation. It asks the actor to inspect the failure if the task
depends on it. The rule requires one explicit failure and at least one
confirmed success, and skips a batch if another response for the failed
operation could already resolve it. The actor chooses its next action.

We scanned all 800 original BFCL Multi-Turn tasks and 995 original ToolHop
tasks. At the first eligible checkpoint, we regenerated both continuations
from the same executed history. Both arms used Qwen2.5-7B-Instruct on physical
GPU 0, the archived tools and remaining budget, seed 42 and temperature 0.
We also repeated the comparison on a complete archive with the existing
EGAB adviser in each environment. Checkpoint histories and tool contracts
matched in every pair. A ToolHop replay initially consumed a receipt for an
unregistered call that never reached the sandbox. The replay was corrected,
and that pair is included in the final results.

| Actor and original benchmark | Matched / scanned | Native whole-task passes | Strict final answer, ToolHop | Later success on the failed tool |
| --- | ---: | ---: | ---: | ---: |
| Original actor, BFCL | 159/800 | 7 → 13 | — | 62 → 68 |
| Existing EGAB, BFCL | 148/800 | 17 → 23 | — | 65 → 74 |
| Original actor, ToolHop | 38/995 | 6 → 5 | 4 → 4 | 3 → 2 |
| Existing EGAB, ToolHop | 36/995 | 17 → 16 | 15 → 14 | 4 → 6 |

BFCL saw 8 paired wins and 2 losses with the original actor, and 10 wins
and 4 losses with existing EGAB. Grouping BFCL variants by original task
index, an exploratory paired sign randomization gives two-sided p = 0.25
and p = 0.1484. Six of the original actor's eight gains occurred after
failures of the same tool. With untriggered archive trajectories retained,
the reconstructed full-suite counts for existing EGAB are 176 → 182 out of
800. Fresh inference was done only on the matched continuations.
ToolHop showed no completion gains. The later-success measure checks the
tool identity, which can include successful calls on different targets.

A separate adviser compared two calls to the same tool that differed in
one argument. It cited a failed target named in the request and a successful
substitute that the request did not name. From original actor archives, it
changed BFCL completion from 1 to 2 on 18 matched tasks and ToolHop strict
completion from 2 to 1 on 10. Neither arm later obtained a successful
receipt with the exact original arguments in either benchmark.

We tested the same rule with the existing Qwen2.5-7B adviser on all 57
original AppWorld Dev tasks. The native HTTP status or execution exception
supplied each request's outcome. The brief note followed the Python cell
output. Both branches replayed the same executed prefix and forked at the
first qualifying cell. All 114 native grades were checked. Among 26 paired
continuations, completion moved from 2 to 3, with one win and no losses.
The remaining 31 tasks replayed identically, for a full Dev result of
5 to 6 passes and zero complete scenarios in both arms. The note raised
new model calls from 266 to 348 and API attempts from 2,773 to 3,332.
The one winning trajectory repaired the cited search in the next cell.
The control also repaired that search, one cell later.

The two largest increases in API attempts among failed episodes were
208 and 74. In the first, the actor made 216 subsequent song searches,
with 207 distinct combinations of logged scope and page parameters. In
the second, it made 27 further login attempts, all rejected. The winning
episode made 105 note detail reads over five logged scopes, compared with
zero detail reads in the control. These traces distinguish broad new
searches, repeated rejections, and repeated successful reads. Each calls
for a different intervention or cost measure.

An offline coverage check found only one eligible episode in 101 BixBench
Python objective tasks. This archive covers a subset of the original
release. These results support further testing of the shared rule on
stateful workflows. It remains an experimental configuration because the
gain varies by host and AppWorld uses more calls.

The local experiment archive is
`/data/lzh/workspace/outputs/research/egab-mixed-receipts-20261125.3In78fsS`. It contains
`evaluate.py`, `audit_transfer.py`, `run_appworld.sh`,
`audit_appworld.py`, the feedback rules and tests, and the matched
checkpoints and scores.
