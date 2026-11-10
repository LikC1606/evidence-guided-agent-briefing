# Controlled ALFWorld notice-placement study

Protocol date: 2026-11-10. Freeze this document and the task pool before model
calls. This is the next experiment following the [research audit](decision-point-review-corrections.md)
and the [historical placement record](alfworld-notice-position.md); historical
campaigns do not contribute observations to its primary test.

## Question and intervention

Does moving identical optional-collaboration notice text from before the native
transcript to immediately before its continuation marker reduce task success
under one otherwise identical controller?

Three arms use the same `NoticePositionActor`, inherited revision-5 chat policy,
task, public demonstrations, helper, action parser, automatic consultation
triggers, refusal handling and budgets. The revision-5 notice body is fixed.

| Arm | Notice | Chat history |
| --- | --- | --- |
| `notice_absent` | Not rendered | Before the native transcript |
| `notice_front` | Before the native transcript | Before the native transcript |
| `notice_tail` | Immediately before the trailing continuation marker | Before the native transcript |

The absent arm still has the same helper and controller. It is a no-notice
control, not the original native ReAct baseline. Chat projection is held at a
common location so changing notice position does not also move prior advice.
Consequently, the tail arm is not a complete reproduction of historical rev5,
whose chat projection was also at the tail. The first actor call has no chat
history and can be directly checked against the historical notice template.

Request-cap refusals continue under the common episode budget; the hard ceiling
that ends an episode is disabled. No new forced action, action replacement,
command guard, learned gate, or online memory update is introduced. This study
does not test recovery after disabling the ask channel, intervention timing,
evidence-content quality, or a repaired interface.

## Tasks and exposure boundary

The [exposure inventory](notice-position-control-exposure.json) checked 41 plan
and exposure files; 36 contained game paths. The union lists 30 prior
`valid_seen` targets. No outcome or trajectory was consulted to select new
targets. This inventory is not a proof that every historical exposure is known.

The [frozen pool](notice-position-control-pool.json) excludes those 30 targets,
then selects six targets from each of the six existing task families by
SHA256(`egab-notice-control-20261110:` + relative game path). There are **36
confirmation targets and 108 episodes**. The original 12 targets remain in the
pool only for compatibility and diagnostic smoke selection; they are not in
the confirmation schedule.

This is a within-family `valid_seen` evaluation on targets absent from checked
prior manifests. It is not the official `valid_unseen` benchmark or evidence
of cross-family transfer. All selected task identities and file hashes must be
fixed before opening any new result. Targets are not screened for baseline failure.

## Fixed model, execution and cost

- Model: local `Qwen/Qwen2.5-7B-Instruct`, revision
  `a09a35458c702b33eeacc393d103063234e8bc28`; verify pinned weight hashes.
- One greedy run per target and arm; use the same task-derived RNG seed across
  arms. The seeded schedule interleaves all three arms. No repeat is counted as
  an additional task.
- Per episode: 29 actor calls, 45 total generation calls, 4,500 generated tokens,
  50 native environment steps, 900 seconds; at most 4 delivered helper requests
  and 8 helper model calls. Refused asks still consume actor calls.
- Actor/helper generation caps are 100/256 tokens. Helper, retry and automatic
  consultation calls all count toward the same ceilings. Equal ceilings do
  not imply equal realized consumption; actual costs are outcomes.
- Local fixed-digest Docker image, network disabled, pinned pilot/model/data
  read-only, isolated output/scratch, GPU selected by UUID. No new GPU rental
  or external model API. Other workloads are not stopped. If the GPU is shared,
  wall time is descriptive, not a clean efficiency comparison.
- Run all arms serially in one process/model load. Record software versions,
  native initial observations, per-call prompts/output/usage and native grader
  receipts. Source hashes bind each campaign to one implementation.

## Outcomes and analysis

**Primary:** front minus tail task-success difference on all 36 frozen targets;
two-sided exact McNemar test at alpha .05. One task contributes one pair.
Report successes, paired wins/losses/ties, the percentage-point difference and
a 95% percentile bootstrap interval: 20,000 resamples, RNG seed 20261110,
sampling six complete task triples with replacement within each of the six
families, with linear interpolation at the .025/.975 sample quantiles. The interval
describes task uncertainty under this sampling design, not model or family
generalization. No pooled historical episodes enter inference.

**Secondary, descriptive:** each arm versus absent; family-specific outcomes;
zero-environment-step episodes; actor outputs classified as think/ask/other;
actor-call index of the first environment step and longest consecutive run of
actor calls without an environment step. Each actor-prompt audit record stores
the number of public environment receipts seen before that call; consecutive
counts, with the final native trace length, identify executed-step intervals.
An episode that never acts has a null first-action index, not an invented event.
Also report actual calls, prompt/generated tokens and wall time.
An `other` output is not automatically a valid environment action. Native
executed-step receipts determine whether an environment action occurred.

The prospective power calculation enumerates the paired-binomial distribution
and the exact test. At N=36, an assumed 40-point advantage with discordance
probability .6 gives power .8797; a 30-point advantage with discordance .5 gives
.6906. These are homogeneous independent-pair design scenarios, not estimated
effects or guarantees for this stratified task sample. The study targets the
large collapse suggested by development data; it is not an equivalence test
or a well-powered test of small improvements.

A positive primary difference with p<=.05 supports a placement effect for this
fixed setup. It does not establish its psychological cause, universally harmful
tail prompts, or a useful new agent method. A non-significant result does not
establish equivalence. Report the outcome unchanged; do not select successful
families or failed-baseline targets to replace the primary analysis.

## Execution gates and failure accounting

1. Verify unit/integration behavior and frozen source/input/task hashes; reset
   all selected native environments without model calls.
2. Run nine smoke episodes on three already-exposed targets:
   `pick_and_place-00`, `look_at_obj-02`, `pick_two_obj-10`, one per arm. Smoke
   validates execution, prompt reconstruction and accounting, not efficacy.
   Do not adjust the notice, budget or policy in response to smoke success.
3. Run the full frozen 36-target schedule if smoke has no infrastructure or
   receipt-integrity failure. An implementation fault requires a new source
   freeze and a documented protocol amendment; previous attempted runs remain.
4. A runtime/model/input identity mismatch or infrastructure exception stops
   the campaign. Retain partial receipts, distinguish infrastructure from task
   failure, and do not silently replace a failed cell. A replacement complete
   campaign must use a new identifier with the reason documented. Preflight,
   smoke and confirmation costs remain separately reported.

The planned local confirmation job has a two-hour wall stop as an operational
bound, not a data-dependent stopping rule. If incomplete, report its planned
denominator and remaining cells; do not call a partial run confirmation.
No prompt/policy change is allowed after opening confirmation outcomes.

## Reproduction

`paper/analysis/prepare_notice_control.py` regenerates and checks target selection
from the pinned pilot and exposure inventory. The benchmark's
`--notice-position-study --collaboration-revision 5` freezes all three arms;
pass only `confirmation_task_ids` for the full campaign. The existing
`--preflight`, `--run`, and `--analyze` stages use that frozen plan. Commands,
runtime digest, protocol hash, preflight and output manifests accompany the
campaign record. Do not overwrite any historical campaign.
