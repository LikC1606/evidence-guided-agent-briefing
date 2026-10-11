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

Reproduce: `bash plan/egab-crossmodel-20261007/s31/run_s31.sh` and `run_s31b.sh`;
`python scripts/analyze_scicode_s31.py`. Pools: `PTSEL_T_POOL`, `PTSEL_T2_POOL`.
