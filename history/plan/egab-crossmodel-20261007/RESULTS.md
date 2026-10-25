# SciCode x EGAB - cross-model study and harness audit (2026-10-08)

Full write-up: `plan/egab-stronger-20261006/SURVEY.md` Parts V-VI.

## 1. Harness defect found and fixed (`scripts/scicode_cmp.py`)

Some hidden test cases start with `from scicode.compare.cmp import cmp_tuple_or_list`.
The upstream `scicode` package is not on PyPI and the worker never provided it, so those
checks raised `ModuleNotFoundError` for **every** candidate: an unsatisfiable check.

* 7 of the 85 held-out sub-steps (63.1, 60.4, 68.1, 68.2, 73.6, 73.7, 73.8), **0 of 24-25
  runs** each across all arms/models/rounds; 31 of 291 sub-steps of the whole test split;
  every other held-out sub-step passes somewhere.
* Prefix-locked, so the damage was larger: p63.1 is the first sub-step of p63, p68.1-68.2 of
  p68, p73.6-73.8 the last three of p73.
* No other unsatisfiable class: the hidden tests import only numpy/scipy/itertools + scicode.
* Fixed; the four affected problems were re-run for every arm and model
  (`heldout_fixed/`, merged into `heldout_merged_<model>/`).

## 2. Corrected ladder (held-out, 3 models, 255 sub-steps, 0 LLM errors)

| model | base | S3 diag | S9 pos | S14 posloc |
|---|---|---|---|---|
| glm-flash | 37/85 | 44/85 | 44/85 | 42/85 |
| deepseek | 37/85 | 44/85 | 42/85 | 38/85 |
| Qwen | 39/85 | **51/85** | 50/85 | **53/85** |
| pooled | 113/255 (44.3%) | **139/255 (54.5%)** | 136/255 (53.3%) | 133/255 (52.2%) |
| conditional repair | 2/37 (5.4%) | 21/56 (37.5%) | 27/60 (45.0%) | 24/58 (41.4%) |

McNemar vs base: S3 p=0.0001, S9 p=0.0008, S14 p=0.0037; S3 vs S9 p=0.71.

## 3. Why S9's remaining 119 failures fail (`scripts/analyze_scicode_s9_failures.py`)

* **66 (55%) sit behind an already-broken prefix** - unreachable by a repair at that sub-step.
* 16 are exactly one hidden check short; 10 were handed evidence that reads as a match
  (`_mismatch` reports the *median* elementwise error, so one wrong element in a short tuple
  prints "relative error <1e-6" on a check that failed); 7 are stuck; 6 never ran.
* Hidden-test exceptions of the clean-prefix failures: 22 AssertionError, 6 SyntaxError, 5 others.
* glm-flash emits no usable function definition in 14-24% of first attempts
  (deepseek 1.2-2.4%, Qwen 0-1.2%) and still 7-9 of 85 sub-steps after 3 rounds; only 10 of 189
  such replies contain a recoverable definition, so parsing cannot fix it.

## 4. Two schemes built from that taxonomy - both nominally best, neither separable

| model | S3 | S9 | S15 `feedback_precise` | S16 `feedback_format` |
|---|---|---|---|---|
| glm-flash | 44/85 | 44/85 | 49/85 | **50/85 (58.8%)** |
| deepseek | 44/85 | 42/85 | **47/85 (55.3%)** | 41/85 |
| Qwen | **51/85** | 50/85 | 42/85 | 49/85 |
| pooled | 139/255 | 136/255 | 138/255 (54.1%) | **140/255 (54.9%)** |

McNemar: S15 vs S3 p=1.00, S15 vs S9 p=0.86, S16 vs S3 p=1.00, S16 vs S9 p=0.63. Every
feedback arm sits at 53-55% pooled; each arm's per-model spread is as large as the gaps
between arms. Neither is an improvement.

## 5. Why the search stalled, and the best configuration (Part VII)

* **The dominant failure cause is not the cause.** Of the 86 prefix-poisoned S9 failures (3
  models), only 16 (19%) are sub-steps that pass elsewhere with a clean prefix; 70 (81%) never
  pass in any model. They are the intrinsic hard core, so target-the-prefix schemes stay null.
* **Heterogeneous repair (S18 `feedback_cross`, new `--repair-model` knob)**: Qwen + glm-flash
  repair = 51/85 (60.0%), p=0.0018 vs base but p=1.00 vs same-model S3. Qwen + glm-flash +
  deepseek chain = 51/85. Best conditional repair rate measured (15/27 = 55.6%) but no gain in
  the total. The 58/85 oracle union is unreachable: the models' failures are correlated (27 of
  85 sub-steps fail for all three).
* **The noise floor decides everything** - repeated runs of the *same* arm on the same 85
  sub-steps:

  | arm | runs (steps passed / 85) | mean | sd |
  |---|---|---|---|
  | base | 39, 35, 36 | 36.7 (43.1%) | 2.1 |
  | **S9 `feedback_pos`** | **50, 48, 49** | **49.0 (57.6%)** | **1.0** |
  | S3 `feedback_diag` | 51, 43 | 47.0 (55.3%) | 5.7 |

  Within-arm spread reaches 8 sub-steps - larger than every scheme contrast in this survey.

## Best configuration on this dataset

**Qwen + `feedback_pos` (S9)**: **57.6% +- 1.2pp** (3 repeats) vs base **43.1% +- 2.4pp**
(+14.5pp; conditional repair 48.4% vs 10.3%). Best single runs: Qwen x `feedback_posloc`
53/85 (62.4%), Qwen x S18 cross 51/85 (60.0%), Qwen x S3 51/85 (60.0%).

## Recommendation

`feedback_diag` (S3) / `feedback_pos` (S9) remain the recommendation, now statistically tied at
the corrected level. The only definite gain this round is the harness fix.
