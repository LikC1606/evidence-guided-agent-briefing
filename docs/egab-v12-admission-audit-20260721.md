# EGAB V12 Admission Audit

Date: 2026-07-21

## Decision

No new treatment arm was launched in this pass. The strict admission gate is
working as intended: it rejects a task when the frozen source corpus does not
produce a non-neutral, action-separating prior for an open hypothesis space.

## Audited Tasks

| Task | Treatment-blind result | Reason |
|---|---|---|
| `mlgym-satlib-random3sat-v12-v0` | Rejected | New action-separation audit found no eligible factor. The apparent SAT/UNSAT factor favored the same broad correctness-preserving branching action in both states. |
| `algotune-min-weight-assignment-v12-v0` | Rejected | Corrected geometric source logic produced `P001=0.554`, `P002=0.516`, `P004=0.478`. Dense-versus-sparse structure was separating in principle but neutral in probability; the other factors were weak or same-action. |
| `adbench-landsat-supervised-v0` | Rejected before admission | Recompiled with the current `3861/1287/1287` contract. All three compiler properties received zero directional support from the retained source excerpts and remained neutral. The old hand-authored `0.7` values are not reused. |
| `matbench-steels-regression-v0` | Rejected before admission | The initial source corpus produced weak support. After adding an open microalloy-steel paper, the compiler produced a meaningful V/N/C/Ti interaction property, but the task still lacks a verified non-neutral action bridge; no treatment was started. |
| `algotune-ode-stiff-robertson-v1` | Rejected before admission | Recompiled properties were `P1=0.537`, `P2=0.519`, `P3=0.509`; the older `0.68` conservation/stiffness values came from the pre-repair protocol and are not valid current evidence. |
| `self_excited_oscillator` | Native screen passed; admission abstained | AutoResearch and DeepScientist both reached owner `mean_nmse=5.16e-29` from the frozen baseline `4.3443`, with two equations solved in one round. The current task-start prior has only one informative factor, so no treatment arm was opened. |
| `ecological_interaction` clean V12 package | Rejected before Native | Two independent mechanism papers passed source leakage review, but the compiler assigned zero exact-task directional support to all four factors. All probabilities remained `0.5`; no Native outcome or treatment arm was opened. |
| `glider_dynamics` | Canary only, no-go for main claim | Native and uniform-prior arms reached numerical precision in round 1. The prior changed trajectories, but there was no native headroom. |
| `adbench-fault-supervised-v0` | Canary stopped | Literature prior lost Native, Evidence-only, Uniform, and Permuted controls; all nonlinear-tree routes collided with the Native hypothesis. |

## What This Establishes

1. The source compiler no longer converts generic domain plausibility into a
   strong task prior.
2. A factor can be action-separating in principle and still be unusable when
   its task probability is close to `0.5`.
3. A positive-looking historical probability is not admissible evidence when
   it was manually shaped, used a mismatched contract, or lacked a clean
   counterevidence audit.
4. `self_excited_oscillator` separates task suitability from EGAB efficacy: the
   task has large native headroom and both agent frameworks converge quickly,
   but its source corpus does not justify a non-neutral startup prior.
5. The current bottleneck is task admission, not downstream agent execution.
6. Generic domain literature can establish that a mechanism exists without
   identifying whether it is active in an undisclosed task. The clean ecology
   package demonstrates this activation-identifiability boundary directly.

## Next Route

The next main experiment should use a deliberately held-out mechanism task
with all of the following frozen before treatment: an open expression or
program space, a nontrivial native headroom measurement, a task-independent
property taxonomy, at least two source-supported non-neutral factors, and an
owner-only endpoint. Existing `unseen_mechanism_suite` is useful for pipeline
regression, but `glider_dynamics` is already at a native ceiling and
`self_excited_oscillator` abstains at calibration.

No claim of positive EGAB efficacy is made from this audit. The native screen
artifacts are retained separately at
`D:\My work\egab_runs\self_excited_native_screen_v1_20260721`.
