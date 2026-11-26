# Feedback when the executor receives only part of a reply

The adviser reports the gap between the operations visible in the
Agent's reply and those delivered to the executor. It asks the Agent
to check the returned result and submit a remaining operation separately
if needed. It neither queues operations nor requests an extra decision.

In AppWorld, the adapter matched the executed first Python cell and
checked for subsequent valid Python blocks with explicit API calls.
It required a successful native receipt from the executed cell and
skipped terminal records and execution exceptions. In BFCL, the
adapter checked that the text recovery layer had delivered one of
multiple distinct calls conforming to the currently exposed schemas.
It skipped explicit failures from that call. Both adapters used
the same feedback function and issued one note per episode.

| Complete original suite | Verified continuations | Native passes in matched episodes | Native passes over the full suite | Wins / losses |
| --- | ---: | ---: | ---: | ---: |
| AppWorld Dev | 45/57 | 4 → 4 | 5 → 5 | 2 / 2 |
| BFCL Multi-Turn | 29/800 | 5 → 5 | 177 → 177 | 2 / 2 |

The native controls come from the existing EGAB archives. AppWorld
replayed all tasks and reproduced the complete scores for the 12
untriggered episodes. BFCL regraded all 58 matched outcomes and used
the unchanged archived scores for the 771 untriggered episodes. New
inference used Qwen2.5-7B-Instruct on physical GPU 0.

Among the 27 AppWorld checkpoints with an omitted endpoint that did
not appear in the executed block, the next cell attempted such an
endpoint in 19 control and 16 advised episodes. Those attempts produced
an HTTP 2xx response in 16 control and 12 advised episodes. Across
the full split, API attempts rose from 2,700 to 3,650 and model calls
from 665 to 815. Full scenarios rose from zero to one of 19. Both
additional passing tasks came from the same scenario.

In BFCL, the next decision sent an exact previously omitted call
in 14/29 episodes in each arm. A more restrictive scan for entirely
undispatched replies with two or more distinct valid calls and no
other tool tags found no matches in the 800 archived episodes.

The feedback stays in the experiment archive. Both benchmarks
had the same task completion totals and the note increased AppWorld
execution cost.

AppWorld native grades and replay audit (local archive: `/data/lzh/workspace/outputs/research/egab-partial-action-dispatch-20261125.1bF6lvj7/appworld-audit.json`)
· AppWorld next-decision audit (local archive: `/data/lzh/workspace/outputs/research/egab-partial-action-dispatch-20261125.1bF6lvj7/appworld-local.json`)
· BFCL matched results (local archive: `/data/lzh/workspace/outputs/research/egab-partial-action-dispatch-20261125.1bF6lvj7/dispatch-bfcl/summary.json`)

## Citing the one omitted operation

The second version names the omitted operation if there is exactly one
distinct omitted operation name and it differs from the delivered
operation. The Agent sees the available result and decides whether
it needs the omitted operation. This comparison uses the same original
archives and scorers and scans both full suites.

| Complete original suite | Verified continuations | Native passes including untouched tasks | Wins / losses |
| --- | ---: | ---: | ---: |
| AppWorld Dev | 9/57 | 5 → 4 | 0 / 1 |
| BFCL Multi-Turn | 6/800 | 177 → 177 | 0 / 0 |

The next AppWorld cell attempted the omitted endpoint in six original
and five advised episodes. Five original and three advised episodes
received a successful response. API attempts went from 2,700 to 2,363,
while model calls went from 665 to 720. The BFCL whole-task grade
and whether the next decision sent an exact omitted request agreed
at all six matched checkpoints. The next decision sent such a
request in four cases in each arm.

AppWorld audit (local archive: `/data/lzh/workspace/outputs/research/egab-missing-action-receipt-20261125.tKTY6YPw/appworld-audit.json`)
· AppWorld next-decision audit (local archive: `/data/lzh/workspace/outputs/research/egab-missing-action-receipt-20261125.tKTY6YPw/appworld-local.json`)
· BFCL audit (local archive: `/data/lzh/workspace/outputs/research/egab-missing-action-receipt-20261125.tKTY6YPw/dispatch-bfcl/summary.json`)

We also checked replies that explicitly name one intended tool in
prose without sending a call. A narrow prose pattern found three
BFCL episodes with a named tool declared at the time. It found no
matches in the AppWorld Dev, ToolHop, SciBench, or BixBench Python
objective archives. We did not add a replay variant for those cases.
Coverage audit (local archive: `/data/lzh/workspace/outputs/research/egab-missing-action-receipt-20261125.tKTY6YPw/intended-lookup-audit.json`)
