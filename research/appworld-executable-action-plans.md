# Executable action plans on AppWorld

This study follows the [decision to test executable action plans](decisions/0009-study-executable-action-plans.md).
At a pending write or submission, the planner produces a program that reads
AppWorld records and computes exact API arguments. The runtime prepares the
calls before executing any queued write or submission. In the redraft arm,
the actor receives the computed arguments and can inspect the full records in
Python before drafting its next cell. In the review arm, a separate model
call checks the prepared arguments and a rendering of the records. The runtime
applies an approved plan and returns a rejected plan to the actor.

## Frozen comparison with preparation repair and reply reuse

The frozen compatibility run gives the planner public endpoint signatures
and one budgeted repair after a preparation error. It accepts local helpers
and basic date operations. When the reviewer approves a plan, the runner
reuses the next recorded actor reply if the model input matches the execution
arm. The review turn counts toward the same episode ceiling. All three plan
policies use the same recorded planner replies, preparation requests, records,
and proposed API calls for each task.

The comparison uses data version 0.1.0 and the native AppWorld 0.1.3.post1
environment and grader. Each task starts from its official initial state and
shares the first held proposal with the archived pagination-receipt baseline.
All runs use BF16, temperature zero, seed 42, 30 model turns, 1,536 generated
tokens per turn, 800 API attempts per task, and 200 native requests per cell.
Reused turns count against the model budget. All new inference used physical
GPU 0. Dev provides the mechanism diagnostics. Test results are reported as
aggregates over each complete official split.

| Complete official split | Model | Pagination receipts | Execute | Redraft | Independent review |
| --- | --- | ---: | ---: | ---: | ---: |
| Dev | Qwen3.5-4B | 21/57 | 20/57 | 19/57 | 20/57 |
| Test Normal | Qwen3.5-4B | 56/168 | 42/168 | 40/168 | 41/168 |
| Test Challenge | Qwen3.5-4B | 79/417 | 52/417 | 50/417 | 53/417 |
| Dev | Qwen3.5-2B | 0/57 | 0/57 | — | — |

In Dev, 4B reached the first receipt hold in 37 tasks and attempted a plan
in 36. Six tasks produced a prepared plan, five after repair. Compared with
receipts, execution gained one success among the six tasks with prepared
plans and lost two among the 30 tasks that attempted a plan and fell back.
The reviewer made six decisions, approved one terminal submission, and
rejected five. Execution and review had identical native pass flags on all
57 tasks. The native scorer reproduced all 24 grades for the six Dev tasks
whose pass flag differed across any of the four policies.

The offline Dev replay reproduced all six prepared packets. Both plans
that used records from later pages changed their arguments when limited to
the first page. One changed a submitted answer and the other staged six
writes instead of seven. Both original executions failed native scoring.
The first-page comparison recomputes arguments without dispatching or
grading the recomputed calls. Qwen3.5-2B attempted a plan in two tasks and
prepared zero, so this intervention had little opportunity to act at 2B.

| Execution minus control | Test Normal, pp [95% CI] | Test Challenge, pp [95% CI] |
| --- | ---: | ---: |
| Pagination receipts | −8.33 [−16.07, −0.60] | −6.47 [−10.07, −3.12] |
| Redraft | +1.19 [−1.79, +4.76] | +0.48 [−0.48, +1.44] |
| Independent review | +0.60 [−1.19, +2.38] | −0.24 [−1.44, +0.72] |

The intervals use 10,000 paired bootstrap resamples of scenarios and apply
to this single generation seed. Against receipts, execution gained 10 and
lost 24 tasks on Normal, and gained 7 and lost 34 on Challenge. Normal
yielded 19 prepared plans among 115 tasks that attempted preparation.
Challenge yielded 22 among 271. The 41 tasks with a prepared plan across
both splits had five gains and six losses versus receipts. The 345 tasks
that attempted planning without preparing calls had 11 gains and 52
losses. This is an aggregate breakdown by observed plan yield. The
policy-level effect combines planner and repair turns, preparation calls,
feedback after a failure, and the actor's continuation. Separating those
effects would require a matched intervention that varies one at a time.

Across both tests, the reviewer approved 21 packets and rejected 20.
Three approvals ended the episode and the other 18 reused the first
subsequent actor reply. The rejection counts match the summaries.

| Split and measure | Pagination receipts | Execute | Redraft | Independent review |
| --- | ---: | ---: | ---: | ---: |
| Normal scenarios completed | 9/56 | 7/56 | 6/56 | 7/56 |
| Normal model turns | 2,937 | 3,098 | 3,117 | 3,116 |
| Normal API attempts | 6,173 | 5,799 | 5,570 | 5,822 |
| Challenge scenarios completed | 6/139 | 5/139 | 4/139 | 6/139 |
| Challenge model turns | 8,742 | 9,455 | 9,485 | 9,499 |
| Challenge API attempts | 14,225 | 13,677 | 13,468 | 13,533 |

The audit reconciled 2,682 saved native grades, including 699 archived
baseline grades. It checked the shared prefix, matched preparation
and episode costs. Per-arm token totals and detailed counts are in the
aggregate reports.

Frozen protocol and launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/study.md`) ·
4B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-4b-dev-audit.json`) ·
Dev native regrade (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-4b-dev-native-regrade.json`) ·
Dev page replay (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-4b-dev-page-effects.json`) ·
2B Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-2b-dev-recomputed-audit.json`) ·
Test Normal aggregate (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-4b-test-normal-audit.json`) ·
Test Challenge aggregate (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/qwen3.5-4b-test-challenge-audit.json`) ·
[Reproduction commands](appworld-optimization-handoff.md)

## Reserving the planning turns in the receipt trajectory

For each task, count the model turns spent planning and repairing in the
archived execution arm. Reserve that many of the 30 episode turns and
replay the original receipt continuation up to the resulting limit. The
replay keeps the saved actor replies and native calls through the last
retained turn. The native grader scores each changed terminal state.
Episodes that already fit use their saved score.

| Full split | Original receipts | Receipts with turns reserved | Execute | Shortened traces graded in the native world |
| --- | ---: | ---: | ---: | ---: |
| Dev | 21/57 | 21/57 | 20/57 | 4 |
| Test Normal | 56/168 | 54/168 | 42/168 | 21 |
| Test Challenge | 79/417 | 76/417 | 52/417 | 92 |

On the two test splits, 53 of the 58 receipt successes lost by execution
still pass when their saved continuation is charged the planning turns.
The task completion differences for execution against this control are
−7.14 percentage points on Normal and −5.76 on Challenge. The paired
95% scenario intervals are [−14.88, 0.00] and [−9.35, −2.40].
The control quantifies the effect of truncating each fixed trajectory.
Preparing a plan can also change the receipt ledger, the actor's input,
and the sequence of subsequent actions.

[CPU replay script](../paper/analysis/appworld_plan_turn_cost.py) ·
Dev report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/turn-cost-4b-dev/report.json`) ·
Normal report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/turn-cost-4b-test_normal/report.json`) ·
Challenge report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/turn-cost-4b-test_challenge/report.json`)

## Resuming the receipt conversation after preparation fails

If preparation ends without a usable packet, the runtime can
continue from the actor's receipt conversation before planning.
The runtime preserves the tool ledger and charges the original model
turns and API attempts.
At a shared preparation failure, a second live continuation keeps
the planner replies and diagnostics in the actor's conversation. Both
arms replay the same archived actions and planner replies through the
last attempt and regenerate all subsequent actor replies. If preparation
produces a packet or planning is never attempted, the arms replay the
complete original episode. The live retention control was added after
the first comparison of restoration against archived execution on
Normal. Both test arms use a concurrency limit of 18 on physical GPU 0.
Dev uses 12 for restoration and 18 for retention.

In Normal, the restored first actor input matched the preplan
conversation in all 96 restored episodes. It also matched the
corresponding input from the separate receipt archive in 93 episodes.
Only 42 of those 93 regenerated replies matched the archived reply.
Both live arms generate new actor replies starting at the same boundary.
The conversation intervention changes the planner replies, diagnostics,
and resulting prompt length together. The two live runs used the same
service and ran at different times.

| Complete official split | Retain | Restore | Gains / losses | Task difference, pp [95% CI] | Scenarios, retain → restore |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dev | 23/57 | 23/57 | 1 / 1 | 0.00 [−5.26, 5.26] | 4/19 → 4/19 |
| Test Normal | 42/168 | 59/168 | 20 / 3 | +10.12 [4.17, 16.67] | 6/56 → 13/56 |
| Test Challenge | 58/417 | 80/417 | 27 / 5 | +5.28 [2.40, 8.63] | 4/139 → 9/139 |

The audit verified 1,284 native scores across the two live arms.
Generation restarted at the same failure boundary in 30 Dev, 96 Normal,
and 249 Challenge tasks. Scores and trajectories matched the execution
archive on all other tasks. The 95% intervals use 10,000 paired scenario
bootstrap resamples at one generation seed. Relative to the archived
receipt policy, restoration is +1.79 points on Normal [−3.57, 7.74]
and +0.24 points on Challenge [−1.92, 2.40].

Restoration protocol (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/feedback-isolation/study.md`) ·
Live control protocol (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/study.md`) ·
Dev paired report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/dev-paired.json`) ·
Normal paired report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/test_normal-paired.json`) ·
Challenge paired report (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/test_challenge-paired.json`) ·
[Run audit](../paper/analysis/appworld_plan_feedback_results.py)

## Initial Dev comparison

All four arms use the complete original AppWorld Dev split, which contains
57 tasks in 19 scenarios. Each within-model comparison shares the prompt,
seed 42, 30 model calls per task, 1,536 output tokens per call, 800 API
attempts per task, and 200 native requests per cell. Review calls use the same
30-call budget. The 4B reference came from the archived pagination receipt
run. The 2B reference was generated with the frozen runner for this study.
All new inference uses physical GPU 0.

| Policy | Qwen3.5-4B tasks | 4B scenarios | 4B model calls | 4B API attempts | Qwen3.5-2B tasks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pagination receipts | 21/57 | 3/19 | 891 | 2,533 | 0/57 |
| Runtime executes the plan | 21/57 | 3/19 | 957 | 2,300 | 0/57 |
| Actor redrafts from the plan | 18/57 | 1/19 | 966 | 2,379 | 0/57 |
| Independent review of the plan | 20/57 | 2/19 | 964 | 2,294 | 0/57 |

At 4B, automatic execution gained three tasks and lost three against
pagination receipts. Its paired task difference was 0.00 percentage points
with a 95% scenario bootstrap interval of [−7.02, +7.02]. Redrafting changed
the pass flag in five tasks against execution, with one gain and four losses.
Independent review changed three, with one gain and two losses.
The intervals for both comparisons with automatic execution include zero.

The audit verified 37 shared first receipt proposals at 4B. Each plan
arm attempted 36 plans and prepared 10. The same plan code, reads,
materialized arguments and packet digests matched before the three
policies acted. Nine prepared plans used Spotify and one used Venmo.
Seventeen of the 26 preparation failures came from unsupported syntax
or plan helper usage. Qwen3.5-2B reached the first receipt checkpoint
in two tasks and prepared no calls. Its results measure reach and
preparation under this setup.

The 4B reviewer approved six plans and rejected four. Two rejections
came from variants of the same Spotify count task. The three bound
queries had exhausted their pages, and the native scorer accepted the
submitted answers 81 and 95 when the runtime applied them. Both
redrafting and rejection led the actor to submit incorrect answers.
In a playlist selection task, the reviewer spotted the missing song
details. Redrafting and the continuation after rejection both passed
that task. The fourth rejection identified a missing iteration over
artists, and the task failed under all three plan policies.

The frozen runner does not increment its summary rejection counter
for this review mode. The comparison derives the count from the four
decisions in the original trajectories. The review arm regenerated
the actor continuation after all six approvals, despite matching native
dispatches. The arm scores measure end-to-end policies. They combine
review decisions, the review turn budget, and live continuation.
This comparison established the Dev findings about preparation and rejection.

The audits matched 456 native scores to individual trajectories and
checked the shared prefix, plan inputs and budgets. Rerunning the official
grader on the saved end states reproduced all 36 scores in the nine
4B tasks with a changed pass flag across arms.
4B audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plans-20261122.rk1qDoaQ/audit-4b.json`) · 2B audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plans-20261122.rk1qDoaQ/audit-2b.json`) · Audit script (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plans-20261122.rk1qDoaQ/audit_executable_plans.py`) · Frozen run launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-executable-plans-20261122.rk1qDoaQ/run.sh`)
