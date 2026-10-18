# EGAB on weak existing AI-scientist methods (Part XVI, consolidated)

Date: 2026-10-13.

This note consolidates the four portability experiments S34-S37. Each takes an existing, published
"AI scientist" method that is deliberately weak on SciCode, runs it unchanged, and runs it again with
the EGAB evidence layer bolted on. The question is narrow: **does EGAB add anything on top of a host
method that, by itself, is indistinguishable from doing nothing?**

## Protocol (identical in all four experiments)

- Dataset: held-out 12 SciCode `test` problems / 85 sub-steps
  (`11,58,57,63,60,64,65,66,68,71,69,73`).
- `R=3` repair rounds per sub-step, incumbent retention (the best-scoring attempt is kept).
- No tools, no execution by the model, no access to expected values.
- **Identical per-round call budget in every arm**; `X` and `X_egab` differ only in the payload of the
  repair rounds, plus the routed domain brief in the base prompt for `X_egab`.
- Shared anchors: `base` (plain agent loop: no brief, no diagnostics) = 35/85 (41.2%); `egab_v3`
  (EGAB alone, no host method) = 49/85 (57.6%). Both glm-flash.
- Two base models per method: glm-flash and deepseek.

## The four host methods

| method | family | what is weak about it here |
|---|---|---|
| **Reflexion** (S34) | critique the *solution* | the only signal is the model's own critique of its own code |
| **APO** (S35) | critique the *instructions* | textual gradient on the prompt, predicted (no real errors) |
| **CoVe** (S36) | simulate a *verifier* | drafts and then answers verification questions about its own code |
| **Self-Discover** (S37) | compose a *reasoning structure* | SELECT/ADAPT/IMPLEMENT over a fixed list of generic reasoning modules |

Every host removes exactly what EGAB supplies: an external, measured signal. CoVe is the sharpest foil
because its loop shape is *identical* to EGAB's - the only difference is that its verifier is imagined
while EGAB's is real.

## Results (held-out 12 / 85 sub-steps)

| host method | model | host alone | host + EGAB | delta | relative | discordant | p |
|---|---|---:|---:|---:|---:|---:|---:|
| **APO** | glm-flash | 35/85 | **52/85** | **+17** | +49% | **17/0** | **<0.0001** |
| **Self-Discover** | deepseek | 29/85 | **46/85** | **+17** | **+59%** | **18/1** | **0.0001** |
| Reflexion | glm-flash | 39/85 | 53/85 | +14 | +36% | 15/1 | 0.0005 |
| Self-Discover | glm-flash | 37/85 | 51/85 | +14 | +38% | 16/2 | 0.0013 |
| CoVe | deepseek | 30/85 | 43/85 | +13 | +43% | 16/3 | 0.0044 |
| Reflexion | deepseek | 35/85 | 46/85 | +11 | +31% | 13/2 | 0.0074 |
| CoVe | glm-flash | 36/85 | 47/85 | +11 | +31% | 11/0 | 0.0010 |
| APO | deepseek | 30/85 | 40/85 | +10 | +33% | 12/2 | 0.0129 |

**Headline.** The best improvement is **+17 sub-steps**, reached twice: `APO`/glm-flash (35 -> 52,
17/0, p<0.0001) and `Self-Discover`/deepseek (29 -> 46, 18/1, p=0.0001 - also the largest *relative*
gain, +59%). Eight of eight replications are positive and significant (p <= 0.013). Mean gain across
the eight cells: **+13.4 sub-steps**.

## What the host method is worth on its own (vs `base`)

| host method | model | host alone | `base` | delta | discordant | p |
|---|---|---:|---:|---:|---:|---:|
| Reflexion | glm-flash | 39/85 | 35/85 | +4 | 7/3 | 0.34 |
| Reflexion | deepseek | 35/85 | 35/85 | +0 | 7/7 | 1.00 |
| APO | glm-flash | 35/85 | 35/85 | +0 | 3/3 | 1.00 |
| APO | deepseek | 30/85 | 35/85 | -5 | 5/10 | 0.30 |
| CoVe | glm-flash | 36/85 | 35/85 | +1 | 4/3 | 1.00 |
| CoVe | deepseek | 30/85 | 35/85 | -5 | 6/11 | 0.33 |
| Self-Discover | glm-flash | 37/85 | 35/85 | +2 | 5/3 | 0.73 |
| Self-Discover | deepseek | 29/85 | 35/85 | -6 | 5/11 | 0.21 |

**Not one host method beats the plain agent loop** on this dataset; on deepseek every one of them is at
or below `base`. Their own effects are +4, +0, +1, +2 (glm-flash) and +0, -5, -5, -6 (deepseek), none
significant. Mean own effect: **-1.1 sub-steps**.

## Does the scaffold obstruct EGAB? (host + EGAB vs EGAB alone, glm-flash)

| host + EGAB | steps | `egab_v3` alone | delta | discordant | p |
|---|---:|---:|---:|---:|---:|
| Reflexion + EGAB | 53/85 | 49/85 | +4 | 8/4 | 0.39 |
| APO + EGAB | 52/85 | 49/85 | +3 | 8/5 | 0.58 |
| Self-Discover + EGAB | 51/85 | 49/85 | +2 | 5/3 | 0.73 |
| CoVe + EGAB | 47/85 | 49/85 | -2 | 4/6 | 0.75 |

All four land statistically level with EGAB alone (|delta| <= 4, p >= 0.39). The scaffold is neither a
substitute for the evidence layer nor an obstacle to it.

## Findings

1. **EGAB's contribution survives being loaded onto a null method.** Applied unchanged to four weak,
   published methods from four different families it recovers +10 to +17 sub-steps (all p < 0.05),
   moving each host from ~nothing up to roughly the EGAB-alone level (47-53/85).
2. **The four host families fail for the same reason**: none of them can tell the model *which*
   invariant its program violated. Simulated verification, prompt rewriting, self-critique and
   reasoning-structure composition all re-arrange what the model already believes.
3. **CoVe isolates the mechanism.** Identical loop, one difference (imagined vs measured verifier),
   null effect (+1, p=1.00). What EGAB contributes is therefore *not* the loop shape, the repair
   discipline or the extra deliberation - it is the real evidence.
4. **No interference.** Adding EGAB to a host that is not separable from `base` yields a system that is
   not separable from EGAB alone. The evidence layer dominates whatever the host does.

## Reproduce

```bash
bash plan/egab-crossmodel-20261007/s34/run_s34.sh   # Reflexion
bash plan/egab-crossmodel-20261007/s35/run_s35.sh   # APO
bash plan/egab-crossmodel-20261007/s36/run_s36.sh   # CoVe
bash plan/egab-crossmodel-20261007/s37/run_s37.sh   # Self-Discover
python scripts/analyze_weak_method_portability.py   # tables above
```

Artifacts: arms `reflexion`/`reflexion_egab` (`REFLEXION_ARMS`), `apo`/`apo_egab` (`APO_ARMS`,
`_extract_apo`, `APO_CARRY`), `cove`/`cove_egab` (`COVE_ARMS`), `selfdiscover`/`selfdiscover_egab`
(`SELFDISCOVER_ARMS`, `REASONING_MODULES`) in `scripts/run_scicode_egab.py`. Per-experiment notes:
`s34/RESULTS.md` .. `s37/RESULTS.md`. Survey narrative: Part XVI of
`plan/egab-stronger-20261006/SURVEY.md`.

## Caveats

- One seed per cell; each cell is 85 paired sub-steps, so the McNemar tests are exact but the design is
  a single replication per (method, model). The pattern is consistent across eight cells, which is the
  real evidence.
- The host methods are *weak versions* of the originals: their usual external signal (real errors for
  APO, a real verifier for CoVe) is removed on purpose. A strong implementation of any of them would
  overlap EGAB by construction.
- Not yet tested: Multi-Agent Debate, Least-to-Most, Self-Refine, Tree-of-Thoughts.
