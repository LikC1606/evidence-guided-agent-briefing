# When Does Procedural Experience Improve Tool-Using Agents?

Working manuscript, updated 2026-10-21. The prospective study has started: the
ScienceWorld headroom study and a three-repeat weak-level replication are
complete. The title is a research question; this draft reports no established
improvement or general null.

Repository update, 2026-11-10: frozen protocols and available machine-readable
records are indexed in the [experiment collection](../experiments/README.md).
The later 2026-10-27 ScienceWorld and collaboration-system campaigns are
reported separately there; this manuscript retains its 2026-10-21 study scope.

## 1. Introduction

Tool-using agents often encounter related tasks repeatedly. A previous
trajectory can reveal an API constraint, a useful aggregation strategy, or a
way to recover from an execution error. Retaining such knowledge could improve
later decisions without changing model weights. The practical question is how
much this knowledge adds to an agent that already has its native instructions,
tools, documentation, and a realistic opportunity to solve the current task.

Final success alone does not identify that addition. An agent may complete a
task without using the supplied experience. A reminder may produce the same
change as a source-derived procedure. Identical operational content may work
equally well when presented as documentation. A useful procedure may reduce
online work while failing to recover the cost of generating and maintaining
it. These possibilities motivate distinct comparisons rather than a single
memory-versus-no-memory score.

Prior work already studies several parts of this problem. ReasoningBank
extracts memory from successful and failed trajectories. CMP identifies memory
utility through interventions on retrieval and studies limits of transferring
utility estimates. Memory Probe distinguishes retrieval and utilization
bottlenecks. AFTER studies procedural memory and transfer across tasks, roles,
and models. Accordingly, extraction, paired exposure, utilization diagnosis,
and transfer are not sufficient novelty claims for this study. The current
[protocol](protocol.md) records the inspected scope and unresolved overlap.

We plan to study the marginal value of procedural experience with four
conditions: the native agent, a generic operational reminder, source-derived
experience, and the same experience body presented as documentation. Experience
versus native execution measures the total intervention; experience versus a
reminder asks whether it exceeds generic prompting. Experience versus the same
document tests framing. To test the specific procedural content, we will also
compare documentation with the reminder under a common neutral wrapper. We
will keep the native execution contract and
independent task grader, separate source and target families, and measure
acquisition as well as online costs. A second backbone will test whether any
effect survives a stronger native baseline.

The evidence in this draft is narrower than the claim that motivated it, and the
draft now reports a negative result. The original claim — source-derived
procedural experience recovers episodes where the empty-bank host fails, and
compact delivery is what makes the recovery safe — was tested in two
pre-registered batches. The first, a three-repeat replication of the weak-level
headroom gain, did not confirm an experience-versus-empty-bank advantage
(+9.75, 3/9/0, p = 0.25). The second, an enriched-target confirmatory test, did
not confirm the failure-recovery claim either: compact succeeded 16/21 episodes
against the baseline's 10/21, but the target-level difference gives p = 0.125,
one target reverses, and compact lost three baseline successes to model errors.
The descriptive direction is consistent across both runs, and compact costs
fewer tokens than raw, but no correctness improvement is established.
[claim.md](claim.md) records the decision.

## 2. Research Questions

Revised primary question (2026-10-20): does the gain from source-derived
procedural experience depend on baseline headroom when headroom is manipulated
within one model and the experience text is fixed? The design is in the
[headroom protocol](headroom-protocol.md). The questions below are the earlier
framing and become secondary.

Estimand (revised after the confirmatory test, 2026-10-21). The paper reports
the pre-registered target-level average-gain tests and the pre-registered
rescue/break test, and treats them as estimates whose confirmation failed. The
proposed estimands were the rescue rate P(success | baseline failure) and the
break rate P(failure | baseline success) on a frozen failure-enriched set. That
test has run; its pre-registered decision is `not_supported`, so the estimands
are reported as descriptive rather than as a confirmed mechanism. Average score
stays descriptive: it is dominated by ceiling targets and by the host's budget
behaviour. The decision record is [claim.md](claim.md).

1. Does source-derived procedural content improve final task correctness or
   total cost relative to native execution and a generic reminder?
2. Holding the procedure text identical, does its experience framing change
   adoption or outcomes?
3. Which effects survive new task families, stronger models, and the full cost
   of obtaining and maintaining the experience?

## 3. Experimental Design

The [draft protocol](protocol.md) defines the arms, source boundaries, outcomes,
cost ledger, inference units, and decisions required before execution. The
primary experiment uses full tasks from identical initial state. Shared-prefix
continuation is a separately reported mechanism diagnostic.

An unfunded structural-source pilot now has an executable configuration and
deterministic preflight. The [published-baseline parity review](reasoningbank-parity.md)
identified that it also changes source context, outcome reflection, retrieval,
and presentation. It cannot stand in for a ReasoningBank baseline. A separate
offline component now prepares public-source model judging and successful/failed
extraction with the author's prompt constants. Semantic source-query retrieval,
persistent memory, live request binding, and a new plan remain to be completed.
The main-study method, backbones, minimum useful effects, sample size, and campaign
budget are not frozen. No confirmation data have been used for these decisions.

## 4. Existing Development Evidence

The [development table](results/development.md) reconstructs an earlier
four-condition AppWorld diagnostic from raw provider receipts, public actions,
and independent final-state score aggregates. It contains eight continuations
on two previously inspected tasks, with one run per task and arm. All passed.
Source experience had the same aggregate model/API count as native no memory
and used 154 more continuation tokens. The ordinary-document condition and
experience condition shared the same procedure body.

These observations establish neither a population-level null nor a transferable
benefit. One target was a same-source-scenario development exception. Provider
sampling was not controlled, and the recorded costs omit several lifecycle
stages. The table motivates a prospective design; it is not the main result of
the proposed paper. Older FIRE and authored scientific diagnostics remain
separate evidence and are not pooled with these continuations.

## 5. Prospective Results

The ScienceWorld headroom study is complete (108 of 108 episodes, one model,
one episode per cell); see the [headroom result](headroom-result.md). The
`mid` gain is an artifact of baseline length stops. The `weak` `egab` gain
survives removing them and is absent for the same item in raw format, but no
exploratory test is below p = 0.08.

A three-repeat weak-level [replication](headroom-replication.md) (108 episodes)
did not confirm the experience-versus-empty-bank gain: +9.75 mean best score,
3 wins / 9 ties / 0 losses, three nonzero target differences, exact p = 0.25 —
the design's floor at k = 3. The replication's baseline scored 15.7 points
higher than the original weak draw (headroom 11.7 versus 27.4), and nine of
twelve targets were at the baseline ceiling in all three repeats. The
compact-versus-raw contrast did replicate: +15.06, 6/6/0, p = 0.031.

Read by baseline outcome, the four headroom runs give an exploratory pattern.
Of 15 episodes in which the baseline failed, compact experience recovered 14;
of 56 baseline successes, it broke 2, both host-budget terminations (one
per-request stop, one exhausted token allowance). The same comparison for raw
gives 6 rescues and 7 breaks, four of which are model-error failures. Excluding
every pair with a per-request stop leaves 9/10 rescues and 1/55 breaks for
compact, and 3/10 and 6/55 for raw.

| Arm | Rescues / baseline failures | Breaks / baseline successes |
| --- | ---: | ---: |
| compact | 14 / 15 | 2 / 56 |
| raw | 6 / 15 | 7 / 56 |

The 20261019 batches corroborate this pattern (compact recovered two of three
genuine baseline failures across them) and mark its boundary: in the transfer
batch raw and compact both succeeded 6/6 while compact used 45% more tokens, so
the format conclusion holds only where the host fails often enough for delivery
to matter. This pooling motivated the pre-registered confirmatory test; the
pattern did not survive it.

The [confirmatory test](confirmatory-protocol.md) screened 12 unused variations
and kept the seven whose empty-bank baseline failed at least one of three
repeats, then ran all three arms on those targets (63 episodes). Compact
succeeded 16/21 episodes, raw 13/21 and baseline 10/21; the target-level
compact-minus-baseline difference is +21.19, 5 wins / 1 tie / 1 loss, exact
p = 0.125, with genetics/455 below baseline. Compact rescued 9/11 baseline
failures and broke 3/10 baseline successes, all model errors; raw rescued 8/11
and broke 5/10. The pre-registered decision is `not_supported`: the rescue rate
(0.82) met its 0.75 threshold, but p > 0.05, one target reversed, and compact's
model-error breaks were not zero. The
[result page](failure-recovery-confirmatory.md) has the full table.

The earlier AppWorld results are not collected. Planned main tables cover task
correctness by arm and backbone, complete lifecycle costs at explicit reuse
counts, family-level transfer, and
publicly observable adoption. Report stopped and missing runs with their
planned denominators.

## 6. Limitations

Nearest-work coverage is incomplete. The existing pilot has only two known
development tasks, and its all-correct outcomes do not provide a useful estimate
of correctness headroom or population variance. A full-task four-arm launcher
is now available, but its structural memory variant removes substantial source
information and is not a faithful published baseline. Offline source-context
preparation has no prospective efficacy evidence. A narrower claim is required if a second
environment or adequate confirmation coverage is unavailable.

## 7. Conclusion

Source-derived procedural experience did not show a confirmed correctness
benefit in this study. The published weak-level headroom gain did not replicate
(+9.75, 3/9/0, p = 0.25), and the failure-recovery pattern that replaced it
failed its pre-registered confirmatory test (p = 0.125; three compact
model-error breaks; one target below baseline). What remains is descriptive:
compact succeeds more often than the baseline on failure-enriched targets
(16/21 versus 10/21) and breaks fewer baseline successes than raw (3/10 versus
5/10), while using fewer tokens than raw on the same item (4.57M versus 8.94M
in the replication). The host's failure rate dominates score averages: the same
model and temperature produced baselines 15.7 points apart.

The honest conclusion is that the intervention's value is not established. The
two pre-registered decisions are both negative, and the remaining positive
statements are conditional on a non-random failure stratum and on one model, one
environment and one experience item per target. A stronger test would need more
separating targets, not more repeats: with seven targets the exact sign-flip
test cannot absorb a single reversal, and one target reversed.
