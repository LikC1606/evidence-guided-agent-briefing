# ScienceAgentBench × EGAB pilot (glm-flash) — results

Date: 2026-09-29. Status: complete (40/40 arms searched and sealed).
Model: WestlakeHPC `glm-flash` via `codex exec`, reasoning effort medium, 1 seed.
Arms (`sab` preset): Base (official self-debug), Direct-Knowledge (`domain_knowledge`
in the prompt), EGAB (incumbent revision + three-event window + withdrawable prior),
EGAB-NoPrior. Budget 10 rounds, stop at stage 4 (ran and wrote the output file).

Tasks: 1, 3, 16, 18, 85, 21, 53, 29, 37, 58 (non-figure tasks whose gold program
scores SR=1 in this environment; 28 of 38 qualify).

## Sealed evaluation (official harness)

1 = success (SR), 0 = fail; r = search rounds used.

| Task | Base | Direct-Knowledge | EGAB | EGAB-NoPrior |
|---|---|---|---|---|
| 1 | 0 r2 | 0 r2 | 0 r7 | 0 r2 |
| 3 | 1 r1 | 0 r1 | 0 r3 | 0 r1 |
| 16 | 0 r2 | 0 r2 | 1 r1 | 0 r1 |
| 18 | 1 r3 | 1 r1 | 0 r2 | 1 r2 |
| 85 | 0 r1 | 0 r1 | 0 r2 | 0 r2 |
| 21 | 0 r3 | 0 r5 | 0 r5 | 0 r10 |
| 53 | 1 r2 | 1 r1 | 1 r1 | 1 r3 |
| 29 | 0 r1 | 0 r9 | 0 r5 | 0 r2 |
| 37 | 0 r9 | 0 r10 | 0 r10 | 0 r4 |
| 58 | 0 r1 | 0 r3 | 0 r2 | 0 r10 |

| Arm | SR | VER | Reached stage 4 | Mean rounds | Stage-0 rounds | Fallbacks |
|---|---|---|---|---|---|---|
| Base | 3/10 | 8/10 | 8/10 | 2.5 | 7/25 (28%) | 0 |
| Direct-Knowledge | 2/10 | 9/10 | 9/10 | 3.5 | 10/35 (29%) | 0 |
| EGAB | 2/10 | 9/10 | 9/10 | 3.8 | 11/38 (29%) | 0 |
| EGAB-NoPrior | 2/10 | 8/10 | 8/10 | 3.7 | 9/37 (24%) | 0 |

## Reading

- No arm is shown better: SR differs by one task, one seed, and the arms solve
  different tasks (3 only Base, 16 only EGAB; 53 all four).
- Knowledge did not help glm-flash: Direct-Knowledge and EGAB both see
  `domain_knowledge` and score 2/10, against 3/10 for Base.
- Running is not being right: 8-9/10 submissions run, 2-3/10 are correct. The
  public signal only reports whether a program runs and writes its output, so
  EGAB's mechanisms (incumbent retention, prior withdrawal, window) have no
  correctness signal to act on.
- Correction to the interim note: on the first five tasks EGAB had more stage-0
  (non-program) replies (39% vs 18% for EGAB-NoPrior). Over all ten tasks the
  arms are at 24-29%, so that difference did not hold.

## Operational notes

- WestlakeHPC allows about one concurrent request per account (4 simultaneous
  probes: 1×200, 3×429). Runs use `llm_lock` so parallel arms never overlap model
  calls, plus exponential backoff; one 429 episode from another client on the
  same account contaminated one arm, which was set aside and rerun.
- Sealing: the harness names per-task images by instance id only, so arms were
  first scored one after another; `--parallel-groups 4` gives each arm its own
  image names and scored the last 20 arms in about 15 minutes.
- 10 tasks were excluded because their gold programs fail here: 11/12/13/15
  (900 s timeout), 26/41/72/102 (below threshold), 87/97 (library errors).
- Raw outputs stay in `artifacts/sab-pilot-glm/` (not in git): they include
  benchmark-derived files the authors ask not to redistribute.
