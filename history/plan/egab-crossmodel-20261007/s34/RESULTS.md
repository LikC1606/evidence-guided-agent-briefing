# S34 - EGAB applied on top of Reflexion, an existing weak agent method

Date: 2026-10-12. Held-out 12 SciCode test problems / 85 sub-steps, R=3, no tools, incumbent
retention, identical per-round call budget everywhere.

**Baseline choice.** Reflexion is the canonical deliberately-weak agent method and the exact foil
for EGAB: its only signal is the model's *own* critique of its *own* code - no verifier, no
hidden-check counts, no error messages, no domain brief. If EGAB's claim ("the useful evidence
lives outside the model") is right, bolting the EGAB layer onto Reflexion should move a lot, and
the Reflexion scaffold should add little on its own.

Arms (`scripts/run_scicode_egab.py`):
- `reflexion` - repair round payload is a self-critique prompt with **no external evidence**.
- `reflexion_egab` - the same self-critique **plus** the EGAB layer: the routed domain brief in the
  base prompt and the diagnostic verifier evidence (hidden-check outcomes, never the expected
  values) in every repair round.
- Anchors: `base` (plain repair loop, no method), `egab_v3` (EGAB alone, no reflexion scaffold).

## Results (held-out 12, 85 sub-steps)

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| `reflexion` | glm-flash | 39/85 | 45.9% |
| `reflexion` | deepseek | 35/85 | 41.2% |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`reflexion_egab`** | glm-flash | **53/85** | **62.4%** |
| **`reflexion_egab`** | deepseek | **46/85** | **54.1%** |

## Paired tests (sub-step level, exact pairing)

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| `reflexion` vs `base` | glm-flash | +4 | 7/3 | 0.34 |
| **`reflexion_egab` vs `reflexion`** | **glm-flash** | **+14** | **15/1** | **0.0005** |
| **`reflexion_egab` vs `reflexion`** | **deepseek** | **+11** | **13/2** | **0.0074** |
| `reflexion_egab` vs `egab_v3` | glm-flash | +4 | 8/4 | 0.39 |
| `egab_v3` vs `base` | glm-flash | +14 | 18/4 | 0.0043 |

## Findings

- **EGAB on top of Reflexion: +14 sub-steps (45.9% -> 62.4%, p=0.0005) on glm-flash and +11
  (41.2% -> 54.1%, p=0.0074) on deepseek**, 15/1 and 13/2 discordant. Two models, same direction,
  both significant, on a method whose own effect is nil.
- **Reflexion itself is not separable from doing nothing** (+4 over `base`, 7/3, p=0.34). It is a
  genuinely weak baseline: self-critique without external evidence does not tell the model which
  invariant is actually violated.
- **The EGAB effect is the same size whether or not the reflexion scaffold is present**
  (+14 over base for `egab_v3`, +14 over reflexion for `reflexion_egab`). The scaffold adds +4
  nominal (p=0.39), i.e. it neither helps reliably nor blocks the evidence layer.
- So EGAB is *portable onto a weak existing method*: it does not need the method to be good, and it
  does not need the method to be modified. The numbers land at 62.4% / 54.1%, above EGAB-alone
  (57.6%) and far above the method it was applied to (45.9% / 41.2%).

Reproduce:

```bash
bash plan/egab-crossmodel-20261007/s34/run_s34.sh      # 4 arms x 12 problems, R=3
```

Data: `plan/egab-crossmodel-20261007/s34/{reflexion,reflexion_egab}_{glm,ds}/runs_*.jsonl`.
