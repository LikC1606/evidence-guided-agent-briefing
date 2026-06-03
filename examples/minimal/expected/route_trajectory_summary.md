# Route Trajectory Summary

| arm | seed | rounds | frontier adoption | invalid proposal | repeat failed route | pivot latency | route entropy | time to best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| NO_BRIEF | 1 | 2 | 0.000 | 0.000 | 0.000 |  | 1.000 | 2 |
| FREE_TEXT_BRIEF | 1 | 2 | 0.500 | 0.000 | 0.000 |  | 1.000 | 2 |
| VERIFIED_POLICY_BRIEF | 1 | 2 | 1.000 | 0.000 | 0.000 |  | -0.000 | 2 |

## Notes

- Frontier adoption is computed only when `policy_ir.json` route clusters are available.
- Invalid proposal rate uses crash rows as an observable proxy.
- Post-run audit artifacts must not be used to recompile the treatment brief for the same ablation.
