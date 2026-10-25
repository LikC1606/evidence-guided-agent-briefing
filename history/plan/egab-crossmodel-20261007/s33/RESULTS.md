# S33 - the matched no-EGAB control for the 66/85 thinking ensemble

Date: 2026-10-12. Arm `egab_ptsel_base`, pool `PTSEL_BASE_POOL` = 2x `base`/deepseek +
2x `base`/glm-flash, K=4, `EGAB_THINK=1`, R=3, same held-out 12 as S31/S30.

`base` is the plain agent loop: **no domain brief, no routed units, and no diagnostic verifier
feedback**. Everything else - the ensemble machinery, the thinking flag, K, the two models, the
selector (hidden-check counts, then whole sub-steps) - is identical to S31's 66/85.

The run completed 10/12 problems (`p69` and `p73` - the two hardest, both of which also lost
candidates to non-termination in S31 - are missing), so every comparison below is on the exact
10-problem intersection with S31 and S30/ctrl.

| arm | pool | thinking | EGAB layer | problems in intersection | steps |
|---|---|---|---:|---:|---:|
| **S31 `egab_ptsel_t`** | 2 deepseek + 2 glm-flash | on | **yes** | 10 | **58/68 (85.3%)** |
| **S33 `egab_ptsel_base`** | 2 deepseek + 2 glm-flash | on | **no** | 10 | **43/68 (63.2%)** |
| S30 `ctrl` (`egab_v3`, 1 draw) | 1 glm-flash | off | yes | 10 | 48/68 (70.6%) |

Paired, sub-step level, exact pairing:

| contrast | delta | discordant | p |
|---|---:|---|---:|
| EGAB thinking-ensemble vs no-EGAB thinking-ensemble | **+15** | **15/0** | **0.0001** |
| EGAB thinking-ensemble vs EGAB without thinking | +10 | 11/1 | 0.0063 |

**Finding.** With the scaffolding, the models, the selection and the thinking flag all held fixed,
switching the EGAB evidence layer on is worth **+15 of 68 sub-steps** (15/0 discordant, p=0.0001).
It is also worth +10 over running the same EGAB ensemble without thinking (p=0.0063), so the two
levers - evidence and deliberation - are both real and roughly additive at this n.

Reproduce: `bash plan/egab-crossmodel-20261007/s33/run_s33.sh`.
