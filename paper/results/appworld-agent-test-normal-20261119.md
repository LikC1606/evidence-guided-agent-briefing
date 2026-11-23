# AppWorld Test Normal

All five policies received native grades for the 168 official tasks in
56 scenarios. They shared 29 decision points, 25 before a write and four
at final submission. The 139 tasks that never triggered review had
identical trajectories and outcomes across policies. All 840 grades and
trace call counts match their stored native scores and run summaries.
One ReAct inference request timed out. The replacement run replayed all
16 original model turns, verified the observations, and resumed at the
unreturned request before any of its continuations ran.

| Policy | TGC | SGC | Model calls | Native API calls |
| --- | ---: | ---: | ---: | ---: |
| ReAct | 56/168 | 12/56 | 2,642 | 4,383 |
| Generic review | 57/168 | 12/56 | 2,681 | 4,441 |
| Targeted review | 62/168 | 14/56 | 2,705 | 4,576 |
| Automatic reads | 62/168 | 14/56 | 2,681 | 4,664 |
| Automatic reads with reuse | 62/168 | 14/56 | 2,681 | 4,646 |

Automatic reads with reuse won six tasks and lost one against generic
review, for +2.98 percentage points in TGC (95% scenario bootstrap
interval: −0.60 to 7.74). Targeted review and the two automatic policies
passed exactly the same 62 tasks. The six improvements shared by these
three policies over generic review came from tasks involving one app.
Among the 90 tasks requiring multiple apps, generic review passed 15
while each other policy passed 14. The app counts come from AppWorld's
task metadata.

Both automatic policies issued 139 native follow-up reads. Additional
rows were found on 27 of 29 triggered tasks. On that triggered subset,
reuse and targeted review each passed more native test assertions on
four tasks and tied on 21. In the live reuse run, 34 requests were
served from the acquired responses, and the episode total was 18 fewer
native dispatches than automatic reads alone. The actor made 16 more
API attempts. Reexecuting exactly the same actor
code in all 29 triggered automatic read continuations preserved all
observations and native grades. That fixed replay reduced native calls
from 992 to 955, with 37 hits across 11 tasks. The corrected per-cell
accounting reproduces those results and leaves the original reuse counts
unchanged on this split.

[Machine-readable results](appworld-agent-test-normal-20261119.json) ·
[Grade and trajectory audit](appworld-agent-test-normal-audit-20261119.json) ·
[Fixed continuation replay](appworld-agent-test-normal-replay-20261119.json) ·
[Accounting audit](appworld-agent-budget-audit-20261119.json)
