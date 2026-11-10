# Same-task Qwen2.5-14B notice-placement replication

This execution protocol becomes binding when copied into a campaign and
hash-locked before its first model call. The campaign's `protocol-lock.json`
records that freeze; this document does not report model results.

## Question and reference

Does the front-versus-tail notice effect reproduce with
`Qwen/Qwen2.5-14B-Instruct`, revision
`cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`, under the same task and controller
settings? Both the actor and helper use this one 14B model.

The reference is the complete 7B v3 campaign, with
`Qwen/Qwen2.5-7B-Instruct`, revision
`a09a35458c702b33eeacc393d103063234e8bc28`:
[plan](../artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/plan.json),
[verified result](../artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/derived/result.json),
and [interpretation](results/notice-position-control-20261110.md).
The interrupted 7B v2 attempt is not part of either model's primary analysis.

## Fixed design and exposure

Reuse the reference plan's exact 36 task IDs, file hashes, family assignments,
three-arm schedule and seeds: six tasks in each of six existing ALFWorld
`valid_seen` families, one greedy episode per task and arm, **108 episodes**.
These tasks have already been evaluated in the reference study. This is
same-task cross-model replication, not a new unexposed-task confirmation,
72 independent tasks, or evidence of generalization across model or task families.
Do not select tasks or subsets using prior successes, failures, logs, initial
observations, initialization failures, or smoke outcomes.

Use the unchanged [controller](../scripts/benchmark_alfworld.py), source hashes,
demonstrations, parser, automatic consultation and request/refusal policy.
Retain the exact reference schedule, seed `20261022`, task-derived RNG seeds,
greedy generation and one repeat. The three arms remain:

| Arm | Notice | Existing chat |
| --- | --- | --- |
| `notice_absent` | Omitted | Before the native transcript |
| `notice_front` | Before the native transcript | Before the native transcript |
| `notice_tail` | Before the native continuation marker | Before the native transcript |

The notice body and insertion rules are unchanged. For the same public history,
native transcript rendering is unchanged. The absent arm retains the same helper and controller;
it is not the native ReAct baseline. Refused asks consume actor calls and
continue under the common episode budget; the episode-ending hard ceiling stays
disabled. No forced action, memory update, model-specific prompt tuning or new
recovery policy is introduced. Model/tokenizer assets change with the pinned
model; the controller and its template application remain unchanged.

## Budgets, runtime and freeze

Keep every per-episode limit from the reference:

| Limit | Value |
| --- | ---: |
| Actor / total generation calls | 29 / 45 |
| Generated tokens / native environment steps / wall seconds | 4,500 / 50 / 900 |
| Helper model calls / delivered requests | 8 / 4 |
| Actor / helper maximum new tokens per generation | 100 / 256 |
| Helper steps per ask / timeout per ask / delivery characters | 2 / 60 seconds / 12,000 |

All helper, retry and automatic-consultation generations share these ceilings.
Equal token ceilings do not imply equal FLOPs or realized consumption across
models. Report actual usage separately.

Use a pinned Docker image, network-disabled inference, read-only model/data/source,
isolated output, an **8 GiB executable `/tmp` tmpfs**, and one GPU selected by
UUID. Run arms serially in one model load. Preserve runtime and GPU identity;
do not stop other workloads. If the GPU is shared, wall time is descriptive.
Retain FP16 weights at execution, SDPA attention with cuDNN SDP disabled, and
the existing pinned runtime; record its actual versions before model calls.
The operational timeout is **2,700 seconds for smoke and 10,800 seconds for the
complete campaign**. The longer campaign allowance replaces the reference's
7,200-second operational bound; it does not change any per-episode budget.

Before model calls, lock this protocol, the new plan, both analyzer files,
the reference plan/result, every source hash, task and input hashes, model
revision, complete weight-file hashes, tokenizer assets and runtime command/image.
Use the unchanged [base analyzer](analysis/notice_position_control.py) and
[replication wrapper](analysis/notice_position_replication.py). Copy this protocol
to the campaign's `notice-position-control-protocol.md` path for the base
analyzer interface; retain its hash in the protocol lock. The replication lock
binds both analyzers and the archived reference plan/result.

The wrapper must verify equality of all non-model settings, including source,
schedule, seeds, tasks, budgets, demonstrations and notice/chat policies. Only
model identity/assets and administrative campaign/path/description fields may
differ. The three model metadata inputs (`pilot-plan.json`, `hf-pinned-tree.json`,
`model-path.txt`) may have different hashes across models, but remain present
and individually hash-verified within each campaign. All other input hashes match.

## Analysis and interpretation

**Primary:** 14B front minus tail native task-success difference over all 36
tasks. One task contributes one pair. Use the two-sided exact McNemar test at
alpha .05; report successes, wins/losses/ties and percentage-point difference.
Report a 95% percentile bootstrap interval from **20,000 resamples**, RNG seed
**20261110**: sample six complete three-arm tasks with replacement within each
of the six families; use linear interpolation at the .025/.975 quantiles.
The task is the inference unit and families are fixed strata.

A positive difference with p <= .05 supports the original direction for this
14B setup. A significant negative difference is an opposite-direction result.
A non-significant result does not establish no effect, equivalence, safety or
failure on every task. N remains 36; there is no result-dependent stopping,
task filtering, additional target selection or repeat expansion. The design
does not establish small-effect equivalence or generalization beyond these models
and existing families.

**Secondary, descriptive:** front versus absent, tail versus absent, family
outcomes, zero-environment-step episodes, think/ask/other outputs, first actual
environment-step actor-call index, longest consecutive actor calls without an
environment step, and actual calls/tokens/wall time. Use native receipts and
`public_steps_before`, not `other` output counts, to identify action execution.
Never-acting episodes have a null first-action index. These comparisons do not
support multiplicity-adjusted claims or a collaboration benefit by themselves.

**Secondary cross-model description:** for each shared task, compute
`D = (front - tail)14B - (front - tail)7B`. Report its mean and a 95% percentile
interval using the same 20,000 draws, seed and family strata. Each resampled task
jointly retains both models and all three arms; do not resample models/arms
independently or pool them as 72 tasks. Do not label this a confirmatory
cross-model significance test, infer interaction from one significant and one
non-significant primary test, or attribute D solely to parameter count.
The two model bundles differ in more than their parameter counts.

## Execution gates and failure accounting

1. Verify frozen identities and all weight-file hashes. Reset all 36 selected
   environments without model calls and verify task identity/initial observations.
2. Run nine smoke episodes on the already-exposed `pick_and_place-00`,
   `look_at_obj-02`, and `pick_two_obj-10`, one per arm. Smoke gates only functional,
   receipt-integrity and resource readiness. Its success rate is not a gate;
   do not tune selection, prompts, policies or budgets from its behavior.
3. After these gates pass, run all 108 scheduled episodes from the beginning.
   Preserve prompts, outputs, initial observations, grader receipts and all usage,
   including failed attempts. Only a complete, integrity-verified 108-episode
   campaign receives the primary analysis.
4. Native failures and planned per-episode budget stops remain task outcomes.
   Infrastructure exceptions or model/input/runtime identity failures stop the
   campaign. Retain all partial and failed receipts and report completed,
   infrastructure-failed and unattempted cells against the planned 108.
5. A smoke or campaign timeout is an operational interruption, not permission
   to extend budgets afterward or resume by stitching receipts. Any replacement
   complete run needs a new identifier and documented reason/amendment; preserve
   the previous attempt and rerun the full schedule. Do not silently replace a
   cell, splice smoke/interrupted data, or select outcomes across attempts.

Report preflight, smoke, interrupted attempts and complete-run costs separately.
Future logs or initialization failures cannot change task selection. Any
implementation fault requires a documented new freeze; changed controller or
episode settings constitute a different design and cannot be reported as this
same-settings replication. Preserve the [reference archive](../artifacts/notice-position-control-20261110/).
