# Pilot result: verified arm (v3 mechanism check)

Date: 2026-10-21. Protocol: `PILOT-PROTOCOL.md`. Eight episodes
(4 confirm targets × {egab, verified} × r0), all status 0.

## Outcomes (baseline reference: confirm batch, same bank bytes)

| target | baseline r0 | egab | verified | verified verdict |
| --- | --- | --- | --- | --- |
| s003 | success | success 100 (27 steps) | success 100 (26 steps, 27 calls) | mismatch=false |
| s004 | fail | success 100 (20) | success 100 (20, 21 calls) | mismatch=false |
| s008 | fail | success 100 (54) | success 100 (86, 87 calls) | mismatch=false |
| s009 | success | **fail −100** (63) | **fail −100** (60, 61 calls) | mismatch=false |

## Mechanism checks (pre-registered)

| check | result |
| --- | --- |
| one `experience_verified` per verified episode | 4/4 |
| usable verdict (not null / judge_error) | 4/4 |
| judge call accounted (`calls = steps + 1`) | 4/4 |
| at least one revocation | **0/4 — FAIL** |
| no infrastructure error | pass |
| advice absent after revocation | not applicable (nothing revoked) |

## What the failure means

The judge was asked whether the environment *contradicts* the experience
(missing object, rejected action, different state). It never said yes, because
in these episodes nothing contradicts: the s009 break is a **silent wrong final
answer** — the agent follows a plausible workflow, collects score 31, then
chooses the wrong plant and the environment returns −100 with no parser
feedback at any earlier step. A step-2 contradiction check cannot see that; the
information only exists at the answer commit point.

Two secondary observations:

- `verified` did not change outcomes relative to `egab` on this sample
  (3 rescues kept, 1 break kept) and cost one extra call per episode.
- On s008 the verified episode needed 86 steps vs 54 for egab at the same
  success, so the judge/revocation path is not free even when inert.

## Decision (pre-committed)

Check 3 failed → **do not run the 63-episode batch**. Revise the mechanism or
close the line. Given the break analysis above, revising the step-2 judge
prompt would not help: there is no contradiction to detect. The failure is
semantic (wrong evidence tracking at commitment), not procedural.

## Options after this pilot

- **A. Commit-time evidence check**: intercept the answer-like action and
  verify it against the episode's observed facts. Needs a generic detector for
  "this action commits the answer" (hard in ScienceWorld: the −100 arrives
  after execution, not before).
- **B. Structured evidence table**: inject/refresh a compact object→property
  table every k steps, so the agent's final choice is checked against a table
  instead of free-text history. Targets the silent-tracking failure directly;
  it is a representation intervention, not arbitration.
- **C. Consolidate the negative result**: three falsifications (always-on
  delivery, t=0 admission, contradiction-based revocation) with mechanism data;
  write "feedback arbitration is the wrong lever; the break is silent".
