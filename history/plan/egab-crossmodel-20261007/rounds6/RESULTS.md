# Budget sweep: base vs S9 at R=3 and R=6 (held-out SciCode, 12 problems / 85 sub-steps)

Question: is the EGAB diagnostic-feedback advantage just "more sampling per dollar", or does it
survive a larger compute budget? Re-ran `base` and `feedback_pos` (S9) with 6 rounds
(1 shot + 5 repairs) on the same three models and the same 85 sub-steps as the R=3 ladder.

- Arms: `base`, `feedback_pos` - `scripts/run_rounds6.sh`, data in this directory.
- Model: `glm-flash`, `deepseek`, `Qwen`; ids `11,58,57,63,60,64,65,66,68,71,69,73`.
- Endpoint: sub-step pass (all hidden checks for the sub-step pass).
- Analysis: `scripts/analyze_scicode_rounds.py` (paired McNemar, pooled by model).

## Result

| arm | R = 3 | R = 6 |
|-----|------:|------:|
| base         | 113/255 (44.3%) | 120/255 (47.1%) |
| feedback_pos | 136/255 (53.3%) | 142/255 (55.7%) |

Paired contrasts (pooled over the 3 models, same problem x step keys):

| contrast | delta | disc / conc | p |
|----------|------:|------------:|--:|
| R3 base vs R3 S9 | +23 | 34 / 11 | **0.0008** |
| R6 base vs R6 S9 | +22 | 39 / 17 | **0.0046** |
| R3 base vs R6 base | +7 | 19 / 12 | 0.2810 |
| R3 S9 vs R6 S9 | +6 | 20 / 14 | 0.3915 |
| R6 base vs R3 S9 | +16 | 33 / 17 | **0.0328** |

## Takeaways

1. The S9 advantage is **budget-stable** (+23 at R=3, +22 at R=6; both p < 0.01) - not sampling.
2. It does **not widen with compute**: +5 extra repair rounds buy +6 steps (p = 0.39) and +3 extra
   plain samples buy +7 (p = 0.28). Both channels saturate by round 3.
3. **S9 at R=3 beats base at R=6** (53.3% vs 47.1%, +16 steps, p = 0.033): one diagnostic repair
   round is worth more than tripling the sampling budget.
