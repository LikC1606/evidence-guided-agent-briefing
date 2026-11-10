# Failure-Recovery Confirmatory Result (2026-10-21)

Status: completed. **Decision: `not_supported`.** The pre-registered test of the
failure-recovery claim did not confirm it. This page is the committed result
record; the frozen design is in
[confirmatory-protocol.md](confirmatory-protocol.md), and the decision record is
[claim.md](claim.md). Raw episode data live in the external directories
`scienceworld-rescue-screening-20261021` and
`scienceworld-rescue-confirm-20261021` (the latter holds `summary.json`).

## What ran

The screen ran 12 unused ScienceWorld test variations, baseline only, three
weak-level repeats each, with the empty bank. Seven kept the pre-registered
failure criterion (baseline failed at least one of three): boil/23, angle/130,
angle/140, angle/152, genetics/400, genetics/440, genetics/455. Twelve of their
21 baseline cells failed (57%), against 19% in the replication, so the
enrichment worked.

The confirmatory batch then ran those seven targets in three arms (empty bank,
the same source item in raw form, the same item in compact form), three
independent repeats per cell: 63 episodes, weak level (receipts-only history, no
demonstration), same frozen host, bank, examples and limits as the replication.
This is a history/demonstration setting within one model, not an isolated
manipulation of model capability. Confirmation uses fresh episodes after screening.

## Integrity

63 of 63 episodes; zero infrastructure errors; one experiment hash
(`99153fa6…`) and one runner hash; every episode reports `deepseek-flash`;
the baseline selected no experience item in all 21 cells; raw and compact
selected the same item in all 21 pairs; no weak episode carried a
demonstration. Six episodes have one model call without a usage record (the
known proxy quirk); their scores are unaffected.

## Result

| Arm | Episode successes | Success rate | Mean best score | Median calls | Length stops |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline | 10 / 21 | 47.6% | 59.1 | 29 | 1 |
| raw | 13 / 21 | 61.9% | 72.0 | 54 | 0 |
| compact | 16 / 21 | 76.2% | 80.3 | 38 | 0 |

Target-level sums of the three best scores:

| Target | Baseline | Raw | Compact | Compact − baseline |
| --- | ---: | ---: | ---: | ---: |
| boil/23 | 37 | 280 | 100 | +63 |
| angle/130 | 245 | 120 | 300 | +55 |
| angle/140 | 60 | 210 | 300 | +240 |
| angle/152 | 300 | 210 | 300 | 0 |
| genetics/400 | 219 | 237 | 300 | +81 |
| genetics/440 | 156 | 226 | 236 | +80 |
| genetics/455 | 224 | 229 | 150 | −74 |

Primary (compact − baseline, target-level sign-flip): mean +21.19 per cell,
5 wins / 1 tie / 1 loss, six nonzero differences, exact two-sided p = 0.125,
one target below baseline. Sensitivity dropping the target with the baseline
length stop (boil/23): 4/1/1, five nonzero, p = 0.1875.

Secondary: compact − raw +8.29, 5/0/2, p = 0.609; raw − baseline +12.90,
5/0/2, p = 0.4375. Episode-level McNemar: baseline→compact 9 recoveries vs 3
losses (p = 0.146), baseline→raw 8 vs 5 (p = 0.581), raw→compact 5 vs 2
(p = 0.453). No arm difference is significant at 0.05 in this batch.

Rescue and break, read against fresh baseline cells matched by target and repeat
index. The paired episodes are independent runs, with no shared realized
trajectory or controlled provider randomness. These are descriptive discordant
outcomes; they do not establish that a particular failing trajectory was rescued:

| Arm | Rescues / baseline failures | Breaks / baseline successes | Model-error breaks |
| --- | ---: | ---: | ---: |
| raw | 8 / 11 (73%) | 5 / 10 (50%) | 5 |
| compact | 9 / 11 (82%) | 3 / 10 (30%) | 3 |

The three compact model-error breaks are genetics/440 repeat 2 (final best 36)
and genetics/455 repeats 0 and 1 (22 and 28). The five raw breaks are all
model errors too (best scores 10, 10, 10, 26, 29).

## Decision and interpretation

The protocol required p ≤ 0.05, no negative target, a rescue rate of at least
0.75, and zero compact model-error breaks. Compact meets the rescue threshold
(0.82) and has fewer breaks than raw, but p = 0.125, one target is negative, and
three compact episodes paired with baseline successes failed with model errors.
The decision is therefore `not_supported`; the partially-supported band
(p ≤ 0.10) is also not reached.

What this changes:

- The direction of the pooled exploratory signal survives: compact succeeds most
  often on the failure-enriched set and breaks less than raw.
- The strength of the earlier claim does not survive. The headroom runs had
  compact at 14/15 rescues and zero model-error breaks; the pre-registered batch
  gives 9/11 and three model-error breaks, and raw rescues 8/11 rather than the
  pooled 6/15. The compact-versus-raw safety gap is not robust at this scale.
- The paper can no longer claim a confirmed failure-recovery mechanism. It can
  report the descriptive direction, the failed confirmation, and the token
  advantage of compact over raw.

## Caveats

Seven nonzero target differences all in one direction give a two-sided sign-flip
floor of 2/2^7 = 0.016. The observed differences are
`[63, 55, 240, 0, 81, 80, -74]`, which yield p = 0.125. That value depends on
their magnitudes as well as their signs; a seven-target design does not generally
fail to reach significance after one reversal. Further repeats can improve target
estimates but do not expand task coverage. Future power planning must address
both target and repeat variation; it does not alter this negative confirmation.
The enriched stratum is not the target population: inference is conditional on
selection by the independent baseline screen. One model, one environment, one
source item per target.
