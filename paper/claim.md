# Paper Claim (decision record, 2026-10-21)

This note fixes what the paper claims, what it no longer claims, and what would
falsify it. It supersedes the "average headroom gain" framing used in the first
draft of [manuscript.md](manuscript.md). The evidence files below are external;
the committed record is this note plus the two headroom pages.

## The claim

**Source-derived procedural experience is a failure-recovery intervention, not a
uniform score booster.** Under the same model, tools and task, the compact
experience condition recovers most episodes in which the empty-bank host fails,
almost never turns a host success into a failure, and has no effect on targets
the host already solves. The recovery also depends on delivery: at the weak
level the same item in raw form recovers far fewer failures and breaks several
successes. Because the host's failure rate varies widely between draws, the
stable estimands are the rescue rate (success given baseline failure) and the
break rate (failure given baseline success), not an average score gain.

Short form for the abstract: *experience helps where the host fails; compact
delivery is what makes the help safe.*

## Evidence

Success requires the native `done` signal and a final score of at least 100. A
baseline failure is a pair in which the baseline episode did not succeed; a
rescue is a baseline failure that succeeds in the treatment arm; a break is a
baseline success that fails in the treatment arm. Infrastructure errors are
excluded from pairs. Pairs come from the same host and target file within a
batch.

| Batch | Pairs | Baseline fails | Compact rescues | Compact breaks / successes | Raw rescues | Raw breaks / successes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 20261019 main (6 fixed) | 6 | 2 | 1 | 0 / 4 | — | — |
| 20261019 transfer (6 new) | 6 | 1 | 1 | 0 / 5 | 1 | 0 / 5 |
| 20261020 weak | 12 | 5 | 5 | 1 / 7 | 2 | 1 / 7 |
| 20261020 mid | 12 | 3 | 3 | 1 / 9 | 2 | 2 / 9 |
| 20261020 strong | 11 | 0 | 0 | 0 / 11 | 0 | 0 / 11 |
| 20261021 replication | 36 | 7 | 6 | 0 / 29 | 2 | 4 / 29 |

Pooled over the four headroom runs (weak, mid, strong, replication; 71 valid
pairs, same host family):

| Arm | Rescues / baseline failures | Breaks / baseline successes |
| --- | ---: | ---: |
| compact (`egab`) | **14 / 15 (93%)** | **2 / 56 (3.6%)** |
| raw | 6 / 15 (40%) | 7 / 56 (12.5%) |

The two compact breaks are host-budget terminations, not model errors: one
per-request length stop (`h010`, weak) and one exhausted token allowance
(`h040`, mid). Raw's seven breaks comprise four model-error failures (scores 5,
34, 40, 50), one per-request stop, one token-allowance stop and one call-limit
stop. **No baseline success was lost to a model error under compact delivery.**

Length-stop sensitivity: excluding every pair in which either episode hit a
per-request length stop leaves 10 baseline failures and 55 baseline successes;
compact recovers 9 / 10 and breaks 1 / 55, raw recovers 3 / 10 and breaks 6 / 55.

The 20261019 batches are corroboration, not pool members: they use an earlier
host and target set. In the main batch compact recovered the one genuine failure
(grow-fruit, 27) and avoided a -100 termination; in the transfer batch both
experience formats recovered the single failing variation, and compact cost 45%
more tokens than raw there — the boundary case discussed below.

Descriptive exact binomial tests (post-hoc, selection-biased, for orientation
only): 14/15 rescues two-sided p ≈ 0.001; 9/10 ≈ 0.021. These are not
confirmatory.

## Why not the alternatives

- **Average gain over an empty bank.** The pre-registered weak replication gave
  +9.75, 3/9/0, p = 0.25. The baseline moved 15.7 points between two draws under
  the same model and temperature (72.58 to 88.31). The effect size and the
  measurement noise are the same order, and nine of twelve targets sat at the
  ceiling in all three repeats.
- **A weak/mid/strong headroom gradient.** Mid's apparent headroom is entirely
  length stops: after removing them mid has no baseline failures, and both arms'
  gains turn negative. Strong has no baseline failures. Weak and mid do not
  order by gain. The manipulation does not produce a gradient to explain.
- **"Compact always beats raw."** In the 20261019 transfer batch raw and compact
  both succeeded 6/6 and compact used 38% more steps and 45% more tokens. The
  format contrast is conditional on the host failing often enough for delivery
  to matter.
- **Selection or retrieval as the lever.** Earlier AppWorld five-arm work
  confirmed delivery but found no extra benefit over a strong reminder or no
  memory; in ScienceWorld the reproducible contrast is presentation, not
  selection.

## What would falsify the claim

1. A pre-committed target set enriched for baseline failure (say 10-12 targets,
   baseline fails at least once in three) on which compact's rescue rate is no
   higher than a re-drawn baseline's own success rate.
2. A run in which raw's rescue rate equals compact's on that set.
3. Compact producing more model-error breaks than raw on that set.
4. Rescue vanishing when host failure is not budget-related (that would reduce
   the claim to a budget artifact).

## Confirmatory design (next experiment)

- Select targets by a pre-registered rule measured before treatment: baseline
  fails at least one of three repeats (boil, angle and genetics are the
  productive families; nine other targets are at ceiling).
- Freeze the baseline failure set, then run compact and raw on the same
  (target, repeat) grid; 4-5 repeats; report rescue and break rates with exact
  binomial intervals.
- Primary: rescue rate of compact. Secondary: raw rescue rate; model-error break
  counts. Average score stays descriptive.
- Pre-state the threshold and the enrichment limitation: inference is
  conditional on the host-failure stratum, not on the target population.

## Risks

- Rescue/break is post-hoc and was not the pre-registered estimand. It rests on
  15 baseline failures in the headroom runs; the intervals are wide.
- Enrichment by baseline failure selects a non-random target stratum.
- Baseline failures mix genuine task failure with host-budget exhaustion; the
  claim must keep distinguishing them (compact's breaks were all budget).
- One model, one environment, one experience item per target; the transfer batch
  shows the format conclusion does not extend to a host that rarely fails.
