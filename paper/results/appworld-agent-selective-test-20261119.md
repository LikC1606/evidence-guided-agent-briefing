# Selective page review on both official AppWorld test splits

Selective review with pagination receipts completes 130 of 168 Test
Normal tasks and 228 of 417 Test Challenge tasks. Selective review with
request counts completes 113 and 202 under the same gate. The paired
gains are 10.12 and 6.24 percentage points. The native scorer graded all
2,340 episodes across four policies, with no infrastructure errors.

All policies use unchanged AppWorld 0.1.0 tasks, initial states and native
tests with AppWorld 0.1.3.post1. They share Qwen3.5-27B BF16 with thinking
disabled, seed 42, the guided ReAct prompt, and budgets of 30 model turns,
1,536 generated tokens per turn, 800 API attempts per episode and 200
tracked requests per executed cell. The policy and controls were frozen
from the official Dev experiments before the new test runs. The earlier
automatic-read study used a different prompt and included limited inspection
of its test traces. This report uses aggregate test results. [Frozen
protocol](../../research/appworld-selective-eval.md) · [Dev comparison](appworld-agent-selective-dev-20261119.md)

The selective gate holds a proposed application write or completion if a
successful list request filled a page and the same request scope lacks its
successor. It can hold one cell per stage, with at least two model turns
remaining. The same actor chooses what to do next. The counts arm receives
the pending cell, request counts by endpoint and status, and the review
instruction. Pagination receipts add the affected endpoints and scopes,
recent page sizes and indices, and unchecked successors. The two arms
replay the same observations through the first checkpoint. On Normal and
Challenge, this checkpoint occurs in 115 and 321 tasks. The other 53 and
96 tasks replay Guided ReAct through termination and match its grades.

| Split and policy | Tasks completed | Scenarios completed | Cross-app tasks | Cross-app scenarios |
| --- | ---: | ---: | ---: | ---: |
| Normal, Guided ReAct | 117/168 | 31/56 | 56/90 | 14/30 |
| Normal, selective counts | 113/168 | 29/56 | 51/90 | 11/30 |
| Normal, always review with page gaps | 130/168 | 35/56 | 61/90 | 15/30 |
| Normal, selective review with page gaps | **130/168** | **35/56** | **61/90** | **15/30** |
| Challenge, Guided ReAct | 203/417 | 52/139 | 124/261 | 34/87 |
| Challenge, selective counts | 202/417 | 51/139 | 123/261 | 32/87 |
| Challenge, always review with page gaps | 226/417 | 60/139 | 135/261 | 35/87 |
| Challenge, selective review with page gaps | **228/417** | **60/139** | **138/261** | **36/87** |

Task goal completion requires passing every native terminal check. Scenario
goal completion requires completing all variants. The cross-app subset uses
the native metadata's required application count. Each interval below uses
10,000 paired scenario resamples and describes variation across scenarios
with the shared backbone and seed.

| Selective page gaps versus | Normal wins / losses | Normal change in task completion, pp [95% interval] | Challenge wins / losses | Challenge change in task completion, pp [95% interval] |
| --- | ---: | ---: | ---: | ---: |
| Selective counts | 18 / 1 | +10.12 [3.57, 17.86] | 29 / 3 | +6.24 [3.12, 9.59] |
| Guided ReAct | 17 / 4 | +7.74 [1.19, 15.48] | 31 / 6 | +6.00 [2.64, 9.59] |
| Always review with page gaps | 1 / 1 | 0.00 [−1.79, 1.79] | 5 / 3 | +0.48 [−0.72, 1.92] |

Compared with selective counts, selective page receipts improve cross-app
task completion by 11.11 points on Normal (11 wins, one loss, interval
[2.22, 22.22]) and 5.75 points on Challenge (17 wins, two losses, interval
[1.92, 9.96]). The receipt also raises scenario completion by 10.71 and
6.47 points on the full splits. Against always reviewing with the same
receipts, the intervals for task completion include zero on both splits.

| Split and policy | Reviews | Model calls | Input tokens | Generated tokens | API attempts | Rejected by cell cap | Unfinished at turn cap | At episode API cap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal, Guided ReAct | 0 | 2,160 | 18,164,930 | 232,540 | 4,361 | 0 | 0 | 0 |
| Normal, selective counts | 209 | 2,389 | 20,958,575 | 259,057 | 4,366 | 0 | 2 | 0 |
| Normal, always review with page gaps | 301 | 2,521 | 22,498,135 | 280,602 | 4,963 | 1 | 2 | 0 |
| Normal, selective review with page gaps | 198 | 2,420 | 21,419,317 | 269,390 | 5,032 | 1 | 2 | 0 |
| Challenge, Guided ReAct | 0 | 7,420 | 74,798,534 | 737,866 | 12,191 | 117 | 45 | 0 |
| Challenge, selective counts | 558 | 7,915 | 81,751,388 | 804,254 | 12,582 | 4 | 49 | 0 |
| Challenge, always review with page gaps | 721 | 8,242 | 86,476,075 | 851,776 | 15,125 | 123 | 60 | 0 |
| Challenge, selective review with page gaps | 544 | 8,059 | 84,509,794 | 825,788 | 15,897 | 123 | 56 | 2 |

Compared with always reviewing with the same receipts, selective review
reduces the number of held cells by 103 on Normal and 177 on Challenge.
Total model calls fall by 101 (4.0%) and 183 (2.2%), and API attempts rise
by 69 (1.4%) and 772 (5.1%). Compared with selective counts, page receipts
add 31 and 144 model calls, and 666 and 3,315 API attempts. Model costs
include replayed prefix usage. The episode ledger charges API attempts
before native per-cell checks. The rejected attempts shown in the table
consume episode budget and are blocked before dispatch.

Each task uses the same inference server across policies. The initial
Guided ReAct run used one H200. The coordinator moved the remaining work
to two replicas with identical model weights and vLLM settings, carried
over 111 completed grades, and replayed 323 recorded model turns from
44 unfinished prefixes. The audit checks official coverage, native
grades, model and API ledgers, the matched prefix, checkpoint eligibility,
and the receipt message. [Normal audit](appworld-agent-selective-normal-20261119.json) ·
[Challenge audit](appworld-agent-selective-challenge-20261119.json) ·
[Audit script](../analysis/appworld_commit_results.py) ·
Run archive (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/selective-eval-v1`)
