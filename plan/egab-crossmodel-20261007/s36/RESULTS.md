# S36 - EGAB on a *third* weak method: CoVe (Chain-of-Verification)

Date: 2026-10-13. Held-out 12 SciCode test problems / 85 sub-steps, R=3, no tools, incumbent
retention, identical per-round call budget in every arm. Same protocol as S34/S35; only the weak
method changes.

**Why CoVe.** S34 (Reflexion) critiques the *solution*; S35 (APO) critiques the *instructions*. CoVe
(Dhuliawala et al. 2023, "Chain-of-Verification Reduces Hallucination in LLMs") attacks a third
axis: it makes the model **simulate a verifier** - draft the verification questions a hidden test
would ask, answer them from the task text and its own code alone, then revise. It is the closest
structural analogue of EGAB - same loop shape - but one verifier is imagined and the other is
*measured*. If EGAB's value is the real evidence rather than the loop shape, EGAB should add on top
of CoVe exactly as it did on the other two.

Arms:
- `cove` - write 2-3 verification questions about the step, answer them from the task text and the
  code (marking anything unestablishable UNKNOWN), revise. **No verifier, no hidden-check counts,
  no error messages, no domain brief.**
- `cove_egab` - the same scaffold plus the EGAB layer (routed domain brief in the base prompt,
  diagnostic verifier evidence in every repair round; expected values never shown).

## Results (held-out 12 / 85 sub-steps)

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| **`cove`** (weak baseline) | glm-flash | **36/85** | **42.4%** |
| **`cove`** (weak baseline) | deepseek | **30/85** | **35.3%** |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`cove_egab`** | glm-flash | **47/85** | **55.3%** |
| **`cove_egab`** | deepseek | **43/85** | **50.6%** |

Paired, sub-step level, exact pairing:

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`cove_egab` vs `cove`** | **glm-flash** | **+11** | **11/0** | **0.0010** |
| **`cove_egab` vs `cove`** | **deepseek** | **+13** | **16/3** | **0.0044** |
| `cove` vs `base` | glm-flash | +1 | 4/3 | 1.0000 |
| `cove` vs `base` | deepseek | -5 | 6/11 | 0.33 |

## Findings

- **CoVe alone is null**: 36 vs 35 against `base` on glm-flash (4/3 discordant, p=1.00) and *below*
  `base` on deepseek (30 vs 35, p=0.33). Simulating a verifier, with no access to the real one, adds
  nothing: the questions the model invents are exactly the questions it already believes it has
  answered correctly - so the "verification" cannot surface the invariant the hidden check actually
  tests. This is the sharpest version of the EGAB thesis so far, because the *loop shape* is
  identical to EGAB's; only the evidence differs.
- **EGAB on top of CoVe is worth +11 sub-steps (11/0, p=0.0010) on glm-flash and +13 (16/3,
  p=0.0044) on deepseek.** Every glm move is in EGAB's direction.
- `cove_egab` (47/85) sits just below `egab_v3` (49/85), i.e. adding the CoVe scaffold to EGAB costs
  nothing measurable (-2, well inside noise); the scaffold is again neither a substitute nor an
  obstacle.

## Cross-method summary (S34 + S35 + S36)

| weak method | own effect vs `base` | + EGAB | model | delta | p |
|---|---|---:|---|---:|---:|
| Reflexion (critique the solution) | +4 (p=0.34) | 39 -> 53 | glm-flash | +14 | 0.0005 |
| Reflexion | +4 (p=0.34) | 35 -> 46 | deepseek | +11 | 0.0074 |
| APO (critique the instructions) | **+0 (p=1.00)** | 35 -> 52 | glm-flash | **+17** | **<0.0001** |
| APO | **+0 (p=1.00)** | 30 -> 40 | deepseek | +10 | 0.0129 |
| CoVe (simulate a verifier) | **+1 (p=1.00)** | 36 -> 47 | glm-flash | +11 | 0.0010 |
| CoVe | -5 (p=0.33) | 30 -> 43 | deepseek | +13 | 0.0044 |

Six of six replications are positive and significant, across three methods from three families and
two base models. The three methods' own effects against `base` are +4, +0 and +1.

Reproduce: `bash plan/egab-crossmodel-20261007/s36/run_s36.sh`.
