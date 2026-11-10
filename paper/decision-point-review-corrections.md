# Decision-Point Review: corrections and current interpretation

Updated 2026-11-10 after a source and statistics audit. This note corrects the
interpretation of the frozen
[English manuscript](../artifacts/research-records/scienceworld-feedback-verified-20261021/PAPER-en.md),
[Chinese manuscript](../artifacts/research-records/scienceworld-feedback-verified-20261021/PAPER.md)
and [claim record](../artifacts/research-records/scienceworld-feedback-verified-20261021/CLAIM.md).
Those historical files remain byte-identical. No new model runs or experimental
results are introduced here. This branch is separate from the 2026-10-21
[main manuscript](manuscript.md) and its negative confirmatory decisions.

## What was actually delivered

The English manuscript's §3.1 and Appendix A.1 say that six workflow summaries
are concatenated into a first-turn briefing. The executed runtime instead
selects **at most one** applicable workflow from the bank, reevaluates it on
each actor call, and injects it while delivery is active. Native interaction
feedback can pause the historical advice and focus the current feedback.
The six summaries are the bank's six task-family items, not six items delivered
together to each task.

The frozen [implementation note](../artifacts/research-records/scienceworld-feedback-verified-20261021/IMPLEMENTATION.md)
already records this at lines 27–30: advice is reselected every call and the old
`retained_brief` wrapper is dead code. The one-item limit is implemented by
[`select_operation`](../scripts/operation_memory.py); the
[ScienceWorld adapter](../scripts/scienceworld_operation_adapter.py) keeps
`retained_brief` empty and uses feedback-aware delivery. In the external
`run-arbitrate/episodes/h050-weak-reviewg-r3/memory-events.jsonl`, lines 2, 6, 10
and 14 record delivery of the same genetics item on actor calls 1, 2, 3 and 4.
These raw receipts are external to the bundled historical manuscript.

The workflows are **authored procedures bound to independent training traces**.
The external build source
`scienceworld-egab-baseline-20261019/build_experiment.py` names this explicitly
and stores the procedure text in `PROCEDURES` before binding source event IDs.
Source correspondence does not establish automatic learning, semantic validity
or transfer utility. Authored content is not evidence of test leakage; no such
leakage is established by this audit. Its preparation effort and additional
task-family information are part of the intervention.

The commit re-ask strategy is unchanged: if the new answer is still a
`focus on` action, the host executes the original action. This is the stated
policy in §3.2, not an implementation discrepancy.

## What the comparisons support

In the interleaved three-arm batch, baseline succeeds in 11/35 episodes, the
complete system in 22/35 and the workflow-only arm in 21/35. The complete
system's advantage over baseline does not identify an incremental review effect.
The observed complete-system versus workflow-only difference is one success;
it establishes neither an improvement from review nor equivalence of the two
designs. Describing the components as coupled does not resolve this comparison.

The two batches' task-level system-versus-baseline tests both give p = 0.125.
The reported cell-level McNemar values, p = 0.013 and p = 0.035, should not be
presented as confirmation across 35 independent tasks: the cells contain seven
repeats of each of five task variants. Repeat indices align independent runs,
without controlled shared randomness. Their rescue/break counts describe that
alignment, not a counterfactual rescue of the same realized trajectory.

The later [13-target result](../artifacts/research-records/scienceworld-13target-20261027/RESULT.md)
also leaves the review increment unresolved. Its primary workflow-only minus
baseline best-score test gives p = 0.461. The secondary review minus baseline
test gives p = 0.254; **review minus workflow-only gives mean best-score gain
+4.06, W/T/L 4/3/5, p = 0.727**, using the target-level exact two-sided sign-flip
test on 12 paired targets after excluding `s009` for an infrastructure error.
These are score tests, not binary success-rate tests. Episode totals are 22/39
baseline, 25/39 workflow-only, and 28 review successes among 39 planned episodes
or 38 valid episodes. The post-hoc positive non-ceiling subgroup is exploratory.

## Compute and feedback quality

The frozen manuscript reports 89.5 versus 77.7 model calls and 428k versus
348k tokens per episode for the complete system and baseline, about +15% calls
and +23% tokens. Similar costs for successful and failed episodes do not rule
out a benefit from additional computation. The current experiments lack an
equal-budget neutral re-ask or actor-only control. The retry also explicitly
encourages gathering missing evidence, so the effect of evidence content is not
separated from that instruction.

The feedback audit covers **reviewx**, not the final **reviewg** arm. Its 7.5%
verbatim-match rate for quoted observations measures exact text matching; the
remaining 92.5% includes paraphrases as well as potentially unsupported claims
and must not be called a hallucination rate. Verb overlap with the next action
is likewise not proof of causal adoption. Semantic support and harmful feedback
in the final arm remain unmeasured.

In the executed weak condition, the actor still receives the current public
look/inventory snapshot; receipts-only history omits earlier snapshots, not the
current one. The reviewer receives clipped explicit action receipts without that
separate current snapshot. This input difference limits interpretation of
statements that evidence is missing; the present audit does not establish how
often it caused an erroneous review.

## Current claim

The tested combination has a descriptive success advantage over the empty-bank
baseline on the five genetics variants. It does not yet establish that
decision-point review adds benefit beyond the same authored workflow, that
feedback timing rather than its other changes explains the result, or that the
system improves efficiency at matched computation. Confirming any review-specific
claim requires a prespecified comparison against the identical workflow-only
system, with matched budgets and independent held-out task coverage. The recorded
negative and inconclusive results remain part of that assessment.
