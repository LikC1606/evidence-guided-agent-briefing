# AppWorld agent development results

All five policies completed native scoring on the original AppWorld Dev
split of 57 tasks and 19 scenarios. The policies share the official
task instructions, initial state, APIs, ReAct prompt, and Qwen3.5-27B
BF16 without thinking. Task Goal Completion (TGC) requires every native
test to pass. Scenario Goal Completion (SGC) requires all variants in a
scenario to pass. Costs include the shared ReAct prefix. The initial
ReAct launch used an unavailable image tag for 25 tasks. Those tasks were
rerun with the built image before any actor in those cases had started.

| Policy | TGC | SGC | Model calls | Native API calls |
| --- | ---: | ---: | ---: | ---: |
| ReAct | 17/57 | 4/19 | 712 | 2,790 |
| Generic review | 22/57 | 5/19 | 750 | 2,962 |
| Targeted review | 22/57 | 5/19 | 759 | 2,857 |
| Automatic reads | 23/57 | 6/19 | 746 | 3,023 |
| Automatic reads with reuse | 23/57 | 6/19 | 750 | 3,053 |

The four review policies see the same first eligible action in 14 tasks,
nine before an application write and five before final submission.
Targeted review wins one task and loses one against generic review. Each
automatic read policy gains one task against generic review with no
losses, a change of +1.75 percentage points with a scenario bootstrap
interval of [0.00, 5.26]. This interval describes one development split
and a fixed backbone. The improvements over ReAct are concentrated in
two Spotify scenarios. In one of the added successes, the actor follows
20 artists after reading additional song and album pages compared with
11 for generic review. In the other, it recomputes a distinct song count
after reading more of the song library.

All 285 development episodes called the native completion API. The
native scorer still rejected 40 of the 57 ReAct episodes and 34 of the
57 episodes in each automatic read policy. No model response reached the
output cap and no episode exhausted its API attempt budget.

The live reuse policy hits its buffer 40 times after 75 runtime reads.
Its live native request count is 30 higher than for automatic reads
alone because the sampled continuations issue different tool calls. To
isolate reuse from generation differences, the 14 automatic read
continuations were reexecuted with the same actor cells and reuse
enabled. The actor observations and native scores matched for all 14.
The replay reduced native API calls from 534 to 502, including prefix
costs. The replay estimates savings for fixed actor code.

[Machine-readable results](appworld-agent-dev-20261119.json) ·
[Fixed continuation replay](appworld-agent-reuse-replay-20261119.json) ·
[Evaluation protocol](../../research/PROTOCOL.md)
