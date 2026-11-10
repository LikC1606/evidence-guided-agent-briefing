# Decision-Point Review: Giving LLM Agents Evidence Feedback When It Matters

(draft v3, 2026-10-22; interleaved three-arm batch: 105 episodes; replication batch: 70 episodes)

---

## Abstract

Injecting experiential briefings into LLM agents improves success on long-horizon
tasks, but continuously feeding evidence feedback during execution is often
ineffective or harmful. We propose **decision-point review**: a review agent
intervenes only at two moments — when the main agent is about to commit an
answer, and when the score has not improved for several steps — with a note of
at most 60 words, and re-asks the commit decision once per commit; if the agent
insists, the commit proceeds and nothing is blocked.

On five ScienceWorld genetics tasks with seven repeats each, an interleaved
same-batch comparison (105 episodes) gives **62.9%** average success for the
optimized system versus **31.4%** for the no-experience baseline; the paired
cell-level comparison is 14 wins to 3 losses (exact McNemar p=0.013). An
independent replication batch (70 episodes) gives the same 22/35 (62.9%) against
37.1% (12 wins to 3 losses, p=0.035). At the task level, the unit the protocol
pre-registered, both batches are positive but not significant (sign test
p=0.125), so we read the evidence as suggestive rather than conclusive.
The review is part of the optimized system rather than a separable add-on;
ablation runs describe its variants without partitioning the effect.

---

## 1 Introduction

On long-horizon interactive tasks such as ScienceWorld, LLM agents often commit
an unsupported answer at the last step: the score looks fine until a final
`focus on` is judged wrong and the episode drops by 100 points. The failure is
**silent** — no parser error, no mid-episode feedback — and it varies across
repeats of the same task even at temperature 0 (see §4.1 on what variance means
here).

A natural remedy is to let a review agent watch the trajectory and tell the main
agent what evidence it still lacks. Our data show that long review notes shown on
every turn are not the answer (6/15 in a small batch, no better than that batch's
baseline); the information itself is not useless — in an offline audit most notes
contained an actionable suggestion and the agent often acted consistently with it
— but the delivery is.

The failure happens at the moment of committing, so the feedback should appear
there. Our method has exactly two triggers: before committing (re-ask once per
commit, no hard block) and at stagnation (one short note after eight steps without
score gain). Feedback is transient, capped, and never rewrites actions.

**Contributions**

1. A decision-point review method: short, transient, bounded, triggered only at
   commit time and stagnation.
2. Two independent 7-repeat batches against a no-experience baseline — an
   interleaved three-arm batch (62.9% vs 31.4%, cell-level p=0.013) and a
   replication (62.9% vs 37.1%, p=0.035) — reported together with the weaker
   task-level test (p=0.125).
3. An ablation in one batch over variants of the optimized system (briefing-only,
   curated briefing, long periodic review) and exploratory runs of the trigger
   variants; all are described, none is used to partition the effect.

---

## 2 Related Work

- **Experience reuse.** ExpeL [3], Agent Workflow Memory [4], and AutoGuide [5]
  distill successful trajectories or workflows into prompts; egab supplies the
  initial briefing used here. On ScienceWorld, CLIN [8] learns from interaction
  memory over episodes and STEP [9] learns planning rules from prior experience;
  our briefing bank plays the same role but is fixed before the episode.
- **Reflection and self-correction.** Reflexion [2] and Self-Refine [7] let a
  model review its own trajectory. Huang et al. [10] show that intrinsic
  self-correction without external feedback can degrade reasoning, which is why
  our reviewer is a separate call with access to the trajectory and why notes
  are bounded.
- **When to intervene.** SAG [11] formulates critique invocation as a step-wise
  value-of-information decision learned from action entropy; a recent study [12]
  shows that a critic with high offline accuracy can still collapse performance
  through disruption of trajectories that would have succeeded. We do not learn a
  gate: our triggers are structural (a parseable commit action; a score plateau),
  and our contribution is the delivery format — a short evidence note, a
  non-blocking re-ask, and transient visibility.
- **Verification before answering.** Chain-of-Verification [13] and process
  supervision [14] also add a verification pass before an answer. We add a
  controlled comparison against a briefing-only arm and measure what the note
  buys over asking again.
- **ScienceWorld** [6] is a long-horizon science reasoning benchmark; genetics
  tasks require designing crosses, reading offspring phenotypes, and then
  committing an answer.

---

## 3 Method

### 3.1 Initial briefing

Following egab, we select six workflow summaries from the experience bank by
task condition and concatenate them (no LLM call, no summarization) into a
compact prompt for the first turn. The briefing describes the first concrete
steps, the evidence to observe, and the main pitfall; it never states the final
answer.

### 3.2 Decision-point review

The reviewer sees the goal and the trajectory so far (the most recent 12,000
characters; each observation clipped to 170 characters) and answers three things:

1. what the agent has actually established (naming the observation);
2. what evidence is still missing for the goal;
3. what single next action would produce that evidence.

The output is requested to be at most 60 words (hard-truncated at 700
characters) and must not state the final answer or which box to choose. The
reviewer is the same model as the agent (deepseek-flash, temperature 0).

**Trigger 1: before commit.** A *commit* is any parsed action of the form
`focus on ...`. For each commit:

- call the reviewer for a short note;
- append the note to the **current turn's user message** (not to earlier turns,
  so notes never accumulate in the history) and re-ask the same decision
  ("if the evidence above is missing, do the evidence-gathering action now;
  reply with exactly one next action");
- if the re-ask still yields `focus on`, execute the original action (no block);
- at most 4 re-asks per episode.

**Trigger 2: stagnation.** After eight consecutive steps in which the native
score does not exceed the best score seen so far in the episode:

- call the reviewer, inject the note into the next turn;
- the note is consumed after one turn;
- at most 4 stagnation notes per episode.

Reviewer failures are skipped silently.

---

## 4 Experimental Setup

### 4.1 Tasks and repeats

Five variants of the ScienceWorld (weak level) genetics family: `h050`, `h051`,
`s007`, `s008`, `s009`, each with seven **repeats** (index-aligned independent
runs), giving 35 task-repeat cells per condition. Temperature is 0, but the
provider is not deterministic: the same prompt can return different actions, and
the same condition changed from 10/15 to 4/15 to 13/35 across batches on
different days. Repeats therefore measure provider nondeterminism, not a
controlled random seed; we pair repeats by index but do not claim a shared
randomization.

### 4.2 Conditions

- **baseline**: no experience, no review.
- **method**: briefing + decision-point review (3.1 + 3.2).
- **briefing-only (egab)**: briefing, no review, at matched n.
- **ablations** (15 cells each unless noted): curated briefing only (collector),
  periodic detailed review every 5 steps (≤120 words, shown again on every
  subsequent step), periodic short review every 8 steps (≤60 words, transient),
  commit-only re-ask, stagnation-only note.

### 4.3 Metrics and protocol

- **Primary**: task success (committing the correct answer).
- **Secondary**: mean steps.
- **Statistics**: paired exact McNemar over cells (two-sided), as pre-registered
  for the paired design; we also report a task-level sign test, because the seven
  repeats of one task are not independent and the protocol's pre-registered unit
  is the task. No multiplicity correction is applied to secondary or exploratory
  contrasts; they are descriptive.
- **Batches**: conditions are compared only within a batch. Baseline and method
  ran interleaved in one batch; the ablation arms come from several later small
  batches, so cross-batch numbers are reported as directional only.
- **Runner versions**: the `runner_sha256` differs across batches (four values
  across five run directories); within the main batch both arms share one runner.

### 4.4 Implementation details

- Concurrency 12. Higher concurrency triggers gateway 429s; a 32-way attempt
  reduced throughput and was abandoned.
- Each episode records full requests/responses, steps, reviewer call counts, and
  feedback text.
- The reviewer is called 5.4 times per episode on average in the main batch
  (2.6 commit re-asks + 2.8 stagnation notes, n=35; the count excludes the retry
  request).
- Cost: the method averages 89.5 model calls and 428k tokens per episode; the
  baseline averages 77.7 calls and 348k tokens (+15% / +23%). Successful and
  failed episodes cost about the same, so the gap is not "more compute wins".

---

## 5 Results

### 5.1 Main experiment: interleaved three-arm batch

We ran 105 episodes in one time window: five tasks × seven repeats × {no-experience
baseline, optimized system, briefing-only ablation}, shuffled so the three arms
interleave within the batch. This is the clean same-window comparison.

| Task | baseline | system | steps (baseline / system) |
| --- | --- | --- | --- |
| h050 | 0/7 (0%) | 4/7 (57%) | 41.7 / 91.0 |
| h051 | 3/7 (43%) | 6/7 (86%) | 65.4 / 64.3 |
| s007 | 5/7 (71%) | 5/7 (71%) | 75.1 / 58.7 |
| s008 | 1/7 (14%) | 3/7 (43%) | 52.9 / 71.1 |
| s009 | 2/7 (29%) | 4/7 (57%) | 91.0 / 79.3 |
| **Average** | **11/35 (31.4%)** | **22/35 (62.9%)** | **65.2 / 72.9** |

Paired: the system uniquely solves 14 cells and the baseline 3 (exact McNemar
**p=0.013**; 95% Wilson intervals 46.3–76.8% and 18.6–48.0%). At the task level
the system wins 4 tasks, ties 1, loses 0 (sign test **p=0.125**).

**Replication.** In an independent 70-episode batch the same system reaches the
identical 22/35 (62.9%) against 13/35 (37.1%) for that batch's baseline; paired
12 wins to 3 losses (exact McNemar p=0.035), task level 4 wins, 1 tie, 0 losses
(p=0.125). The system's count is stable at 22/35 across both batches; the
baseline moves with the time window, which is why all comparisons are made
within a batch.

**Ablation row.** The briefing-only variant included in the interleaved batch
reaches 21/35 (60.0%); the variants are presented as coupled designs, not as a
decomposition of the effect.

![Main results](figures/main-results.svg)

*Figure 1: success rate per task over 7 repeats in the interleaved batch; grey is
baseline, blue is the system.*

### 5.2 Ablation variants (separate small batches)

Additional variants ran in smaller batches (15 cells each) to choose the final
trigger set; they are descriptive and are not compared across batches:

| Variant | Batch | Success | Steps |
| --- | --- | --- | --- |
| baseline | A | 4/15 | 58.7 |
| briefing only (egab) | A | 10/15 | 67.5 |
| curated briefing only (collector) | A | 7/15 | 71.1 |
| periodic detailed, persistently visible (review) | A | 6/15 | 81.4 |
| periodic detailed + curated briefing (reviewx) | A | 4/15 | 63.6 |
| commit-only re-ask | B | 11/15 | 82.4 |
| stagnation-only note | B | 10/15 | 62.9 |
| periodic short, transient | C | 9/15 | 66.2 |
| decision-point review (final method) | D | 13/15 | 81.3 |

Batches: A = `run-study`, B = `run-ablate` (no baseline arm), C = `run-reviewt`,
D = `run-reviewg`. Only A contains a baseline, so the other rows are read against
their own batch's baseline when one exists; none supports a cross-batch claim.

Two practical observations: long, persistently visible periodic reviews were no
better than the baseline in their batch, while short event-triggered variants
were; and either single trigger (commit-only or stagnation-only) reaches most of
the gain, with the stagnation-only variant using the fewest steps.

### 5.3 Feedback quality

An offline audit of the 179 deduplicated notes from the **reviewx** arm (the only
arm whose call logs were audited) found: 176 notes contain an actionable
suggestion, and 78.4% of the following actions contain a verb from the suggestion
(a weak verb-overlap proxy, not proof of adoption). Only 7.5% of the 481 quoted
observations appear verbatim in the trajectory; the other 92.5% are paraphrases
or unsupported citations. **Fidelity is therefore a real limitation**: the notes
are concrete and often followed, but they do not reliably quote the evidence they
claim.

## 6 Discussion and Limitations

1. **Attribution**: review is part of the optimized system, not a separable
   add-on, so we evaluate the system against its no-experience baseline and do not
   claim which component produces the gain; the briefing-only row in §5.2 is an
   ablation, not a decomposition.
2. **Pseudoreplication and multiplicity**: 35 cells are seven repeats of five
   tasks, so the cell-level McNemar overstates evidence; both batches give a
   task-level p=0.125. We ran more than a dozen exploratory arm comparisons
   without correction; only the pre-specified main contrast should be read as
   confirmatory.
3. **Scale**: five tasks, one task family (genetics), one model (deepseek-flash),
   weak level only.
4. **Drift and batches**: with a byte-identical first prompt, the baseline moved
   from 10/15 to 4/15 to 13/35 across windows; all comparisons are within-batch,
   and absolute numbers should not be stitched across days. Runner versions also
   differ across batches.
5. **The re-ask contains a nudge**: it says "if the evidence is missing, gather
   it first", so it is not pure information. A content-free "are you sure?"
   control and a forced-delay control were not run.
6. **Mechanism**: the detailed-review arm differs from the short one in length,
   cadence, and visibility at once; we cannot attribute its weakness to
   visibility alone. Our observations are consistent with the disruption-recovery
   account of critic interventions [12].
7. **Scope**: trigger 1 requires a parseable answer-commit action; tasks without
   such a predicate need a different trigger.
8. **Cost**: +15% calls and +23% tokens in the replication batch; steps rise from
   65.2 to 72.9 in the interleaved batch. Latency- and cost-sensitive settings are
   untested.

---

## 7 Conclusion

An LLM agent system that couples an experiential briefing with a short review at
the commit decision and at stagnation improves on its no-experience baseline:
62.9% versus 31.4% in an interleaved 105-episode batch (cell-level p=0.013) and
62.9% versus 37.1% in an independent replication (p=0.035), both task-level
p=0.125. Long, persistently visible periodic reviews did not help. **How and when
feedback is delivered matters at least as much as what it says.**

## References

1. Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., Cao, Y. ReAct:
   Synergizing Reasoning and Acting in Language Models. ICLR 2023. arXiv:2210.03629.
2. Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., Yao, S. Reflexion: Language
   Agents with Verbal Reinforcement Learning. NeurIPS 2023. arXiv:2303.11366.
3. Zhao, A., Huang, D., Xu, Q., Lin, M., Liu, Y.-J., Huang, G. ExpeL: LLM Agents Are
   Experiential Learners. AAAI 2024. arXiv:2308.10144.
4. Wang, Z. Z., Mao, J., Fried, D., Neubig, G. Agent Workflow Memory.
   arXiv:2409.07429, 2024.
5. Fu, Y., Kim, D.-K., Kim, J., Sohn, S., Logeswaran, L., Bae, K., Lee, H.
   AutoGuide: Automated Generation and Selection of Context-Aware Guidelines for
   Large Language Model Agents. arXiv:2403.08978, 2024.
6. Wang, R., Jansen, P. A., Côté, M.-A., Ammanabrolu, P. ScienceWorld: Is your Agent
   Smarter than a 5th Grader? EMNLP 2022. arXiv:2203.10516.
7. Madaan, A., et al. Self-Refine: Iterative Refinement with Self-Feedback. NeurIPS
   2023. arXiv:2303.17651.
8. Majumder, B. P., et al. CLIN: A Continually Learning Language Agent for Rapid Task
   Adaptation and Generalization. arXiv:2310.10134, 2023.
9. Nguyen, M., Shareghi, E. One STEP at a Time: Language Agents are Stepwise
   Planners. arXiv:2411.08432, 2024.
10. Huang, J., Chen, X., Mishra, S., Zheng, H. S., Yu, A. W., Song, X., Zhou, D.
    Large Language Models Cannot Self-Correct Reasoning Yet. ICLR 2024.
    arXiv:2310.01798.
11. Park, H., Im, S., Kwon, M. Selective Critique for Cost-Aware LLM Agents in
    Long-Horizon Decision Making. NeurIPS 2026. arXiv:2610.07335.
12. Vasudev, R., Russak, M., Bikel, D., Alshikh, W. Accurate Failure Prediction in
    Agents Does Not Imply Effective Failure Prevention. arXiv:2602.03338, 2026.
13. Dhuliawala, S., et al. Chain-of-Verification Reduces Hallucination in Large
    Language Models. arXiv:2309.11495, 2023.
14. Lightman, H., et al. Let's Verify Step by Step. arXiv:2305.20050, 2023.

---

## Appendix A: Prompts

### A.1 Initial briefing

The egab arm does not call an LLM; it injects six workflow summaries selected
from the experience bank. The collector arm (ablation only) uses:

```
You are preparing another agent for a science task. It will see the goal and your
briefing; it will not see the experience items behind it.

Goal: <goal>
Relevant experience items: <brief>

Write a compact briefing (<=120 words, bullets):
1) the first concrete steps and the key objects/stages;
2) the exact evidence the agent must observe before answering the goal question;
3) the main pitfall to avoid.
Be concrete. Do not state the final answer or which box to choose.
```

### A.2 Decision-point review

```
You are a reviewer watching an agent solve a science task. You see the goal and
every action the agent has taken, with the observation it got.

Goal: <goal>
Trajectory (action -> observation): <recent steps, truncated by a character budget>

Answer three things, concretely and in under 60 words total:
1) What has the agent actually established as evidence (name the observation)?
2) What evidence is still missing for the goal?
3) What single next action would produce that missing evidence?
Do not state the final answer or which box to choose.
```

### A.3 Pre-commit re-ask

Appended to the current turn's user message:

```
REVIEW AGENT: <feedback>

If the evidence above is missing, do the evidence-gathering action now.
Reply with exactly one next action.
```

If the re-ask still produces `focus on ...`, the original action is executed.

---

## Appendix B: Reproducibility

- Interleaved three-arm batch: `run-arbitrate/` (105 episodes).
- Replication batch: `run-confirm/` (baseline and system, 35 episodes each).
- System implementation: `../reviewg-system`, a reusable middleware (trigger policy,
  reviewer, experience bank, HTTP service, evaluation harness). The numbers here come
  from the pinned `host.py` harness, not from the refactored package.
- Matched-n briefing-only: `run-egab35/`.
- Variant batches: `run-study/` (baseline, egab, collector, review, reviewx),
  `run-reviewt/`, `run-reviewg/`, `run-ablate/`.
- Code and input sha256 pins are in `experiment.json` (`code_pins`).
