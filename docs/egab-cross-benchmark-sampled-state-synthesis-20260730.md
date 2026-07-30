# EGAB Cross-Benchmark Sampled-State Evidence

Decision: **the bounded startup-prior story is supported; multi-round
research-search efficiency is not yet prospectively confirmed**.

| Benchmark | Stage | Role | Native metric | AutoResearch | DeepScientist | Robustness |
|---|---|---|---|---:|---:|---|
| fresh_gnw | hidden_confirmatory | claim_carrying_mechanism | held-out AUPRC | +0.015816 | +0.015810 | strong_within_block |
| glider_dynamics | hidden_confirmatory | supporting_external_validity | mean NMSE improvement | +0.202875 | +0.187788 | positive_expected_effect_pair_sensitive |
| hyperspectral_spatial_state | hidden_confirmatory | claim_carrying_external_validity | hidden balanced accuracy | +0.009992 | +0.003514 | family_robust_task_partially_sensitive |
| moleculenet_similarity_state | public_gate_failed | negative_boundary | public raw-candidate ROC-AUC | -0.007671 | NA | clean_negative_public_boundary |

## What the joint evidence shows

- All `6/6` hidden framework-benchmark family point estimates are positive
  across GNW, Glider, and Hyperspectral.
- GNW is the strongest mechanism block; Hyperspectral is the strongest
  external-validity block; Glider is positive but pair-sensitive.
- MoleculeNet is a clean negative public boundary: an exclusive, poorly
  transferring representation prior hurt both tasks and stopped before hidden.

## Inference boundary

No raw effect is pooled across AUPRC, NMSE improvement, balanced accuracy, and
ROC-AUC. The 6/6 directional count is descriptive, not a significance test:
task blocks are few, the frameworks share one model backend, and
framework-task rows are not independent population samples.

## Paper route

The current package is sufficient for a bounded mechanism plus
external-validity story. Earlier C-MAPSS development runs provide mixed
multi-round evidence, but they failed their preregistered gate and are not
confirmatory. The next experiment should therefore be one compact,
prospectively frozen multi-round block on a fast task, using Native, Uniform,
and Literature arms under the same downstream budget. Do not open another
broad benchmark sweep first.

Machine-readable evidence is frozen at
`D:/My work/egab_runs/egab_cross_benchmark_sampled_state_synthesis_20260730/CROSS_BENCHMARK_SYNTHESIS.json`.
