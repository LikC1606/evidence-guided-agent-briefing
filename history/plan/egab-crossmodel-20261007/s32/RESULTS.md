# S32 - two attempts to beat 66/85 with the thinking solver (both negative)

Date: 2026-10-12. Held-out 12 SciCode test problems / 85 sub-steps, `EGAB_THINK=1`, deepseek.

| arm | rounds | steps | acc | note |
|---|---:|---:|---:|---|
| `egab_v3` + thinking (S30, R=3) | 3 | 59/85 | 69.4% | reference |
| `v3r5` = `egab_v3` + thinking | 5 | 57/85 | 67.1% | **null** - doubling the repair rounds buys nothing |
| `restart` = `egab_restart` + thinking | 3 | 0/85 | 0.0% | **withdrawn, not a null** |

- **R=5 is a null**: 57 vs 59 at R=3, i.e. the thinking solver's failures are not "needs more repair
  rounds". Same shape as every earlier budget sweep on this dataset (Parts V.6, VIII.3).
- **The restart run is a harness failure, not a result**: with thinking on, the coherent-restart arm
  emitted no extractable code on any sub-step (16 errors on `p69` alone) and scored 0/85. The
  `egab_restart` protocol was written for the non-thinking reply shape; it is withdrawn here rather
  than reported as a 0%. Fixing the interaction is a separate task and is not on the critical path.
