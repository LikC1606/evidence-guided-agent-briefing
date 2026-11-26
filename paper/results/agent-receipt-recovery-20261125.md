# A focused recovery check after mixed tool outcomes

EGAB can cite a rejected operation when a batch contains other results.
The focused note asks the actor to identify one input or prerequisite from
the error and check it before repeating calls or expanding the search.
It changes the wording of the [earlier note](agent-receipt-scope-20261125.md)
and keeps the same trigger. The actor still controls its calls and answer.

All new inference used Qwen2.5-7B-Instruct on physical GPU 0. We scanned
the complete original BFCL Multi-Turn and ToolHop archives with existing
EGAB and used all 57 tasks from AppWorld Dev. The audits confirmed the
same task IDs, fork positions and rejected receipts as in the previous
round. BFCL and ToolHop regenerated their controls for each round. AppWorld
used the previously verified common control and kept 31 complete replays
identical. No matching continuation or native grade was dropped.

| Original benchmark and score | Matched / scanned | Earlier note | Focused check | Focused wins and losses |
| --- | ---: | ---: | ---: | ---: |
| AppWorld Dev, native whole-task passes | 26/57 | 5 → 6 overall | 5 → 6 overall | 1 win, 0 losses |
| BFCL Multi-Turn, native whole-task passes | 148/800 | 17 → 23 matched | 18 → 18 matched | 7 wins, 7 losses |
| ToolHop, native score | 36/995 | 17 → 16 matched | 18 → 16 matched | 0 wins, 2 losses |
| ToolHop, strict final answers | 36/995 | 15 → 14 matched | 16 → 15 matched | 1 win, 2 losses |

AppWorld passed the same additional task with both notes. The focused
check used 2,703 API attempts, compared with 2,773 in the control and
3,332 with the earlier note. The 629-attempt reduction from the earlier
note included 502 from trajectories where both notes failed. New model
calls were 266 in the control, 348 with the earlier note and 299 with
the focused check. Total prompt and completion tokens rose from 5.66
million in the control to 5.97 million with the focused check. Native
checks passed in 69 of 153 instances under both notes across the matched
episodes, compared with 71 of 153 in the control. All arms completed
zero full scenarios.

On BFCL, later success on the rejected tool increased from 72 to 84 of
148. On ToolHop, it increased from 4 to 6 of 36. This measure identifies
success on the same tool, potentially with a different target. The
focused check raised continuation tokens by 4.39% in BFCL and 10.10% in
ToolHop. The BFCL controls disagreed on 11 task scores between rounds,
so use each note's paired difference when comparing the summaries.

## Overlap with earlier guidance

The retrospective audit looked for concrete correction of a rejected
argument on the same receipt, or a native session or argument recovery
note bound to the failed call. The focused check lost two strict answers
in ToolHop's 10 pairs with an existing argument correction and gained
one in the remaining 26 pairs. Both losses followed an error that named
the unsupported parameter. In BFCL, three pairs had an existing
argument correction and the focused check changed none of their scores.
In AppWorld, the only winning pair already had a session recovery note.
These exploratory splits provide no basis for automatically suppressing
all feedback when another adviser is present.

The audit also found two BFCL continuations where the note described a
sibling login as successful. Both native receipts explicitly returned
`login_status: false`. The replay parser could establish that the call
returned an observation. Its success description overclaimed the outcome.

## Distinguishing a returned observation from a successful operation

The revised note says that the sibling call returned a separate
observation. It cites the failed receipt and asks the actor to check the
error if the operation is necessary for the task. This change also
removes the explicit suggestion to check a prerequisite before widening
the search. The eligibility rule stayed fixed. We ran the revised note
from the same checkpoints and reused the focused check's verified
controls. The scoring scripts confirmed the same 210 live continuations
and 31 identical complete replays.

| Original benchmark and score | Archived control → revised note | Paired wins and losses | Cost |
| --- | ---: | ---: | ---: |
| AppWorld Dev, native whole-task passes | 5 → 4 of 57 | 0 wins, 1 loss | 2,773 → 3,745 API attempts |
| BFCL Multi-Turn, native whole-task passes | 18 → 21 of 148 | 10 wins, 7 losses | 10.44M → 11.23M continuation tokens |
| ToolHop, native score | 18 → 11 of 36 | 0 wins, 7 losses | 547,247 → 519,387 continuation tokens |
| ToolHop, strict final answers | 16 → 10 of 36 | 0 wins, 6 losses | Same ToolHop continuations |

In the lost AppWorld task the actor logged in on the first continuation
cell, then used the full 800-attempt budget in a later loop. The control
passed with 18 attempts. That task accounted for 782 of the 972
additional API attempts. On ToolHop the rejected tool later succeeded
in two additional cases while strict final accuracy fell. These cases
show why a local recovery count is a process measure.

We also retained the focused instruction to check one prerequisite
before expanding the search and corrected the description of the
sibling response. With the same controls and checkpoints, this version
passed 6 of 57 AppWorld tasks, compared with 5 in the control. It
passed the same additional task as the first two mixed receipt notes.
It used 2,868 API attempts compared with 2,773 in the control.
BFCL stayed at 18 of 148 paired passes, with 8 wins and 8 losses.
ToolHop strict answers went from 16 to 13 of 36, with 1 win and
4 losses. These comparisons validate the corrected wording against
the same observations. The experimental variants show different
completion and cost effects across the evaluated environments.

We tested an earlier intervention on the complete BFCL and ToolHop
archives. Two attempts of the same operation had to return the same
explicit error after an argument change, and the error had to mention
exactly one unchanged argument value. The note cites both receipts and
asks the actor to check that value against the task or a tool result.
All three eligible BFCL episodes still failed. The eleven eligible
ToolHop episodes produced two strict final answers in each arm.
One additional ToolHop continuation succeeded on the cited tool.
The narrow trigger covered few tasks and showed no whole-task gain
against the archived controls.

Run archive and paired scores (local archive: `/data/lzh/workspace/outputs/research/egab-focused-receipt-recovery-20261125.PfrDksOm`)
· AppWorld audit (local archive: `/data/lzh/workspace/outputs/research/egab-focused-receipt-recovery-20261125.PfrDksOm/appworld-audit.json`)
· Overlap audit (local archive: `/data/lzh/workspace/outputs/research/egab-focused-receipt-recovery-20261125.PfrDksOm/overlap-audit.json`)
· Outcome wording audit (local archive: `/data/lzh/workspace/outputs/research/egab-receipt-outcome-20261125.0PViDuDG/outcome-audit.json`)
· Focused instruction with the corrected outcome description (local archive: `/data/lzh/workspace/outputs/research/egab-receipt-wording-isolated-20261125.pFjgt7tB/outcome-audit.json`)
· Repeated rejection and unchanged input (local archive: `/data/lzh/workspace/outputs/research/egab-retry-premise-20261125.dokVlHNX`)

## Matching recovery to the observed request

A follow-up experiment pointed to a rejection and a later response
from the same tool. AppWorld Dev stayed at 5/57, BFCL lost three native
passes, and ToolHop gained eight strict final answers. In BFCL, 191 of
357 pairs used different arguments. AppWorld recorded the same request
scope in two of 30 pairs, different scopes in 18, and incomplete scope
information in ten.

We then required observable input differences and named the changed
fields. AppWorld receipts provide an opaque request scope and page
fields. BFCL and ToolHop receipts provide native arguments. The shared
adviser cites both receipts and asks the actor to check whether the
new result covers the intended target. It has no model call of its
own and leaves tool execution to the host. Qwen2.5-7B-Instruct ran all
continuations on physical GPU 0. The evaluation scanned each complete
original suite and reused its archived control trajectories.

| Suite and native measure | Verified continuations | Paired control → feedback | Full score with untouched tasks | Wins and losses |
| --- | ---: | ---: | ---: | ---: |
| AppWorld Dev task completion | 21/57 | 2 → 1 | 5 → 4 | 0 wins, 1 loss |
| BFCL Multi-Turn task completion | 204/800 | 38 → 29 | 177 → 168 | 6 wins, 15 losses |
| ToolHop strict final answers | 309/995 | 112 → 117 | 286 → 291 | 24 wins, 19 losses |
| ToolHop native score | 309/995 | 118 → 124 | 312 → 318 | 25 wins, 19 losses |

The AppWorld evaluator graded all 57 replays, with unchanged trajectories
on 36 tasks. API attempts fell from 2,700 to 1,993 and model calls rose
from 665 to 727. BFCL and ToolHop full scores combine new native grades
for triggered continuations with the untouched archived grades. In BFCL,
191 checkpoints matched the preceding experiment. The archived control
passed 37 of these tasks, the earlier note passed 36, and the new note
passed 29. Later usable responses from the cited tool rose from 16 to
22 in BFCL and from 55 to 91 in ToolHop. That metric counts subsequent
responses irrespective of whether they address the original target.
The feedback remains an archived experiment. Both priority benchmarks
lost whole-task passes.

Same-tool experiment (local archive: `/data/lzh/workspace/outputs/research/egab-after-recovery-20261125.krXR7VLE`)
· Request comparison and replay code (local archive: `/data/lzh/workspace/outputs/research/egab-recovery-request-20261125.CFfP4VxM`)
· BFCL and ToolHop audit (local archive: `/data/lzh/workspace/outputs/research/egab-recovery-request-20261125.CFfP4VxM/paired-audit.json`)
· AppWorld audit (local archive: `/data/lzh/workspace/outputs/research/egab-recovery-request-20261125.CFfP4VxM/appworld-audit.json`)

## A retry after an observed prerequisite changes

The follow-up feedback links a rejected request to a later receipt
showing that a prerequisite changed. A batch that already retried the
request does not trigger the note. The note asks the Agent to check
whether the rejected operation is still needed. The shared rule reads
the native receipts translated by each adapter and leaves the next call
to the actor. Continuations used Qwen2.5-7B-Instruct on physical GPU 0
with the archived EGAB controls and native grading.

| Suite and native measure | Matched / scanned | Paired control → feedback | Score including untouched tasks | Wins / losses |
| --- | ---: | ---: | ---: | ---: |
| AppWorld Dev task completion | 11/57 | 0 → 0 | 5 → 5 | 0 / 0 |
| BFCL Multi-Turn task completion | 131/800 | 19 → 18 | 177 → 176 | 3 / 4 |

AppWorld replayed and scored all 57 tasks, including 46 identical
trajectories. API attempts fell from 2,700 to 2,571 and model calls
rose from 665 to 686. BFCL later returned a usable response on the
rejected tool in 117 of 131 cases, up from 116. Its triggers came from
one operation family. Across the 303 eligible BFCL checkpoints, the
control retried 294 on the next decision, retried two later in the
turn, and omitted seven. The whole-task results support leaving this
version in the experiment archive.

AppWorld audit (local archive: `/data/lzh/workspace/outputs/research/egab-pending-prerequisite-20261125.P0bG87m7/appworld-audit.json`)
· BFCL paired scores (local archive: `/data/lzh/workspace/outputs/research/egab-pending-prerequisite-20261125.P0bG87m7/bfcl-existing/summary.json`)

## Reusing a returned value after a later access error

An operation can return a value before a later expression in the same
cell raises an error. When the native receipt confirms the return, a
single direct assignment precedes the failed line, and that line uses
the assigned variable, the adviser cites the receipt and variable. It
suggests checking the type or field names in the current session.

All 57 AppWorld Dev tasks replayed under native grading, with 13
matched continuations and 44 unchanged trajectories. The next cell
used the referenced variable without reissuing the same endpoint in
11 of 13 advised continuations and one of 13 archived controls. The
next cell reissued that endpoint in two advised continuations and ten
controls. Task completion stayed at 5/57. Across the full split, API
attempts went from 2,700 to 2,565 and model calls went from 665 to 657.
The test used Qwen2.5-7B-Instruct on physical GPU 0. The rule remains
in the experiment archive. It requires a host that retains bindings
after a failed command.

AppWorld replay audit (local archive: `/data/lzh/workspace/outputs/research/egab-preserved-return-20261125.h1lown50/appworld-audit.json`)
· Next decision counts (local archive: `/data/lzh/workspace/outputs/research/egab-preserved-return-20261125.h1lown50/local-recovery.json`)

## Citing a compatible field from the object that raised an error

We also tested feedback that cites one observed field when the
receiving object raises a missing-key error. The rule compares the
tokens in the missing key, the receiver's name and the observed
keys. It gives advice only when a single field remains. The replay
verified the original shape observation and all preceding requests.
Five of 57 AppWorld Dev tasks qualified. Their first checkpoints
all occurred in one application. Native task completion fell from
5/57 to 4/57, and API attempts rose from 2,971 to 3,083. The variant
remains in the experiment archive.
AppWorld field audit (local archive: `/data/lzh/workspace/outputs/research/egab-observed-field-20261125.9h_w1ozz/appworld-audit.json`)
