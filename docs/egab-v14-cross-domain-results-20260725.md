# EGAB V14 Cross-Domain Results

## Question

Does a source-grounded task-start probability improve the first open research
hypothesis relative to a matched uniform probability, without restricting the
agent to a fixed candidate set?

## Design

- Treatment: `LITERATURE_PRIOR`; control: `UNIFORM_PRIOR`.
- The shared random number is fixed within each pair. The prior changes only
  the probability that determines the advisory state shown at task start.
- The agent proposes an open hypothesis and implementation; no candidate list
  is supplied or reranked.
- One round, public evaluator only, no hidden outcome available to the agent.
- Each block has 2 task variants x 6 CRN replicates x 2 arms = 24 cells.
- Four complete blocks cover 96 cells and 48 matched pairs.
- Model: `gpt-5.6-terra`, reasoning effort `medium`.

## Main Results

All deltas are Literature minus Uniform under the frozen natural stratum
weights. AUC and AUPRC are not combined across domains.

| Domain | Framework | Metric | Candidate delta | Final delta | Discordant delta | Invalid | Strict status |
|---|---|---|---:|---:|---:|---:|---|
| Hill-Valley classification | AutoResearch | ROC-AUC | +0.130063 | +0.055895 | +0.427933 | 0/24 | passed |
| Hill-Valley classification | DeepScientist | ROC-AUC | +0.087293 | +0.044223 | +0.374226 | 0/24 | passed |
| DREAM4 network inference | AutoResearch | AUPRC | +0.084271 | +0.036623 | +0.192716 | 0/24 | passed |
| DREAM4 network inference | DeepScientist | AUPRC | +0.068269 | +0.029142 | +0.161263 | 0/24 | passed (fresh V3) |

The fresh V3 DREAM4 DeepScientist block completed `24/24` real framework cells
with no retry and no hidden metric. Literature won 5 of 12 candidate pairs,
tied 2, and lost 5. Task-level weighted candidate effects were `+0.080114`
and `+0.056424`; both task variants therefore had the same positive direction.

## Native Supplements

These complete-system comparisons were frozen after the Literature/Uniform
outcomes and task selection were known. They are post-outcome supplementary
evidence, not blind confirmatory evidence.

### AutoResearch

A post-outcome supplementary comparison used six fresh Native cells for each
of the same four tasks (`24/24` valid cells). Literature absolute performance
was reconstructed with the frozen natural stratum weights from the parent
blocks; Native was the mean of six open task-native proposals per task.

| Domain | Metric | Literature - Native candidate | Literature - Native final | Invalid Native |
|---|---|---:|---:|---:|
| Hill-Valley classification | ROC-AUC | +0.277422 | +0.139679 | 0/12 |
| DREAM4 network inference | AUPRC | +0.092204 | +0.050427 | 0/12 |

All four task-level candidate deltas were positive: `+0.238285`, `+0.316558`,
`+0.109815`, and `+0.074594`. This passes the predeclared resource gate for a
matched DeepScientist Native supplement.

### DeepScientist

The first Native follow-up stopped after `13/24` cells when Windows
`unelevated` plus the requested `workspace-write` layout rejected `apply_patch`
before candidate implementation and evaluation in order 14. That V1 run is an
invalid partial incident: none of its outputs are aggregated or reused.

V2 froze `danger-full-access` before execution and reran all `24/24` cells
fresh, retaining DeepScientist prompt, file-diff, and tool-call audits.

| Domain | Metric | Literature - Native candidate | Literature - Native final | Invalid Native |
|---|---|---:|---:|---:|
| Hill-Valley classification | ROC-AUC | +0.298660 | +0.179331 | 0/12 |
| DREAM4 network inference | AUPRC | +0.092966 | +0.040501 | 0/12 |

All four task-level candidate deltas were positive: Hill-Valley E
`+0.176497`, Hill-Valley F `+0.420823`, DREAM4 C `+0.125824`, and DREAM4 D
`+0.060108`. The support gate passed with `24/24` real DeepScientist cells, one
model configuration, one environment hash, no prior or retrieval in Native,
no hidden metrics, no invalid candidates, and no sandbox-error logs.

## Mechanism Placebo

A retrospective aggregation of the predeclared strata recomputed all 96 cells
from the four strict parent analyses. The startup input hash was identical in
all same-state pairs (`8/8` per block) and different in all discordant pairs
(`4/4` per block).

| Domain | Framework | Discordant delta | Same-state delta | Discordant minus same-state |
|---|---|---:|---:|---:|
| Hill-Valley classification | AutoResearch | +0.427933 | +0.005951 | +0.421982 |
| Hill-Valley classification | DeepScientist | +0.374226 | -0.032262 | +0.406488 |
| DREAM4 network inference | AutoResearch | +0.192716 | +0.004745 | +0.187971 |
| DREAM4 network inference | DeepScientist | +0.161263 | +0.000074 | +0.161189 |

Thus the positive effect is concentrated where the source-conditioned
probability changes the task-start advisory state. Same-state differences are
small and mixed in sign, as expected from residual unseeded agent variation.
This strengthens the startup-prior mechanism interpretation without creating
a population-level significance claim.

## Observed Cost

Literature used fewer mean total agent tokens than Uniform in three blocks
(`-5.72%`, `-6.77%`, and `-4.96%`) and was effectively tied in the fourth
(`+0.11%`). These are descriptive full-agent usage measurements, not isolated
startup-context costs, because later generated trajectories can differ after
the advisory state changes.

## Protocol Repair

The original V1 analyzer reported route adherence `23/24` because its frozen
AST classifier omitted `RandomForestRegressor`. A post-hoc audit classified
the exact executed candidates as `24/24`, but V1 correctly remained a strict
failure. V2 then stopped after `20/24` cells when the generic DeepScientist
`experiment` skill attempted to read a missing skill file; it remains a
partial incident and is not aggregated.

V3 froze the expanded estimator-family auditor and a task-bounded
implementation skill before any V3 outcome. The fresh run then achieved
`24/24` semantic route adherence, `24/24` real DeepScientist cells, one shared
environment hash, zero invalid cells, and no hidden-metric access. Its strict
confirmatory gate passed without changing the earlier V1 or V2 statuses.

## Interpretation

The numerical result is directionally consistent in all four blocks: both the
raw first candidate and the selected final method improve under Literature.
The largest gains occur in discordant pairs, where the source-conditioned
probability actually changes the sampled advisory state. This is the causal
pattern predicted by EGAB, rather than a generic arm-label effect.

The defensible paper claim is:

> A source-grounded task-start probability can change an open scientific
> agent's first-hypothesis distribution and improve public task performance.
> The effect replicated across AutoResearch and DeepScientist in Hill-Valley
> classification and DREAM4 network inference.

## Limits

- The clean mechanism experiment compares Literature with a matched Uniform
  prior. Literature also beats Native on all four selected tasks in both
  AutoResearch and DeepScientist, but both Native comparisons are post-outcome
  supplementary evidence rather than blind confirmation.
- There are two scientific domains but only two closely related task variants
  per domain; no population-level significance claim is made.
- Model sampling itself is not seed-controlled. Same-state differences measure
  residual agent variance and are not exactly zero in every stratum.
- AutoResearch and earlier DeepScientist DREAM4 outcomes were known before the
  V3 contract was frozen. Its CRN selection was deterministic and
  outcome-independent, and the treatment was unchanged, but V3 is a protocol
  repair replication rather than a fully blind first attempt.

## Next Decision

Keep V14 frozen. Add independently selected tasks or domains before making a
broad generality or formal significance claim. The Native supplements,
same-state placebo, and descriptive cost analyses are complete.

## Evidence

- `egab_runs/pmlb_ordered_shape_v14_public_confirmatory_v3_20260724/PUBLIC_CONFIRMATORY_ANALYSIS.json`
- `egab_runs/pmlb_ordered_shape_v14_deepscientist_confirmatory_v2_20260724/PUBLIC_DEEPSCIENTIST_CONFIRMATORY_V2_ANALYSIS.json`
- `egab_runs/dream4_predictive_v14_autoresearch_replication_v1_20260724/CONFIRMATORY_ANALYSIS.json`
- `egab_runs/dream4_predictive_v14_autoresearch_replication_v1_20260724/SUPPLEMENTARY_AUDIT.json`
- `egab_runs/dream4_predictive_v14_deepscientist_replication_v1_20260724/DEEPSCIENTIST_CONFIRMATORY_ANALYSIS.json`
- `egab_runs/dream4_predictive_v14_deepscientist_replication_v1_20260724/DEEPSCIENTIST_SUPPLEMENTARY_AUDIT.json`
- `egab_runs/dream4_predictive_v14_deepscientist_replication_v2_20260725/V2_PARTIAL_INCIDENT.md`
- `egab_runs/dream4_predictive_v14_deepscientist_replication_v3_20260725/DEEPSCIENTIST_CONFIRMATORY_V3_CONTRACT.json`
- `egab_runs/dream4_predictive_v14_deepscientist_replication_v3_20260725/DEEPSCIENTIST_CONFIRMATORY_V3_ANALYSIS.json`
- `egab_runs/egab_v14_cross_domain_mechanism_20260725/CROSS_DOMAIN_MECHANISM_AUDIT.json`
- `egab_runs/egab_v14_autoresearch_native_recovery_v3_20260725/AUTORESEARCH_NATIVE_RECOVERY_ANALYSIS.json`
- `egab_runs/egab_v14_deepscientist_native_followup_v1_20260725/V1_PARTIAL_INCIDENT.md`
- `egab_runs/egab_v14_deepscientist_native_followup_v2_20260725/DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_CONTRACT.json`
- `egab_runs/egab_v14_deepscientist_native_followup_v2_20260725/DEEPSCIENTIST_NATIVE_FOLLOWUP_CONTRACT.json`
- `egab_runs/egab_v14_deepscientist_native_followup_v2_20260725/DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_ANALYSIS.json`

The Native recovery analysis JSON is frozen at SHA-256
`814901b0783f9d47f2e585e82e437e2813337448270c3f50fea180745d28b8ee`.
The recovery retained immutable V2 orders `1..21`, adopted the already
completed order 22 agent workspace without regenerating or revalidating its
candidate, and executed orders 23/24 fresh. The complete incident chain is
part of the artifact and must remain visible in any paper-facing use.

The DeepScientist Native V2 analysis JSON is frozen at SHA-256
`c3bc4e463b5dff2c3416b3043deb464efbb34c9277ce17683afed3b91ea5761e`.
Its V2 and compatibility contracts are frozen at
`87b32e8462c488411c7f991c245e3aa7b9adf32bb76c6cccbb04d55f56f475d4`
and `16fb143581b47d55fbda7c41eb84278d95d13224e65ad40c83603ed79f2c97d5`,
respectively. V1 is excluded, V2 reuses no V1 output, and both the incident and
the post-outcome evidence boundary must remain visible in paper-facing use.
