# Controlled notice placement: same-task 14B replication

Campaign: `alfworld-notice-replication-14b-20261110-v1`. Complete episodes: 108.

Second-model replication on the same 36 tasks already used in the archived Qwen2.5-7B-Instruct experiment, within the same six valid_seen families; not new unexposed tasks, not 72 independent targets, and not cross-family transfer.

Primary front − tail: **+55.56 percentage points**, 21 wins / 1 losses / 14 ties; two-sided exact McNemar **p=1.0967255e-05**.
Prespecified 95% task bootstrap interval: [38.89, 72.22] points (20,000 resamples, seed 20261110, stratified by family).

| Arm | Success | Zero-step episodes | Think / ask / other outputs | Mean calls | Mean prompt / generated tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| notice_absent | 21/36 | 0 | 163 / 0 / 570 | 21.14 | 44938.75 / 345.19 |
| notice_front | 22/36 | 5 | 122 / 203 / 389 | 21.39 | 50125.14 / 460.72 |
| notice_tail | 2/36 | 34 | 32 / 968 / 16 | 32.33 | 84295.97 / 641.50 |

Other outputs are not automatically executed actions. All three arms share the controller/helper; absent is a no-notice control, not the native baseline.

| Task family | Absent | Front | Tail |
| --- | ---: | ---: | ---: |
| look_at_obj | 4 | 4 | 2 |
| pick_and_place | 3 | 3 | 0 |
| pick_clean_then_place | 4 | 5 | 0 |
| pick_cool_then_place | 4 | 4 | 0 |
| pick_heat_then_place | 4 | 5 | 0 |
| pick_two_obj | 2 | 1 | 0 |

Comparisons with absent are secondary and descriptive; no multiplicity-adjusted claims.
- notice_front − absent: +2.78 points, W/L/T 3/2/31, p=1.
- notice_tail − absent: -52.78 points, W/L/T 1/20/15, p=2.0980835e-05.

This experiment tests placement under one fixed model and existing task families. It does not establish a repaired interface, collaboration benefit, or cross-model generalization.

Protocol SHA256: `422ac12513cf7b5c9d4008f7145aa199204d61bacac986238c29e4e3f7e7d4cb`.
Plan SHA256: `0e3106844df3277f20114c96262c4ce7d3daa204fae8a507dde425ddd5283980`.

## Prespecified secondary cross-model description

Reference: `alfworld-notice-control-20261110-v3` (Qwen/Qwen2.5-7B-Instruct). Replication model: Qwen/Qwen2.5-14B-Instruct.

Front − tail: 7B +63.89 points; 14B +55.56 points.

D = (front − tail)14B − (front − tail)7B: **-8.33 percentage points**; 95% stratified percentile interval [-27.78, 11.11] points.

20,000 resamples, seed 20261110; each draw retains one task's two models and three arms, with six draws in each of six families. The 36 tasks were already used by the reference experiment. This is a secondary description, without a cross-model significance claim or pooling the evaluations as 72 independent tasks. It does not isolate parameter count from other differences between the two models.

Reference plan SHA256: `065fcdc2192dc28d8ee71e27c73e63c09c7ebffe144f3c7e8e4eabc745db01f7`.
Reference result SHA256: `6cd1f21d51de6bd92228cc38b1630bf32cac0870055fc30127cfcabad06929c4`.
Base analyzer SHA256: `b268807e3c605f347937aad7875b81cf4ef1acfbf20fb816d5a2c16d8815e2b7`.
Replication analyzer SHA256: `f7e13947a0dc38cb05b7c558b5028ddc145e346458f6a0938980a844375baa6a`.
Replication lock SHA256: `a2a50ff97f2eb5499de6671703a6d6484e2e5c5308e310a8506b4b5c33471ce8`.
