# Matched Arm Comparison

- Control arm: `FREE_TEXT_BRIEF`
- Treatment arm: `VERIFIED_POLICY_BRIEF`
- Source contract: `egab.route_trajectory.v1`

| metric | matched seeds | direction | delta treatment-control | mean improvement | 95% bootstrap CI |
|---|---:|---|---:|---:|---:|
| invalid_proposal_rate | 1 | lower_is_better | 0 | 0 | [0, 0] |
| repeat_failure_rate | 1 | lower_is_better | 0 | 0 | [0, 0] |
| route_entropy | 1 | higher_is_better | -1 | -1 | [-1, -1] |
| time_to_best_round | 1 | lower_is_better | 0 | 0 | [0, 0] |

## Notes

- Positive mean improvement favors the treatment arm after metric-direction normalization.
- Rows with missing metric values in either arm are excluded metric-by-metric.
- Bootstrap intervals are descriptive when the matched-seed count is small.
