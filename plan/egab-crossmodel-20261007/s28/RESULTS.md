# S28 - is the best-of-K gain about diversity, or about K?

Held-out 12 SciCode test problems / 85 sub-steps. `egab_ptsel*` = run K whole-problem
trajectories per problem, then keep the one the verifier (per-step hidden-check counts, never the
expected values) scores highest. Full write-up: `plan/egab-stronger-20261006/SURVEY.md` Part XIII.

| pool | K | distinct configs | selected | best fixed config in the pool | paired vs that config | oracle over its own candidates |
|---|---:|---:|---:|---:|---|---:|
| S27 sample 1 (offline, s20/s21) | 4 | 2 briefs x 2 models | 62/85 (72.9%) | 54/85 | +8, 8/0, p=0.0078 | 62/85 (100%) |
| S27 sample 2 (`../s27/rep`) | 4 | 2 briefs x 2 models | 58/85 (68.2%) | 51/85 | +7 | 58/85 (100%) |
| `pool9/runs_egab_ptsel2.jsonl` | 9 | 3 briefs x 3 models | 56/85 (65.9%) | 50/85 | +6, 8/2, p=0.109 | 56/85 (100%) |
| `same4/runs_egab_ptsel_same.jsonl` | 4 | **1** (`egab_v3`/glm-flash) | 58/85 (68.2%) | 54/85 | +4, 4/0, p=0.125 | 58/85 (100%) |

**Findings**

- Tripling the pool to nine diverse configurations bought nothing (56 vs 58 at K=4).
- The K=4 control with a *single* configuration matched the K=4 diverse pool exactly; paired at
  sub-step level they are indistinguishable (58 vs 58, 5/5 discordant, p=1.00).
- Every pool beats its own best fixed configuration (+8 / +7 / +6 / +4; 26 discordant sub-steps
  against 2 across the four pools). So the effect is real but it is *best-of-K*, and K=4 is where
  the value is; configuration diversity is not the lever.
- Per-problem variance dominates: `p73` scores 0/9 for eight of `pool9`'s nine draws and 1 for the
  ninth, while the same `egab_v3`/Qwen that scored 4/9 in S27 sample 2 scored 0/9 here. `same4`
  meanwhile recovered `p57` to 4/5 and `p71` to 9/9 (S27: 2 and 8).
- Residual: 15 sub-steps have never been passed by any of ~1150 recorded trajectories
  (`scripts/audit_never_passed.py`), including four of `p69`'s eight and four of `p73`'s last
  five. Selection cannot reach a trajectory that does not exist.

Reproduce: `python scripts/analyze_scicode_s28.py`;
`python scripts/analyze_scicode_s27.py --skip-sample1 --ptsel <run file>`.
Runs: `pool9/` used `--arm egab_ptsel2 --rounds 3 --jobs 4`; `same4/` used
`--arm egab_ptsel_same --rounds 3 --jobs 2` (~4.5 h wall clock combined on the hpc endpoint).
