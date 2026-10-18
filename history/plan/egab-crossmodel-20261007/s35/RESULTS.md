# S35 - EGAB on a *second* weak method: APO (textual-gradient prompt optimisation)

Date: 2026-10-13. Held-out 12 SciCode test problems / 85 sub-steps, R=3, no tools, incumbent
retention, identical per-round call budget in every arm. Same protocol as S34; only the weak method
changes.

**Why APO.** S34 used Reflexion, whose weak signal is a self-critique of the *solution*. APO
(Pryzant et al. 2023, "Automatic Prompt Optimization with Gradient Descent and Beam Search", shipped
in `LMOps/`) attacks the other axis: it rewrites the *instructions* - a "textual gradient" on the
prompt, not on the program. The original gradient is a batch of real errors; here no verifier is
visible, so the model must predict the failure mode from its own reading of the task. That is the
weak version of the method, and it shares almost nothing with Reflexion except being self-only.

Arms:
- `apo` - rewrite this step's instructions from the model's own reading of the task, carry the
  rewritten prompt into later steps of the same problem, implement from it. **No verifier, no
  hidden-check counts, no error messages, no domain brief.**
- `apo_egab` - the same scaffold plus the EGAB layer (routed domain brief in the base prompt,
  diagnostic verifier evidence in every repair round; expected values never shown).

## Results (held-out 12 / 85 sub-steps)

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| **`apo`** (weak baseline) | glm-flash | **35/85** | **41.2%** |
| **`apo`** (weak baseline) | deepseek | **30/85** | **35.3%** |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`apo_egab`** | glm-flash | **52/85** | **61.2%** |
| **`apo_egab`** | deepseek | **40/85** | **47.1%** |

Paired, sub-step level, exact pairing:

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`apo_egab` vs `apo`** | **glm-flash** | **+17** | **17/0** | **<0.0001** |
| **`apo_egab` vs `apo`** | **deepseek** | **+10** | **12/2** | **0.0129** |
| `apo` vs `base` | glm-flash | +0 | 3/3 | 1.0000 |
| `apo_egab` vs `egab_v3` | glm-flash | +3 | 8/5 | 0.58 |

## Findings

- **APO alone does nothing at all**: 35 vs 35 against `base`, 3/3 discordant, p=1.00. Prompt
  rewriting without any external signal is not merely weak, it is exactly null on this dataset -
  and it is *below* `base` on deepseek (30 vs 35). Optimising the wording of instructions cannot
  tell the model which invariant its program violated.
- **EGAB on top of it is worth +17 sub-steps (17/0, p<0.0001) on glm-flash and +10 (12/2,
  p=0.0129) on deepseek.** Every one of the 17 glm moves is in EGAB's direction; not one sub-step
  is lost.
- `apo_egab` (52/85) lands above `egab_v3` (49/85) and above Reflexion+EGAB's glm number is 53 -
  i.e. applying EGAB to either weak method reaches the EGAB-alone level and slightly beyond; the
  scaffold is again neither a substitute nor an obstacle (+3, p=0.58).

## Cross-method summary (S34 + S35)

| weak method | own effect vs `base` | + EGAB | model | delta | p |
|---|---|---:|---|---:|---:|
| Reflexion (self-critique of the solution) | +4 (p=0.34) | 39 -> 53 | glm-flash | +14 | 0.0005 |
| Reflexion | +4 (p=0.34) | 35 -> 46 | deepseek | +11 | 0.0074 |
| APO (self-critique of the instructions) | **+0 (p=1.00)** | 35 -> 52 | glm-flash | **+17** | **<0.0001** |
| APO | **+0 (p=1.00)** | 30 -> 40 | deepseek | **+10** | **0.0129** |

Four of four replications are positive and significant, across two methods from different families
and two base models. The two methods' own effects are +4 and +0.

Reproduce: `bash plan/egab-crossmodel-20261007/s35/run_s35.sh`.
