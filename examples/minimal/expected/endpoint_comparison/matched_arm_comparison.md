# Matched Arm Comparison

- Control arm: `FREE_TEXT_BRIEF`
- Treatment arm: `VERIFIED_POLICY_BRIEF`
- Source contract: `egab.endpoint_metrics_by_arm.v1`

| metric | matched seeds | direction | delta treatment-control | mean improvement | 95% bootstrap CI |
|---|---:|---|---:|---:|---:|
| best_at_1 | 1 | lower_is_better | -0.03 | 0.03 | [0.03, 0.03] |
| auc_at_1 | 1 | lower_is_better | -0.03 | 0.03 | [0.03, 0.03] |
| best_at_2 | 1 | lower_is_better | -0.04 | 0.04 | [0.04, 0.04] |
| auc_at_2 | 1 | lower_is_better | -0.035 | 0.035 | [0.035, 0.035] |

## Notes

- Positive mean improvement favors the treatment arm after metric-direction normalization.
- Rows with missing metric values in either arm are excluded metric-by-metric.
- Bootstrap intervals are descriptive when the matched-seed count is small.
