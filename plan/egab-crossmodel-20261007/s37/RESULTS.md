# S37 - EGAB on a *fourth* weak method: Self-Discover (self-composed reasoning structure)

Date: 2026-10-13. Held-out 12 SciCode test problems / 85 sub-steps, R=3, no tools, incumbent
retention, identical per-round call budget in every arm. Same protocol as S34/S35/S36; only the weak
method changes.

**Why Self-Discover.** The first three weak methods are all *critique* variants - Reflexion critiques
the solution, APO the instructions, CoVe simulates a verifier. Self-Discover (Zhou et al. 2024,
"Self-Discover: Large Language Models Self-Compose Reasoning Structures") is from a fourth family:
it composes a *reasoning structure*. From a fixed list of generic reasoning modules it SELECTs the
2-3 that bear on the step, ADAPTs each into a concrete instruction, and IMPLEMENTs from that
structure. The modules carry no domain content, so the method can only re-arrange what the model
already knows - which is exactly the contrast EGAB's routed domain units are meant to make.

Arms:
- `selfdiscover` - SELECT/ADAPT/IMPLEMENT over the generic module list. **No verifier, no
  hidden-check counts, no error messages, no domain brief.**
- `selfdiscover_egab` - the same scaffold plus the EGAB layer (routed domain brief in the base
  prompt, diagnostic verifier evidence in every repair round; expected values never shown).

## Results (held-out 12 / 85 sub-steps)

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| **`selfdiscover`** (weak baseline) | glm-flash | **37/85** | **43.5%** |
| **`selfdiscover`** (weak baseline) | deepseek | **29/85** | **34.1%** |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`selfdiscover_egab`** | glm-flash | **51/85** | **60.0%** |
| **`selfdiscover_egab`** | deepseek | **46/85** | **54.1%** |

Paired, sub-step level, exact pairing:

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`selfdiscover_egab` vs `selfdiscover`** | **glm-flash** | **+14** | **16/2** | **0.0013** |
| **`selfdiscover_egab` vs `selfdiscover`** | **deepseek** | **+17** | **18/1** | **0.0001** |
| `selfdiscover` vs `base` | glm-flash | +2 | 5/3 | 0.73 |
| `selfdiscover` vs `base` | deepseek | -6 | 5/11 | 0.21 |
| `selfdiscover_egab` vs `egab_v3` | glm-flash | +2 | 5/3 | 0.73 |

## Findings

- **Self-Discover alone is null**: 37 vs 35 against `base` on glm-flash (5/3, p=0.73) and *below*
  `base` on deepseek (29 vs 35, p=0.21). Re-arranging generic reasoning modules - decompose, check
  units, check shapes, reuse the earlier helper - cannot tell the model *which* invariant its program
  violated. Selecting from a list of platitudes is not knowledge.
- **EGAB on top of it is worth +14 sub-steps (16/2, p=0.0013) on glm-flash and +17 (18/1,
  p=0.0001) on deepseek** - the largest deepseek effect of the four methods.
- `selfdiscover_egab` (51/85) is statistically indistinguishable from `egab_v3` alone (49/85, +2,
  p=0.73); the scaffold is again neither a substitute nor an obstacle.

## Cross-method summary (S34 + S35 + S36 + S37)

| weak method | family | own effect vs `base` | + EGAB | model | delta | p |
|---|---|---|---:|---|---:|---:|
| Reflexion | critique the solution | +4 (p=0.34) | 39 -> 53 | glm-flash | +14 | 0.0005 |
| Reflexion | | +0 (p=1.00) | 35 -> 46 | deepseek | +11 | 0.0074 |
| APO | critique the instructions | +0 (p=1.00) | 35 -> 52 | glm-flash | +17 | <0.0001 |
| APO | | -5 (p=0.30) | 30 -> 40 | deepseek | +10 | 0.0129 |
| CoVe | simulate a verifier | +1 (p=1.00) | 36 -> 47 | glm-flash | +11 | 0.0010 |
| CoVe | | -5 (p=0.33) | 30 -> 43 | deepseek | +13 | 0.0044 |
| Self-Discover | compose a reasoning structure | +2 (p=0.73) | 37 -> 51 | glm-flash | +14 | 0.0013 |
| Self-Discover | | -6 (p=0.21) | 29 -> 46 | deepseek | +17 | 0.0001 |

Eight of eight replications are positive and significant, across four methods from four families and
two base models. The four methods' own effects against `base` are +4, +0, +1 and +2.

Reproduce: `bash plan/egab-crossmodel-20261007/s37/run_s37.sh`.
