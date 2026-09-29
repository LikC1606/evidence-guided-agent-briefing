# ScienceAgentBench × EGAB pilot (glm-flash) — interim results

Date: 2026-09-29. Status: interim; 33/40 search arms done, 5/10 tasks sealed.
Model: WestlakeHPC `glm-flash` via `codex exec`, reasoning effort medium, 1 seed.
Arms (`sab` preset): Base (official self-debug), Direct-Knowledge (`domain_knowledge`
in the prompt), EGAB (incumbent revision + three-event window + withdrawable prior),
EGAB-NoPrior. Budget 10 rounds, stop at stage 4 (ran and wrote the output file).

Tasks: 1, 3, 16, 18, 85, 21, 53, 29, 37, 58 (non-figure tasks whose gold program
scores SR=1 in this environment; 28 of 38 qualify).

## Sealed evaluation (official harness), tasks 1, 3, 16, 18, 85

| Task | Base | Direct-Knowledge | EGAB | EGAB-NoPrior |
|---|---|---|---|---|
| 1 | 0 | 0 | 0 | 0 |
| 3 | 1 | 0 | 0 | 0 |
| 16 | 0 | 0 | 1 | 0 |
| 18 | 1 | 1 | 0 | 1 |
| 85 | 0 | 0 | 0 | 0 |
| SR | 2/5 | 1/5 | 1/5 | 1/5 |

VER is 5/5 for every arm: all submissions run; most outputs are wrong.

## Search process (all completed arms)

| Arm | Arms | Mean rounds | Stage-0 rounds | Reached stage 4 |
|---|---|---|---|---|
| Base | 10 | 2.5 | 7/25 (28%) | 8/10 |
| Direct-Knowledge | 9 | 2.9 | 7/26 (27%) | 8/9 |
| EGAB | 7 | 2.6 | 7/18 (39%) | 7/7 |
| EGAB-NoPrior | 8 | 2.1 | 3/17 (18%) | 8/8 |

## Reading (provisional)

- Arms differ by one task out of five with one seed; no arm is shown better.
- The public signal only reports whether a program runs and writes its output,
  so most arms stop after 1-3 rounds and SR is decided by whether the first
  runnable program is correct. EGAB's mechanisms (incumbent retention, prior
  withdrawal, window) rarely come into play.
- Knowledge did not help glm-flash here (Direct-Knowledge 1/5 vs Base 2/5).
- EGAB's longer prompt coincides with more non-program replies (stage 0:
  39% vs 18% for EGAB-NoPrior), including writing output to the sandbox path.

## Operational notes

- WestlakeHPC allows about one concurrent request per account (4 simultaneous
  probes: 1×200, 3×429). Runs use `llm_lock` so parallel arms never overlap
  model calls, and exponential backoff on provider errors.
- 10 tasks were excluded because their gold programs fail here: 11/12/13/15
  (900 s timeout), 26/41/72/102 (below threshold), 87/97 (library errors).
