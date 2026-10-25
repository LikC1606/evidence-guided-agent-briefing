# S20 / IX - precise knowledge extraction for the EGAB brief

Question: EGAB's brief is supposed to hand the model the knowledge the problem needs. Does making
that extraction *precise* improve the result?

## What was fixed

`scicode_protocol.route_units` (v1) scored domains by raw substring counts over the problem-level
text and defaulted to `numerical_linear_algebra` on a zero score. Measured on the 12 held-out
problems it attached the right knowledge to only **6/12** (Black-Scholes -> `bio_chem`, TOV ->
`stat_mech_md`, Kolmogorov-Crespi and LEG/Dyson -> the arbitrary default; p71 got both `quantum`
and `bio_chem` on a tie).

`scripts/scicode_route_v2.py` replaces it with a 12-domain taxonomy, word-boundary distinct-term
scoring, **per-sub-step** routing, **abstention** (no default), and an extracted **reuse contract**
(the exact signatures of all earlier functions + which ones this step's description requires;
55/291 = 19% of test sub-steps name one). Precision: **12/12** top-1 and top-2 (`scripts/eval_scicode_routing.py`).

## Does it help? No.

Held-out SciCode, 3 models x 85 sub-steps, R=3; two independent samples pooled
(`plan/egab-crossmodel-20261007/{s20,s20rep}`, analysis `scripts/analyze_scicode_ix.py`).

| arm | what it carries | steps |
|-----|-----------------|------:|
| base | nothing | 226/510 (44.3%) |
| feedback_diag (S3) | diagnostics | 278/510 (54.5%) |
| feedback_pos (S9) | diagnostics + passing evidence | 272/510 (53.3%) |
| egab_v3 | protocol + v1 routed units + diagnostics | 280/510 (54.9%) |
| egab_v3n | protocol + diagnostics, no routed units | 267/510 (52.4%) |
| egab_route2 | v2 precise units, no feedback | 119/255 (46.7%) |
| egab_route3 | v2 precise units + reuse contract, no feedback | 107/255 (42.0%) |
| egab_route2fb | v2 precise units + diagnostics | 138/255 (54.1%) |
| egab_route3fb | v2 precise units + reuse contract + diagnostics | 132/255 (51.8%) |

Paired: egab_v3 vs base +54 (p<1e-4); egab_v3 vs S3 +2 (p=0.91); route2fb vs egab_v3 -7
(p=0.30); route3fb vs egab_v3 -13 (p=0.053); egab_v3 vs egab_v3n +13 (p=0.15).

* **Knowledge alone is null**: precise brief 46.7%, precise + reuse contract 42.0%, base 44.3%.
* **Precise routing is not better than imprecise routing** once diagnostics are present (-7 / -13).
* **The +17 "routed units" signal from sample 1 did not replicate**: s1 +17 (p=0.0095),
  s2 -4 (p=0.60); per-model pooled glm-flash +4 (p=0.57), deepseek +7 (p=0.19), Qwen +2 (p=0.83).

Verdict: the "extract the needed knowledge more precisely" hypothesis is falsified on this
dataset. The verifier diagnostic is the only lever; the brief is inert on top of it.
See SURVEY.md Part IX.

Note: `plan/egab-crossmodel-20261007/s20rep/` and the two completed `s20/glm-flash` runs were
produced after the lab NFS (`/run/determined/workdir/data`) hit 100% full; a backup of all run
data is at `/run/determined/workdir/home/egab_backup_20261009/`.
