# AppWorld Test Challenge

Every policy received native grades for all 417 official tasks in 139
scenarios. The four intervention policies shared 112 decision points,
83 before a write and 29 at submission. All five executed the same
trajectory on the other 305 tasks. Six ReAct requests timed out. Each
resumed from a verified prefix with the same model and decoding settings.

| Policy | TGC | SGC | Model calls | Native API calls |
| --- | ---: | ---: | ---: | ---: |
| ReAct | 82/417 | 18/139 | 8,213 | 13,012 |
| Generic review | 85/417 | 19/139 | 8,368 | 13,529 |
| Targeted review | 84/417 | 18/139 | 8,479 | 14,389 |
| Automatic reads | 85/417 | 18/139 | 8,394 | 15,738 |
| Automatic reads with reuse | 83/417 | 18/139 | 8,404 | 15,811 |

The primary paired contrast gives two wins and four losses for reuse
against generic review, or −0.48 percentage points in TGC (95% scenario
bootstrap interval [−1.68, 0.72]). Automatic reads without reuse pass
one more task than targeted review, with four wins and three losses.
Among the 261 tasks involving multiple apps in the benchmark metadata,
ReAct, generic review, targeted review, automatic reads and reuse pass
37, 37, 37, 38 and 36, respectively. Automatic reads retrieve additional
rows on 111 of 112 triggered tasks.

| Policy | Input tokens | Generated tokens | API attempts |
| --- | ---: | ---: | ---: |
| ReAct | 76,476,206 | 715,468 | 13,012 |
| Generic review | 78,819,388 | 735,931 | 13,529 |
| Targeted review | 80,763,079 | 756,824 | 14,389 |
| Automatic reads | 79,400,755 | 758,110 | 15,738 |
| Automatic reads with reuse | 79,555,551 | 762,039 | 16,043 |

The reuse row in both tables counts cache hits against the corrected
per-cell budget. The original reuse run recorded 15,822 native calls and
16,054 attempts. Reexecuting all 112 triggered live trajectories with
the corrected runner reaches the cell limit earlier on three tasks.
Every actor observation and task success flag matches the original run.
Reuse serves 232 requests from prefetched responses and dispatches 73
more native calls than automatic reads alone on the recorded live code.

To measure reuse with the actor's code fixed, we replay all 112
triggered automatic read continuations with and without reuse. With
the corrected runtime, native calls fall from 5,904 to 5,669, including
their shared prefixes. All actor observations and task success flags
match. The number of individual assertions passed differs for one task.
Native rescoring of the byte-identical saved databases reproduces that
variation across Python hash seeds. The task fails in every rescore.

[Frozen run aggregate](appworld-agent-test-challenge-20261119.json) ·
[Grade and trajectory audit](appworld-agent-test-challenge-audit-20261119.json) ·
[Accounting correction and replay](appworld-agent-budget-audit-20261119.json)
