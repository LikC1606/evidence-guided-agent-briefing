# Confirmatory Protocol: Failure Recovery on an Enriched Target Set

Written 2026-10-21, before the confirmatory batch. Only two fields are filled
after the screen and both before the first treatment episode: the screening
table and the frozen target list. Nothing else changes after the screen.

Harness and pins: the host, transport, bank, examples and response checks are
copied byte-for-byte from the replication directory, which runs the
`egab-headroom-repl-20261020` worktree at `d034c1a`. This experiment changes the
target set and the analysis, not the host.

## Claim under test

From [claim.md](claim.md): on episodes where the empty-bank host fails, compact
experience recovers the episode while raw delivery does not; compact does not
turn host successes into failures through model errors.

## Stage A: screening (baseline only)

Twelve unused ScienceWorld test variations, chosen by family before the run:
boil 23/24/25, angle 130/140/152, genetics 386/400/440/455, grow-fruit 95/100.
Weak level (receipts-only history, no demonstration), empty bank, three repeats.

Selection rule, applied mechanically: a candidate enters the confirmatory set if
the baseline fails at least one of its three valid repeats. Infrastructure errors
are excluded and do not count as failures; a candidate without three valid
repeats is dropped. No experience arm ran before this rule was applied.

Screening result (filled from `screening.json`; three cells were killed by a
session outage, their partial folders were discarded and those three baseline
cells were rerun before the screen closed, with no treatment episode yet run):

| Target | Task | Variation | Baseline successes | Best scores | Kept |
| --- | --- | ---: | ---: | --- | --- |
| s000 | boil | 23 | 1/3 | 0, 0, 100 | kept |
| s001 | boil | 24 | 3/3 | 100, 100, 100 | dropped (ceiling) |
| s002 | boil | 25 | 3/3 | 100, 100, 100 | dropped (ceiling) |
| s003 | angle | 130 | 2/3 | 100, 40, 100 | kept |
| s004 | angle | 140 | 1/3 | 100, 40, 10 | kept |
| s005 | angle | 152 | 2/3 | 100, 40, 100 | kept |
| s006 | genetics | 386 | 3/3 | 100, 100, 100 | dropped (ceiling) |
| s007 | genetics | 400 | 2/3 | 100, 23, 100 | kept |
| s008 | genetics | 440 | 0/3 | 16, 20, 23 | kept |
| s009 | genetics | 455 | 1/3 | 16, 16, 100 | kept |
| s010 | grow-fruit | 95 | 3/3 | 100, 100, 100 | dropped (ceiling) |
| s011 | grow-fruit | 100 | 3/3 | 100, 100, 100 | dropped (ceiling) |

Kept set (frozen, seven targets; 12 of their 21 baseline cells failed):

- s000 boil/23
- s003 angle/130
- s004 angle/140
- s005 angle/152
- s007 genetics/400
- s008 genetics/440
- s009 genetics/455

## Stage B: confirmatory batch

- Targets: the kept set above, frozen.
- Arms: `baseline` (empty bank), `raw` (same source item, raw format), `egab`
  (same source item, compact format); three independent repeats each.
- Level: weak only. If fewer than six targets survive the screen, the exact test
  cannot cross 0.05 under full separation, so the run is reported as
  inconclusive and the screen is extended with new variations instead of
  relaxing the rule.
- Order: shuffled with seed `20261023`; eight episode processes in parallel;
  everything else follows the replication's frozen host and limits (250 calls,
  2M tokens, 5400 s per episode, temperature 0, thinking on, effort low).

## Outcomes

- **Primary**: target-level statistic, the sum of the three repeats' best native
  scores; paired `egab` minus `baseline`; exact two-sided sign-flip test with
  zeros contributing no sign.
- **Secondary**: `egab` minus `raw`, same test; episode-level success counts;
  rescue and break counts.
  - Rescue: a cell (target, repeat) where the baseline failed and the arm
    succeeded. Break: baseline succeeded and the arm failed.
  - Model-error break: a break whose terminal status is `native_failure` (not a
    length stop, token or call budget exhaustion).
- **Sensitivity**: drop every target containing a per-request length stop in
  either arm; rerun the primary. Report the drop as descriptive.

## Decision

- **supported**: primary p <= 0.05, mean gain > 0, no target whose three-repeat
  sum is below the baseline's, rescue rate >= 0.75, and zero model-error breaks.
- **partially_supported**: 0.05 < p <= 0.10 with the same direction and the same
  rescue/break constraints.
- **not_supported**: anything else.
- No analysis outside this list changes the verdict; anything else is labelled
  exploratory.

## Exclusions and counting

Only infrastructure errors are excluded, and each target needs three complete
repeats in both arms to enter the paired tests; nothing is rerun. Per-request
length stops count as ordinary failures, as in the replicated protocol, and are
reported separately by form.

## Integrity checks

All episodes must report `deepseek-flash`; code and input pins must match; the
baseline must select no experience item; raw and `egab` must select the same
item for every target; no weak episode may carry a demonstration. The screen's
episodes and the confirmatory episodes must record the same experiment hash as
their own experiment directory.

## Analysis code and artifacts

`summarize_confirm.py` reads the episode records and writes `summary.json`
(primary, secondary, sensitivity, rescue/break, decision) plus `summary.log`.
The screen's `screening.json`, `kept_targets.json` and the confirmatory
`summary.json` stay in the external run directory; the committed record is this
protocol, the result page, and the paper's claim update.
