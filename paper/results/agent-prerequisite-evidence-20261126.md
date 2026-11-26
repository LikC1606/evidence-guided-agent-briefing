# Binding a rejected action to a documented prerequisite setting

Some native errors name an unmet prerequisite. The existing BFCL
adviser can identify a unique tool for it in the same API family.
This comparison asks whether citing the public parameter description
at that decision helps the actor repair the original request. The
actor sees the original error. It decides whether to retry and what
other actions the task requires.

We scanned the complete original 800-task BFCL Multi-Turn archives
from two existing adviser configurations. When a single tool failed,
the existing note named a unique prerequisite, and the public
description labeled both ends of that tool's one required numeric
argument, the experiment changed the note at the first such receipt.
All observed matches concerned an engine-start rejection in the
vehicle simulator. The documented brake-pedal position ranges from
zero, meaning not pressed, to one, meaning fully pressed.

The first variant cited both endpoint labels. The second cited the
one unnegated label that shared a term with the precondition in the
error. If a unique label could not be identified, the original
advisory was kept. Neither variant issues a native request.

We reused the control trajectories and verified exact message and
native receipt prefixes before each continuation. All inference used
Qwen2.5-7B-Instruct on physical GPU 0. The complete-suite scores
combine native grades at the matched continuations with the archived
grades for untriggered episodes. The first-retry metric requires the
same operation and arguments before the next user turn.

| BFCL archive and advice | Matched continuations | First retry accepted | Tool calls in matched episodes | Native passes across 800 tasks |
| --- | ---: | ---: | ---: | ---: |
| Later, both labels | 130 | 20 → 9 | 1,712 → 1,771 | 177 → 178 |
| Earlier, both labels | 125 | 21 → 8 | 1,635 → 1,629 | 163 → 162 |
| Later, matching label | 130 | 20 → 108 | 1,712 → 1,557 | 177 → 179 |
| Earlier, matching label | 125 | 21 → 106 | 1,635 → 1,425 | 163 → 166 |

The matching label produced two wins and zero losses in the later
configuration and four wins and one loss in the earlier configuration.
There were 112 shared episode IDs and one shared winning ID.
The first accepted prerequisite action used the documented fully
pressed setting in 20 → 111 later continuations and 21 → 108 earlier
continuations. Most archived actors eventually succeeded at the
engine-start request, so the larger effect was a faster correction.
These results measure one operation family in one environment.

BFCL exposes the matching label as `--cite-prerequisite-setting`. It
gives the setting once after a qualifying single-call rejection. The
normal runner reproduced the intervention at all 255 replay checkpoints
after normalizing pre-existing differences in identical-read annotations.
The archived comparisons used the original identical-read behavior.

## AppWorld authentication

The AppWorld adapter tested a short alternative to the existing
login code. After a native HTTP 401, the alternative cites the
receipt and the username field expected by the public login contract.
It tells the actor where the current profile and app password come
from. The existing advisory provided the executable code for those
reads and for binding the returned token.

We replayed and scored all 57 original AppWorld Dev tasks.
Thirty accepted the replacement at a matched checkpoint and the
other 27 reproduced their archived trajectories and scores. Next-cell
login success fell from 27/30 to 1/30. A protected request to the
affected app eventually succeeded in 27/30 control trajectories and
13/30 advised trajectories. Completion held at 5/57 with one win and
one loss. API attempts fell from 2,700 to 2,092 and model calls rose
from 665 to 952. The first login can depend on multiple observations
and a new session binding. The experiment keeps the AppWorld variant
in the archive.

The local archive is
`/data/lzh/workspace/outputs/research/egab-prerequisite-parameter-20261126.LEDPSSDO`.
It contains the BFCL continuation scripts, native grade summaries,
first-retry audits, normal-entry-point parity check and AppWorld
review. BFCL later results (local archive: `/data/lzh/workspace/outputs/research/egab-prerequisite-parameter-20261126.LEDPSSDO/affirmative-round5/summary.json`)
· BFCL earlier results (local archive: `/data/lzh/workspace/outputs/research/egab-prerequisite-parameter-20261126.LEDPSSDO/affirmative-round4/summary.json`)
· AppWorld native scores (local archive: `/data/lzh/workspace/outputs/research/egab-prerequisite-parameter-20261126.LEDPSSDO/appworld/audit.json`)
· AppWorld authentication audit (local archive: `/data/lzh/workspace/outputs/research/egab-prerequisite-parameter-20261126.LEDPSSDO/appworld/login-audit.json`)
