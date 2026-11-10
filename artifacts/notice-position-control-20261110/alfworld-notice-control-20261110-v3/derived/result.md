# Controlled notice placement: confirmation result

Campaign: `alfworld-notice-control-20261110-v3`. Complete episodes: 108.

Known-exposure-excluded targets within the six existing valid_seen families; not the official valid_unseen test, not a proof of no historical exposure, and not cross-family transfer.

Primary front − tail: **+63.89 percentage points**, 23 wins / 0 losses / 13 ties; two-sided exact McNemar **p=2.3841858e-07**.
Prespecified 95% task bootstrap interval: [50.00, 77.78] points (20,000 resamples, seed 20261110, stratified by family).

| Arm | Success | Zero-step episodes | Think / ask / other outputs | Mean calls | Mean prompt / generated tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| notice_absent | 22/36 | 0 | 173 / 0 / 537 | 20.97 | 44595.97 / 375.03 |
| notice_front | 23/36 | 0 | 173 / 22 / 512 | 21.06 | 47331.58 / 388.75 |
| notice_tail | 0/36 | 35 | 17 / 1026 / 1 | 36.53 | 102630.72 / 1178.83 |

Other outputs are not automatically executed actions. All three arms share the controller/helper; absent is a no-notice control, not the native baseline.

| Task family | Absent | Front | Tail |
| --- | ---: | ---: | ---: |
| look_at_obj | 3 | 6 | 0 |
| pick_and_place | 4 | 3 | 0 |
| pick_clean_then_place | 4 | 4 | 0 |
| pick_cool_then_place | 3 | 3 | 0 |
| pick_heat_then_place | 5 | 5 | 0 |
| pick_two_obj | 3 | 2 | 0 |

Comparisons with absent are secondary and descriptive; no multiplicity-adjusted claims.
- notice_front − absent: +2.78 points, W/L/T 5/4/27, p=1.
- notice_tail − absent: -61.11 points, W/L/T 0/22/14, p=4.7683716e-07.

This experiment tests placement under one fixed model and existing task families. It does not establish a repaired interface, collaboration benefit, or cross-model generalization.

Protocol SHA256: `fd632fe260599143c46a694c4f813057d7d1ddf695556e3a928c2b21e171d9f9`.
Plan SHA256: `065fcdc2192dc28d8ee71e27c73e63c09c7ebffe144f3c7e8e4eabc745db01f7`.
