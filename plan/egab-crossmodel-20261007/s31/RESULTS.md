# S31 - thinking draws under the verifier-selected ensemble: 66/85 (77.6%), and the first two never-passed sub-steps ever to flip

Held-out 12 SciCode test problems / 85 sub-steps, R=3, `EGAB_THINK=1` on every call this session
(`_think_extra()` in `scripts/run_scicode_egab.py`). Baseline is `s30/ctrl`: the same 12 problems,
same arm (`egab_v3`), same model (glm-flash), thinking **off** -> 49/85 (57.6%). `s30/think_deepseek`
(one thinking draw, 59/85) is the strongest single run recorded.

| run | pool | think | problems | steps | acc |
|---|---|---|---:|---:|---:|
| `s30/ctrl` | 1 draw glm-flash | off | 12 | 49/85 | 57.6% |
| `s30/think_deepseek` | 1 draw deepseek | on | 12 | 59/85 | 69.4% |
| `s31b/ptsel_t2` | 2 draws deepseek | on | 12 | 61/85 | 71.8% |
| `s31/ptsel_t` | 2 deepseek + 2 glm-flash | on | **11** | 62/76 | **81.6%** |
| **hybrid** (s31 on 11 + s31b on p73) | see note | on | 12 | **66/85** | **77.6%** |

**Findings**

- **The thinking ensemble is 66/85 = 77.6%**, +17 sub-steps over the control (McNemar 18/1
  discordant, **p=0.0001**), +7 over a single strong thinking draw (7/0, **p=0.0156**) and +5 over
  the deepseek-only ensemble (6/1, p=0.125). It is the best EGAB number recorded on this dataset,
  above the previous best (S27 sample 1, 62/85 = 72.9%).
- **`69.3` and `69.7` flipped.** Two of the fifteen sub-steps that no recorded trajectory had ever
  passed (`scripts/audit_never_passed.py`) now pass, on `p69`, which moves 1/8 -> 4/8. This
  overturns Part XIV's conclusion that no lever reaches the hard core - a stronger solver does.
- **The verifier's pick is the pool maximum on all 23 problems** (both piles), i.e. the selector is
  oracle-optimal over its own candidates; it never picked below the best fixed drawing.
- Thinking helps both models but in different places: `p57` 4/5 and `p69` 4/8 come from a
  glm-flash draw, `p63` 6/6 (a new record) from deepseek. Selection is what combines them.
- `61/85` of the *complete* 12-problem run (`s31b`, deepseek-only, K=2) already beats the best
  fixed single config ever (50-54/85) and is within noise of the best ensemble (62/85, S27).

**Note on the hybrid row.** glm-flash with thinking does not terminate on `p73` inside the
per-call retry budget (`think_glm` was abandoned for the same reason in S30), so `s31/ptsel_t` is
complete on 11/12 problems. The hybrid substitutes `s31b`'s `p73` (deepseek-only, 4/9) - the same
arm and same selector, a smaller pool - and is quoted with that caveat. Every claim above is also
true on the 11-problem intersection alone (62/76, +13, 14/1, p=0.0010).

## S31c - and the lever is *diversity*, exactly the opposite of the non-thinking regime

`s31c` (`--arm egab_ptsel_t3`) is the same thinking ensemble cost-matched to S27/S28's K=4, but
with a single model: 4 draws of `egab_v3`/deepseek.

| run | pool | K | steps | acc |
|---|---|---:|---:|---:|
| `s30/think_deepseek` | 1 draw deepseek, thinking | 1 | 59/85 | 69.4% |
| `s31b/ptsel_t2` | deepseek, thinking | 2 | 61/85 | 71.8% |
| `s31c/ptsel_t3` | deepseek, thinking | 4 | 59/85 | 69.4% |
| `s31/ptsel_t` (11 problems) | deepseek + glm-flash, thinking | 4 | 62/76 | 81.6% |
| **hybrid** | mixed, thinking | 4 | **66/85** | **77.6%** |

- **Four draws of one thinking model are worth exactly one draw: 59 vs 59, 0/0 discordant,
  p=1.0000.** K=2 gives 61 (+2, 0/2, p=0.50) - noise. Adding draws of the *same* model saturates
  immediately once the model is thinking, presumably because the samples collapse onto the same
  reasoning.
- **Every one of the hybrid's +7 steps over `s31c` comes from the glm-flash thinking draws**
  (7/0 discordant, **p=0.0156**): `p57` 2 -> 4/5, `p63` 4 -> 6/6, `p69` 1 -> 4/8 (which is where
  `69.3` and `69.7` flip).
- This is the **mirror image of Part XIII/XIV's S28 result**. There, on non-thinking draws,
  `same4` (4 draws of one config) exactly matched a 4-config diverse pool and tripling the pool to
  9 diverse configs bought nothing - the conclusion was "the gain is best-of-K, not diversity".
  With thinking on, K buys nothing and diversity is the whole gain. The two regimes want opposite
  pools, and a pool built for one is the wrong pool for the other.

Reproduce: `bash plan/egab-crossmodel-20261007/s31/run_s31.sh`, `run_s31b.sh`, `run_s31c.sh`;
`python scripts/analyze_scicode_s31.py`. Pools: `PTSEL_T_POOL`, `PTSEL_T2_POOL`, `PTSEL_T3_POOL`.
