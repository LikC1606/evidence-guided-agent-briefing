# Genetics batch: prompt-only evidence audit vs egab

30 episodes: 5 genetics targets (h050, h051, s007, s008, s009) × 3 repeats
× {egab, audit}. Run dir `run-genetics/`, analysis `analyze_genetics.py`.
Baselines are historical (same bank bytes, weak level):
s007 FSS · s008 FFS · s009 SSF · h050 SSF · h051 SSS.

## Result

| arm | success (of 15) | baseline-solvable hit (of 10) | breaks | rescues (of 5) | mean steps |
| --- | --- | --- | --- | --- | --- |
| egab | 9 | 8 | 2 (s008 r2, s009 r1) | 1 (h050 r2) | 65.7 |
| audit | 11 | 8 | 2 (h051 r2, s007 r1) | 3 (h050 r2, s007 r0, s009 r2) | 82.4 |

Paired comparison on the 10 baseline-solvable cells:

- egab fails where audit succeeds: s008 r2, s009 r1 (2 cells)
- egab succeeds where audit fails: h051 r2, s007 r1 (2 cells)
- both succeed: 6 cells; both fail: 0 cells

**Break rate is identical: 2/10 vs 2/10. The two arms simply break different
cells.** The audit rescued three baseline-fail cells instead of one, but that
is 3/5 vs 1/5 on five cells (no significance claim possible) and it cost
~25% more steps (82.4 vs 65.7).

Infra note: egab s007 r0 ended `budget_exhausted` after one call (33820 known
tokens, BudgetExhausted). One cell of 30; it is a baseline-fail cell, so it
does not enter the break comparison.

## What this says

1. The audit does what it claims locally (the note appears whenever fewer than
   two flower observations exist; mean `audit_notes` = 33.8 per audited
   episode) but it does not change the outcome distribution: the same number
   of baseline-solvable cells break.
2. Which repeat breaks is not stable: s008 r2 broke in egab and in the confirm
   batch, but succeeded under audit here; s009 r1 broke in both; s009 r0 broke
   in the confirm batch and succeeded in both arms here. This matches the
   offline result (0/19 targets vary in `initial_observation_sha256` across
   repeats): failure is dominated by per-repeat sampling, not by a stable
   property of the cell.
3. Prompt-level evidence discipline is therefore not a fix. The two failure
   modes seen in the pilot (focus-on-plant as a de-facto answer; answering
   "blue" after two sightings of "medium red flower") are inference failures
   that a presence check cannot see, and a judge that can see them destabilizes
   the loop (invalid output at step 101, thrashing at step 113).

## Consequence

Three mechanism attempts have now been falsified on the same benchmark:

1. always-on compact advice (not replicated / not supported),
2. t=0 admission (no free feature separates breaks from successes; AUC ≈ 0.5),
3. contradiction-based revocation (0/4 revocations) and evidence audit
   (2/10 vs 2/10 breaks).

The remaining honest contribution is the diagnostic/negative paper: the
failure phenomenon is real, silent, and stochastic; neither initial feedback
nor mid-episode corrections move it; what is left is measurement (break /
rescue accounting, silent-failure taxonomy) and the negative evidence itself.
