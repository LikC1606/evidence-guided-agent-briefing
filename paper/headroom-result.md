# Headroom Study Result

> Replication note (2026-10-21): a three-repeat weak-level
> [replication](headroom-replication.md) did not confirm the weak-level gain
> (+9.75, 3/9/0, exact p = 0.25, the floor at k = 3); the compact-versus-raw
> contrast did replicate (+15.06, 6/6/0, p = 0.031). The replication's baseline
> headroom was 11.7 rather than 27.4.

Collected 2026-10-20 under the frozen [headroom protocol](headroom-protocol.md):
108 of 108 planned episodes (12 ScienceWorld targets, three headroom levels,
three arms, one episode per cell, `deepseek-flash`). Episodes, summaries and the
exploratory analysis script stay in the external research directory
`scienceworld-headroom-20261020/`; this page is not a self-contained
replication package.

## Integrity

- Every episode started under the pinned code, inputs, experiment file and
  repository commit, and every response reports the pinned model.
- `weak` prompts contain no demonstration; `mid` and `strong` use one
  demonstration per task type.
- `baseline` selected no experience. `raw` and `egab` selected the same item for
  each target and differ only in presentation; that text was in every one of
  their model requests.
- One infrastructure error (provider failure at call 18 of
  `h050-strong-baseline`) is excluded and was not rerun, so `strong` has 11
  baseline pairs. One call of `h021-weak-baseline` reported no usage; its token
  counts are lower bounds.

## Primary Outcome

Paired gain over `baseline` in best native score (0-100) and success rate.
Headroom is 100 minus the mean baseline best score.

| Level | Headroom | raw best | raw success | raw W/T/L | egab best | egab success | egab W/T/L |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- |
| weak | 27.42 | +3.25 | +0.083 | 2/6/4 | +19.08 | +0.333 | 5/6/1 |
| mid | 22.08 | +8.25 | 0 | 2/7/3 | +17.08 | +0.167 | 3/8/1 |
| strong | 0 | 0 | 0 | 0/11/0 | 0 | 0 | 0/11/0 |

Successes (baseline / raw / egab): weak 7 / 8 / 11 of 12; mid 9 / 9 / 11 of 12;
strong 11 of 11 / 11 of 12 / 12 of 12.

Per-target best score as baseline / raw / egab; `*` success, `L` length stop,
`I` infrastructure error.

| Target | Task | weak | mid | strong |
| --- | --- | --- | --- | --- |
| h000 | boil | 37L / 100* / 100* | all 100* | all 100* |
| h001 | boil | all 100* | 100* / 75L / 100* | all 100* |
| h010 | melting | 100* / 100* / 0L | all 100* | all 100* |
| h011 | melting | all 100* | all 100* | all 100* |
| h020 | grow-fruit | all 100* | all 100* | all 100* |
| h021 | grow-fruit | 45 / 100* / 100* | all 100* | all 100* |
| h030 | angle | 30 / 20 / 100* | 0L / 100* / 100* | all 100* |
| h031 | angle | all 100* | all 100* | all 100* |
| h040 | friction | all 100* | 100* / 100* / 40 | all 100* |
| h041 | friction | 100* / 40 / 100* | 100* / 40 / 100* | all 100* |
| h050 | genetics | 22 / 19 / 100* | 21L / 19L / 100* | 18I / 23L / 100* |
| h051 | genetics | 37 / 31 / 100* | 14L / 100* / 100* | all 100* |

## Length Stops

Eight episodes ended because one response hit the 32,768-token output limit:

- Reasoning exhaustion, where the last call has 32,768 reasoning tokens and empty
  content (6): `h000-weak-baseline`, `h001-mid-raw`, `h050-mid-baseline`,
  `h050-mid-raw`, `h050-strong-raw`, `h051-mid-baseline`.
- Visible JSON repetition in the first call, 128k-144k characters (2):
  `h010-weak-egab`, `h030-mid-baseline`.

By arm: baseline 4, raw 3, egab 1 (egab has no reasoning exhaustion). By level:
weak 2, mid 5, strong 1. Three baseline length stops (`h030`, `h050`, `h051`)
account for all of the `mid` headroom. The protocol counts length stops as
ordinary failures; the split into two forms was made after seeing the results.

## Sensitivity: Without Length Stops

Pairs in which either episode has a length stop are dropped. Headroom here is
computed over the baseline episodes that have no length stop.

| Level | Headroom | raw pairs | raw best | raw success | raw W/T/L | egab pairs | egab best | egab success | egab W/T/L |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| weak | 24.18 | 11 | -2.18 | 0 | 1/6/4 | 10 | +26.60 | +0.400 | 4/6/0 |
| mid | 0 | 8 | -7.50 | -0.125 | 0/7/1 | 9 | -6.67 | -0.111 | 0/8/1 |
| strong | 0 | 11 | 0 | 0 | 0/11/0 | 11 | 0 | 0 | 0/11/0 |

## Anytime

Gain over `baseline` in the best score reached within each call budget.

| Level / arm | 20 | 40 | 80 | 150 | 250 |
| --- | ---: | ---: | ---: | ---: | ---: |
| weak / raw | -3.00 | -2.08 | -3.67 | +4.50 | +3.25 |
| weak / egab | -14.83 | +8.25 | +20.58 | +20.33 | +19.08 |
| mid / raw | +2.08 | +1.75 | -4.00 | +8.25 | +8.25 |
| mid / egab | +5.17 | +10.50 | +8.92 | +17.08 | +17.08 |
| strong / raw | +2.82 | +0.45 | +5.45 | 0 | 0 |
| strong / egab | +0.27 | +0.27 | -5.91 | 0 | 0 |

The weak `egab` deficit at 20 calls comes from `h010` (-100, its length stop)
and `h031` (-90, which baseline finished earlier); without these two targets it
is +1.2.

## Tokens

Per episode, mean / median.

| Level / arm | n | Median calls | Input | Reasoning | Visible output |
| --- | ---: | ---: | --- | --- | --- |
| weak / baseline | 12 | 37.5 | 244.1k / 71.3k | 19.5k / 8.7k | 2,014 / 1,298 |
| weak / raw | 12 | 44 | 159.7k / 128.8k | 12.5k / 8.1k | 1,715 / 1,765 |
| weak / egab | 12 | 35 | 90.2k / 76.2k | 4.1k / 2.9k | 3,997 / 1,374 |
| mid / baseline | 12 | 52.5 | 363.3k / 286.9k | 16.8k / 9.9k | 4,556 / 2,182 |
| mid / raw | 12 | 77.5 | 626.0k / 395.0k | 31.4k / 12.0k | 2,645 / 2,610 |
| mid / egab | 12 | 67.5 | 579.8k / 474.5k | 12.1k / 8.7k | 2,480 / 2,398 |
| strong / baseline | 11 | 55 | 573.6k / 470.5k | 10.9k / 5.3k | 1,934 / 1,840 |
| strong / raw | 12 | 52 | 526.6k / 455.8k | 13.8k / 5.2k | 1,787 / 1,949 |
| strong / egab | 12 | 61.5 | 693.7k / 539.3k | 6.9k / 4.8k | 2,114 / 2,169 |

- Input is 96.2% of all tokens (45.88M input, 1.55M reasoning, 0.28M visible).
- Mean `egab` reasoning is 79% / 28% / 37% below baseline at weak / mid /
  strong.
- `egab` uses less input than baseline only at `weak`; at `mid` and `strong` it
  uses more. Input follows call count and prompt length (a `strong` first prompt
  carries public history and is about seven times a `weak` one), so no general
  input saving is claimed.
- The weak `egab` mean visible output is inflated by the 128k-character first
  call of `h010`.

## Exploratory Tests

Not pre-registered. Exact two-sided sign-flip tests on paired best-score
differences and exact McNemar tests on success, one episode per cell, with no
multiplicity correction.

| Comparison | Scope | Pairs | Best gain | W/T/L | Sign-flip p | Rescued / broken | McNemar p |
| --- | --- | ---: | ---: | --- | ---: | --- | ---: |
| egab - baseline | weak | 12 | +19.08 | 5/6/1 | 0.219 | 5 / 1 | 0.219 |
| egab - baseline | weak, no length stops | 10 | +26.60 | 4/6/0 | 0.125 | 4 / 0 | 0.125 |
| egab - baseline | mid | 12 | +17.08 | 3/8/1 | 0.250 | 3 / 1 | 0.625 |
| egab - baseline | weak + mid | 24 | +18.08 | 8/14/2 | 0.080 | 8 / 2 | 0.109 |
| egab - baseline | weak + mid, no length stops | 19 | +10.84 | 4/14/1 | 0.188 | 4 / 1 | 0.375 |
| raw - baseline | weak | 12 | +3.25 | 2/6/4 | 0.969 | 2 / 1 | 1.000 |
| raw - baseline | weak + mid | 24 | +5.75 | 4/13/7 | 0.482 | 4 / 3 | 1.000 |
| egab - raw | weak | 12 | +15.83 | 4/7/1 | 0.375 | 4 / 1 | 0.375 |
| egab - raw | weak, no length stops | 11 | +26.36 | 4/7/0 | 0.125 | 4 / 0 | 0.125 |
| egab - raw | weak + mid | 24 | +12.33 | 7/15/2 | 0.176 | 7 / 2 | 0.180 |

## Interpretation

1. The protocol's gradient question is not answered: `weak` (27.4) and `mid`
   (22.1) have similar headroom. Only "headroom versus none" can be read, and
   at `strong` (no headroom) neither arm changed any outcome.
2. The `mid` gain is a length-stop artifact. Without length stops `mid` has no
   baseline headroom, and each arm loses one target.
3. The `weak` `egab` gain survives removing length stops (+26.6, 4/6/0) and
   depends on presentation: `raw` delivered the same item and did not gain
   (-2.18, 1/6/4).
4. Gains concentrate in genetics, angle and grow-fruit. On genetics at weak and
   mid, `egab` succeeds 4 of 4 and baseline 0 of 4.
5. `egab` had no reasoning-exhaustion stop; baseline and `raw` had three each.

## Limitations

Twelve targets with one episode per cell; no exploratory p-value is below 0.08.
Provider nondeterminism is not controlled. Headroom comes from weakening the
host, not from a weaker model. The length-stop forms were classified after the
results were seen. The `mid` level did not produce a distinct headroom level.

## Not Done

A `weak`-only replication with more episodes per cell, under a separate frozen
protocol, was planned but not started. A redesigned `mid` level and the
second-model follow-up are deferred until the `weak` effect is replicated.
