# Pilot protocol: verified delivery (v3 mechanism check)

Status: **mechanism pilot, not confirmatory.** Decided before the run (2026-10-21).

## Purpose

Check that the new `verified` arm works as intended before spending a full batch:
the judge fires once, the trigger rate is plausible, a revoked episode really
stops seeing the advice, and no infrastructure failure is introduced.

## Setup

- Experiment dir: `scienceworld-feedback-verified-20261021` (copy of the repl
  batch with one added arm; pins recomputed for the new dir).
- Targets: s003, s004, s008, s009 (confirm-batch targets with mixed baseline
  outcomes: failure rates 1/3, 3/3, 2/3, 1/3).
- Arms: `egab` (always-on compact, control) and `verified` (compact + judge at
  step 2, revoke on mismatch).
- Repeat: r0 only (8 episodes).
- Level: weak. Baseline reference: the confirm batch's baseline cells for these
  targets (cross-experiment note: same level/bank content, different pins).

## Mechanism checks (go/no-go)

1. Every verified episode has exactly one `experience_verified` event (at step 2)
   and `verification.mismatch` in {true, false} (not null / judge_error).
2. Judge adds exactly one model call per verified episode (`calls` = steps + 1).
3. At least one of the four verified episodes revokes (`revoked = true`); if
   zero, the check is too lax and the arm is not informative → revise the judge
   prompt before any batch.
4. Revoked episodes show the advice absent from later prompts: compare the
   delivered `advisory_sha256` in memory-events (delivered events) with the
   prompt after revocation, or simply confirm no `delivered` event after the
   revocation step.
5. No `infrastructure_error`, no `agent_invalid_output` above the control arm's.

## What this pilot cannot decide

- It cannot test the break/rescue hypothesis (4 targets, one repeat, 8 episodes).
  If the mechanism checks pass, the next step is a pre-registered batch:
  7 confirm targets × arms {baseline, egab, verified} × 3 repeats = 63 episodes,
  primary endpoint = break rate on baseline-solvable cells, with rescue
  retention and δ=10% as in the IDEA_REPORT.

## Pre-committed analysis

- Report trigger counts (revoked/verified), judge reasons, and per-episode
  status/score for both arms.
- If check 3 fails (0 revocations), do not run the batch; revise the judge
  (e.g., ask specifically whether a *named object* from the experience is
  absent) and re-run this pilot.
