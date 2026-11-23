# Reusing previously read pages in AppWorld

Reusing pages already read by the selective pagination agent saves 449
native API dispatches across all 585 original AppWorld test tasks
(2.16%). Fixed actor replay matches the original 130/168 Normal and
228/417 Challenge task completions, as well as every per-task native
check count. All 57 original Dev tasks also pass the equivalence audit.

| Official split | Tasks completed | Logical API attempts | Rejected by cell cap | Native dispatches, original | Native dispatches, reuse | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dev | 42/57 | 3,069 | 0 | 3,069 | 3,010 | 59 (1.92%) |
| Test Normal | 130/168 | 5,032 | 1 | 5,031 | 4,910 | 121 (2.41%) |
| Test Challenge | 228/417 | 15,897 | 123 | 15,774 | 15,446 | 328 (2.08%) |

At least one page was reused in 15 Dev, 35 Normal, and 55 Challenge
episodes. On Dev, 36 hits occurred after a held proposal and before the
next application write, if any. On Challenge, the 328 saved dispatches
cover 42.5% of the 772 extra dispatches relative to the archived
always-review arm. That arm used the original runner with reuse disabled.
[Original selective comparison](appworld-agent-selective-test-20261119.md)

The runner saves successful list responses from documented paginated
GETs. It serves them on matching app, endpoint, path, arguments and
page position until a write or a read that could change state clears
the cache. A hit spends one episode API attempt and goes through the
same native per-cell tracker. The HTTP client counts each dispatch.
The original dispatch counts are the archived attempts less the
requests rejected before dispatch by the per-cell cap. In every replay
cell, that count equals measured dispatches plus cache hits.

Each replay loads the original state and uses the recorded Qwen3.5-27B
responses at the same turns. Across 642 episodes, the actor transcript,
review decisions, logical API ledger, native request log and grades
match the originals. The replay measures dispatch costs for these
recorded actions. The older automatic-read replay also matches all 14
triggered Dev trajectories and reproduces its 32 saved dispatches.

[Aggregate audit](appworld-agent-observed-pages-20261119.json) ·
[Frozen protocol](../../research/appworld-observed-page-replay.md) ·
[Replay script](../analysis/appworld_agent_replay.py) ·
Run archive (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/observed-page-replay-v1`)
