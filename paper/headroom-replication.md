# Weak-Headroom Replication (2026-10-21)

Frozen protocol: [headroom-replication-protocol.md](headroom-replication-protocol.md).
Experiment sha256 `6c7525ee6984cfea7e64bb76f99f94a690a0691740bb2595da0ddcacd0a8673b`.
External run directory: `scienceworld-headroom-repl-20261020/` under the research
root; this page and the protocol are the committed record.

## Question

Does the weak-level gain of the compact experience presentation over an empty
bank reproduce across independent episodes? Three repeats per (target, arm) cell,
same 12 targets and byte-identical inputs as the [headroom study](headroom-result.md).

## Design

- 12 targets x 3 arms x 3 repeats = 108 episodes; `weak` only (receipts-only
  history, no demonstration); 250 calls / 2M tokens / 5400 s per episode.
- `deepseek-flash`, thinking enabled, reasoning effort low, temperature 0,
  32768 output tokens; order shuffled with seed `20261021`, eight processes.
- Repeats are independent episodes (fresh JVM). They estimate provider
  nondeterminism; they do not add targets.
- The host is the original runner plus a `--repeat` argument; the repository is
  pinned at `d034c1a`, whose runtime scripts are identical to the original pin
  `f41835d` (`paper/`, `tests/`, `pyproject.toml` differ only).

## Integrity

All 108 episodes completed, 5,031 model calls, 20.20M tokens, zero infrastructure
errors and no reruns. Every response reports `deepseek-flash`; code and input
pins match; all episodes carry the same experiment and runner sha256; baseline
selects no item and raw/egab select the same item in all 36 pairs; no `weak`
episode carries a demonstration. One episode ended on a per-request length stop
(`h000/baseline/r0`, reasoning exhaustion: 32,768 reasoning tokens, no visible
content); two episodes have one call without usage and their token counts are
lower bounds. A first launch was aborted after 11 episodes when a key-type bug
appeared in the analysis script; that data was discarded and the experiment
re-frozen with only the reporting fix (see the run directory's `RUN-NOTES.md`).

## Primary outcome (pre-registered)

Target statistic: sum of the three repeats' best scores. Paired egab-minus-baseline
differences, exact two-sided sign-flip test.

| Quantity | Value |
| --- | ---: |
| Pairs | 12 |
| Mean gain (points per episode) | **+9.75** |
| Wins / ties / losses | 3 / 9 / 0 |
| Nonzero differences k | 3 (h000 +98, h030 +240, h050 +13) |
| Exact p | **0.25** (the floor at k = 3) |
| Targets with majority success rescued / broken | 2 / 0 |

**Pre-registered decision: not replicated** (the rule requires p <= 0.05).

Episode level, descriptive: 7 wins / 29 ties / 0 losses; success 29/36 (80.6%)
baseline versus 35/36 (97.2%) egab.

## Secondary and descriptive contrasts

| Comparison | Mean gain | W/T/L | k | Exact p |
| --- | ---: | --- | ---: | ---: |
| egab - raw (secondary) | **+15.06** | 6/6/0 | 6 | **0.031** |
| raw - baseline (exploratory) | -5.31 | 2/6/4 | 6 | 0.219 |

Sensitivity, dropping the target with a length stop (`h000`): egab - baseline
+7.67 (2/9/0, p = 0.5); egab - raw unchanged.

## Per-target best scores

Cells are the three repeats' best native score, 0-100.

| Target | Task | baseline | raw | egab |
| --- | --- | --- | --- | --- |
| h000 | boil | 37, 82, 83 | 100, 100, 38 | 100, 100, 100 |
| h001 | boil | 100, 100, 100 | 100, 5, 100 | 100, 100, 100 |
| h010 | melting | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |
| h011 | melting | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |
| h020 | grow-fruit | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |
| h021 | grow-fruit | 100, 100, 100 | 100, 36, 100 | 100, 100, 100 |
| h030 | angle | 40, 10, 10 | 40, 30, 30 | 100, 100, 100 |
| h031 | angle | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |
| h040 | friction | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |
| h041 | friction | 100, 100, 100 | 100, 100, 50 | 100, 100, 100 |
| h050 | genetics | 100, 100, 17 | 100, 34, 25 | 100, 100, 30 |
| h051 | genetics | 100, 100, 100 | 100, 100, 100 | 100, 100, 100 |

Nine targets are at the ceiling for the baseline in all three repeats. The
replication separates only boil `h000` and angle `h030`; genetics `h050` moves by
13 points.

## Anytime and cost

| Arm | 20 calls | 40 | 80 | 150 | 250 | Total tokens | Median tokens/episode |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 48.25 | 65.03 | 79.50 | 88.08 | 88.31 | 6.69M | 68.4k |
| raw | 45.78 | 60.28 | 75.19 | 82.94 | 83.00 | 8.94M | 110.8k |
| egab | 42.81 | 70.44 | 94.25 | 98.06 | 98.06 | 4.57M | 94.3k |

`egab` starts slower (it reads the brief), overtakes by 40 calls and leads by
14.75 points at 80. It is cheaper than `raw` on both totals and medians, but not
cheaper than a baseline that often solves the task without reading anything: the
mean gap is driven by long baseline/raw tails.

## Comparison with the single-episode study

| Quantity | 20261020 (1 episode/cell) | Replication (3 repeats) |
| --- | ---: | ---: |
| baseline mean / success | 72.58 / 58.3% | 88.31 / 80.6% |
| raw mean / success | 75.83 / 66.7% | 83.00 / 75.0% |
| egab mean / success | 91.67 / 91.7% | 98.06 / 97.2% |
| baseline headroom | 27.42 | 11.69 |
| egab - baseline | +19.08 | +9.75 |
| egab - raw | +15.83 | +15.06 |

The compact-versus-raw presentation gap is the stable quantity (~15 points in
both studies). The experience-versus-empty-bank gain is not: the original weak
estimate was inflated by a baseline draw that scored 15.7 points lower than the
replication's baseline, under the same model and temperature.

## Reading

- Replicated: the compact presentation beats the same item in raw form
  (+15.06, 6/6/0, p = 0.031) and never degrades an episode relative to the empty
  bank.
- Not replicated: a statistically established gain of experience over no
  experience at the weak level. The direction is positive (+9.75) and no episode
  is worse, but only three targets separate, and the exact test cannot reach
  significance with k = 3.
- The "weak host has large headroom" premise did not reproduce: the replicated
  baseline headroom is 11.7, less than half the original 27.4.
- Additional test: the raw arm is below the empty bank in both studies, so the
  presentation contrast is not merely "more text".

## Limitations

Twelve targets, three repeats, one model, one environment. Ten targets are
baseline-ceiling, so the effective number of separating targets is small by
construction. Provider nondeterminism is not controlled. Length stops are
counted as failures, and their two forms are classified after the run. The
targets are reused from the replicated study, so this is a replication rather
than a new confirmation set.

## Next step

Power has to come from new targets, not more repeats: new variations in boil,
angle and genetics where the baseline actually fails, enough to reach k >= 6
(see the protocol's pre-stated power floor). Alternatively, the paper's claim
shifts to the presentation contrast, which replicated in both studies.

## Artifacts

External run directory (not committed): the 108 episode records, `summary.json`
(pre-registered analysis), `posthoc.json` (exploratory), `result.zh.md`
(Chinese report), `RUN-NOTES.md`, `batch.log`. The committed protocol copy is
byte-identical to the run directory's protocol apart from its header note.
