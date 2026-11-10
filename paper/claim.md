# Paper Claim (decision record, 2026-10-21; revised after the confirmatory test)

This note fixes what the paper claims, what it no longer claims, and how the
decision was made. It supersedes the earlier "average headroom gain" framing and
the intervening "failure-recovery" claim; git history keeps both. The committed
record is this note plus the headroom, replication and confirmatory pages.
Interpretation corrections dated 2026-11-10 retain the original result values.

## What the paper now claims

**No improvement from source-derived procedural experience has been confirmed.**
The published weak-level headroom gain did not replicate in a pre-registered
batch, and the failure-recovery pattern that replaced it did not survive a
pre-registered enriched-target test. On a target set selected because the
empty-bank host failed there, compact experience succeeded more often than the
baseline (16/21 versus 10/21 episodes) and had fewer index-paired breaks than
raw (3/10 versus 5/10), but the target-level test is not significant
(p = 0.125), one target reverses, and three compact episodes paired with baseline
successes failed with model errors. Raw also succeeded in most pairs with
baseline failures (8/11), so the earlier
compact-versus-raw safety gap did not reproduce.

Short form: *no confirmed gain; failure recovery remains descriptive; compact
used fewer online tokens than raw in the replication, with no confirmed safety
advantage.*

The supported cost statement is specific to the recorded replication:
on the same item, compact delivery uses fewer tokens than raw delivery (4.57M
versus 8.94M in the replication).

## Evidence

Success requires the native `done` signal and a final score of at least 100. A
baseline failure is a pair in which the baseline episode did not succeed; a
rescue pairs that failure with treatment success; a break pairs baseline success
with treatment failure. Episodes are independent runs aligned by target and
repeat index, without a shared realized trajectory or controlled provider
randomness. The counts are descriptive discordances under this pairing, not
causal outcomes for the same failing trajectory. Infrastructure errors are
excluded from pairs.

| Batch | Pairs | Baseline fails | Compact rescues | Compact breaks / successes | Raw rescues | Raw breaks / successes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 20261019 main (6 fixed) | 6 | 2 | 1 | 0 / 4 | — | — |
| 20261019 transfer (6 new) | 6 | 1 | 1 | 0 / 5 | 1 | 0 / 5 |
| 20261020 weak | 12 | 5 | 5 | 1 / 7 | 2 | 1 / 7 |
| 20261020 mid | 12 | 3 | 3 | 1 / 9 | 2 | 2 / 9 |
| 20261020 strong | 11 | 0 | 0 | 0 / 11 | 0 | 0 / 11 |
| 20261021 replication | 36 | 7 | 6 | 0 / 29 | 2 | 4 / 29 |
| **20261021 confirmatory** | **21** | **11** | **9** | **3 / 10** | **8** | **5 / 10** |

The first six rows are exploratory; the confirmatory row is the pre-registered
test. Pooled over the four headroom runs (71 valid pairs) compact rescues 14/15
and breaks 2/56, raw rescues 6/15 and breaks 7/56; that pooling is what
motivated the confirmatory test, and it is now reported as exploratory only.

The confirmatory batch (seven targets, three arms, three repeats, 63 episodes,
weak level) gives:

- episode success: baseline 10/21 (47.6%), raw 13/21 (61.9%), compact 16/21
  (76.2%);
- target-level compact − baseline: +21.19, 5 wins / 1 tie / 1 loss, six nonzero,
  exact p = 0.125; one target below baseline;
- compact − raw: +8.29, 5/0/2, p = 0.609; raw − baseline: +12.90, 5/0/2,
  p = 0.4375;
- rescue/break: compact 9/11 rescues, 3/10 breaks (all model errors); raw 8/11
  rescues, 5/10 breaks (all model errors).

## Why not the alternatives

- **Average gain over an empty bank.** The pre-registered weak replication gave
  +9.75, 3/9/0, p = 0.25. The baseline moved 15.7 points between two draws under
  the same model and temperature (72.58 to 88.31). Nine of twelve targets sat at
  the ceiling in all three repeats.
- **A confirmed failure-recovery mechanism.** The pre-registered enriched test
  failed its decision rule: p = 0.125, one negative target, three compact
  model-error breaks. The descriptive direction is consistent, but a mechanism
  claim is not supported.
- **"Compact delivery is safe."** The headroom runs had zero model-error
  breaks in 56 paired baseline successes; the confirmatory batch had three
  in 10. The first observation did not establish a general safety guarantee.
- **"Compact always beats raw."** In the 20261019 transfer batch raw and compact
  both succeeded 6/6 and compact used 38% more steps and 45% more tokens. In the
  confirmatory batch raw rescued 8/11 and compact 9/11 under index pairing;
  that difference does not establish a compact advantage.
- **Selection or retrieval as the lever.** Earlier AppWorld five-arm work
  confirmed delivery but found no extra benefit over a strong reminder or no
  memory; in ScienceWorld the reproducible contrast is presentation, not
  selection — and that contrast is a cost contrast.

## What would have confirmed the claim, and what happened

The confirmatory protocol fixed four conditions for `supported`: a positive
mean gain with p ≤ 0.05, no target below baseline, a compact rescue rate of at
least 0.75, and zero compact model-error breaks. The observed batch met the rescue
threshold (0.82) and failed the other three conditions (p = 0.125; genetics/455 below
baseline; three model-error breaks). The partially-supported band (p ≤ 0.10) was
also not reached. The result is `not_supported`.

## Risks and limits

- Seven nonzero differences all in one direction give a two-sided sign-flip
  floor of p = 0.016. The observed six nonzero differences, one negative,
  give p = 0.125; that value depends on their magnitudes, not just the count of
  negative targets. It is not a general seven-target limit. More targets can
  broaden coverage; more repeats can improve target-effect estimates and change
  their signs or magnitudes. Future power planning must consider both, without
  changing the current `not_supported` decision.
- The weak/mid/strong host levels change demonstrations and retained public
  observation history. They do not isolate model capability or headroom as a cause.
- Enrichment by baseline failure selects a non-random stratum; inference is
  conditional on that stratum.
- Baseline failures mix genuine task failure with host-budget exhaustion; the
  confirmatory batch had one baseline length stop and the sensitivity analysis
  drops its target (p = 0.1875).
- One model, one environment, one experience item per target. The transfer batch
  does not show the replication's compact-over-raw token advantage.
- The token comparison is measured online and does not price acquisition or
  maintenance of the experience item.
