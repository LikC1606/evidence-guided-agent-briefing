# When Does Procedural Experience Improve Tool-Using Agents?

Working manuscript, updated 2026-10-21. The prospective study has started: the
ScienceWorld headroom study and a three-repeat weak-level replication are
complete. The title is a research question; this draft reports no established
improvement or general null.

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

The resulting paper should establish an empirical finding about when procedural
knowledge changes task performance or total cost, with uncertainty and explicit
transfer limits. Whether that finding supports a useful selection mechanism,
an efficiency result, or a precise boundary remains an experimental question.
This draft does not name a new method before such evidence exists.

## 2. Research Questions

Revised primary question (2026-10-20): does the gain from source-derived
procedural experience depend on baseline headroom when headroom is manipulated
within one model and the experience text is fixed? The design is in the
[headroom protocol](headroom-protocol.md). The questions below are the earlier
framing and become secondary.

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
compact-versus-raw contrast did replicate: +15.06, 6/6/0, p = 0.031. The
replication therefore supports a claim about presentation format, not about a
general benefit of experience over no experience.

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

Reserved for the prospective findings. A final conclusion must follow the
observed content, framing, transfer, and cost contrasts.
