# AppWorld Dev receipt ablation and selective review

On all 57 original AppWorld Dev tasks, a page-gap signal raised task goal
completion from 32 with request counts to 41 with the same review schedule.
The app-level write/read signal alone scored 31. Reviewing only when an
observed full page had an unchecked successor scored 42 with page gaps and
31 with counts alone under the same trigger.

The audit covers 513 native grades from 19 scenarios in each of nine arms.
The [earlier comparison](appworld-agent-commit-dev-20261119.md) supplies
228 of those grades. Five new runs supply the remaining 285. There were no
infrastructure errors. All arms use the same original tasks, initial states,
native evaluator, guided ReAct prompt, and Qwen3.5-27B BF16 checkpoint with
thinking disabled, temperature zero and seed 42. Each has up to 30 model
turns, 1,536 generated tokens per turn, 800 API attempts per episode and
200 per executed cell. The review arms replay the guided ReAct prefix through
the proposed cell at the first checkpoint. Its cost counts toward the episode
budget. The two official test splits in the frozen study evaluate a different
policy. All results below are exploratory Dev results.

## Which signal helps?

The first review can occur before a documented application write or native
completion. The actor reads the same general review instruction across arms.
Adding either signal changes only the receipt fields sent alongside the request
counts. All five arms with this review schedule had the same first checkpoint,
33 at a write and 23 at submission. One task did not reach a checkpoint.

- The **page-gap signal** shows the endpoint and request scope for a full
  page whose successor has not been observed in that scope. A successor can
  be empty, or the task can require only the records already seen.
- The **write/read signal** lists apps with no successful read after their
  last successful write. A later read may concern a different record.

Page gaps with counts beat counts alone on 10 tasks and lost on one
(+15.79 percentage points, descriptive 95% interval [1.75, 33.33]). The
write/read arm wins one and loses two against counts (−1.75 points,
[−7.02, 3.51]). Adding write/read information to the page-gap arm changes
one success to a failure. These comparisons identify the useful receipt
field for this actor on Dev and include the change in input length.

## What changes when review is selective?

The selective rule considers receipts across apps. It holds a proposed
write or completion only when there is a page gap and at least two model
turns remain after the proposal. It reviews at most once per stage. The
three selective arms use the same first checkpoint on every task. They
review 25 tasks, 17 first at a write and eight at submission. The other 32
replay the guided ReAct decisions, observations, and task grades. We ran the
selective page-gap arm after inspecting the pagination ablation.

| Agent policy | Task completion | Scenario completion | Cross-app tasks | Cross-app scenarios | Reviews | Model calls | Native API calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Guided ReAct | 32/57 | 8/19 | 11/21 | 2/7 | 0 | 689 | 2,722 |
| Review | 32/57 | 7/19 | 12/21 | 2/7 | 89 | 790 | 2,833 |
| Review with counts | 32/57 | 8/19 | 11/21 | 2/7 | 91 | 788 | 2,629 |
| Review with counts and write/read | 31/57 | 7/19 | 11/21 | 2/7 | 89 | 782 | 2,733 |
| Review with counts and page gaps | 41/57 | 10/19 | 14/21 | 3/7 | 91 | 828 | 3,032 |
| Review with full receipts | 40/57 | 10/19 | 14/21 | 3/7 | 90 | 834 | 2,896 |
| Selective review with counts | 31/57 | 8/19 | 10/21 | 2/7 | 42 | 744 | 2,727 |
| Selective review with full receipts | 41/57 | 11/19 | 13/21 | 3/7 | 41 | 787 | 3,056 |
| Selective review with counts and page gaps | **42/57** | **11/19** | **14/21** | **3/7** | 41 | 786 | 3,069 |

Task completion requires passing every native check. Scenario completion
requires passing all three variants. The cross-app partition uses the
benchmark's required-app labels. Reviews count held cells and can occur
twice in an episode.

Selective review with page gaps beats selective review with counts on 11
tasks with zero losses (+19.30 points, [5.26, 35.09]). In the cross-app subset
it wins four with zero losses (+19.05 points, [4.76, 38.10]). Six of the 11
wins come from two Spotify scenarios. All four cross-app wins involve Phone
and Venmo. In two variants requesting payment reminders, the counts arm
stops after one payment list request and sends no reminders. With page gaps,
the actor makes 16 and 19 list requests and sends seven and 16 reminders,
respectively. It passes all native checks in both episodes. The intervals use
10,000 paired scenario resamples on Dev and describe one backbone and seed.

Selective review with page gaps wins one task with zero losses against always
reviewing with the same receipt (+1.75 points, [0.00, 5.26]). The policies
agree on all 21 cross-app outcomes. The single win is a file organization
task. With no page gap, the selective policy executes the guided actor's
successful trajectory. Always reviewing changes the trajectory and fails one
native check. With full receipts, selective review wins two tasks and loses one
against its always-review counterpart. It loses one cross-app success.

## Cost

Selective review with page gaps reduces reviews from 91 to 41 compared with
always reviewing with page gaps. It uses 42 fewer model calls (5.07%) and
453,128 fewer prompt tokens (6.43%), with 37 additional native API calls
(1.22%). Against selective review with counts, it uses 42 additional model
calls and 342 additional APIs. These comparisons measure actual policy cost,
including the reads and writes chosen by the actor. The table includes replayed
prefix usage. The number of newly generated turns is recorded in the JSON.

| Agent policy | Prompt tokens | Generated tokens | Episodes unfinished at turn cap |
| --- | ---: | ---: | ---: |
| Guided ReAct | 5,467,863 | 95,899 | 1 |
| Review | 6,572,607 | 111,717 | 2 |
| Review with counts | 6,618,442 | 121,723 | 2 |
| Review with counts and write/read | 6,522,809 | 120,791 | 2 |
| Review with counts and page gaps | 7,043,930 | 117,452 | 2 |
| Review with full receipts | 7,144,579 | 122,778 | 3 |
| Selective review with counts | 6,155,622 | 106,554 | 2 |
| Selective review with full receipts | 6,629,602 | 121,426 | 2 |
| Selective review with counts and page gaps | 6,590,802 | 111,292 | 1 |

All episodes stayed below the API attempt cap. The audit checks the baseline
prefix at each first checkpoint, review eligibility and message content from
the receipts, native scores, and the turn, token and API ledgers.

[Audited JSON](appworld-agent-selective-dev-20261119.json) ·
[Audit script](../analysis/appworld_commit_results.py) ·
Archived trajectories and drivers (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/dev-receipt-ablation-v1`)
