# EGAB V14 Route Decision

Date: 2026-07-25

## Verdict

Action: **continue experiments**.

Freeze the existing V14 outcomes as development-conditioned mechanism
evidence. Do not modify or rerun those public blocks, and do not present them
as a complete paper efficacy result. Complete the endpoint audit and a new
prospectively frozen benchmark pool before writing the results narrative.

## Decisive Evidence

- Hill-Valley Literature minus Uniform candidate delta: `+0.130063` in
  AutoResearch and `+0.087293` in DeepScientist.
- DREAM4 Literature minus Uniform candidate delta: `+0.084271` in AutoResearch
  and `+0.068269` in DeepScientist.
- The four core blocks contain `96` cells, use frozen common random numbers,
  have zero invalid candidates, and show gains concentrated in discordant
  rather than hash-identical same-state strata.
- The supplementary Native comparisons are positive on all four task variants
  in both frameworks, but were frozen after the core outcomes and must not be
  presented as confirmatory evidence.
- UCI HAR failed its predeclared pilot gate. Its one valid Acc pair favored
  Uniform by `0.007138`; the Gyro pair was not estimable because both candidates
  were invalid for different implementation/runtime reasons.
- The robustness audit shows that every weighted estimate remains positive
  after zeroing the largest positive pair contribution, but each block has only
  four discordant pairs. Four wins imply a minimum one-sided sign-test value of
  `0.0625`.
- Hill-Valley has a genuine owner-only test split. The V14 DREAM4 task builders
  created an empty `owner_eval/hidden` directory, so DREAM4 currently has no
  same-task hidden endpoint.
- The one-time Hill-Valley hidden audit evaluated all `96` sealed candidate and
  final artifacts with zero model calls or hidden feedback. Candidate effects
  remained positive in AutoResearch (`+0.075566`) and DeepScientist
  (`+0.047398`), retaining `58.1%` and `54.3%` of the public effect.
- Public-selected final hidden effects also remained positive: `+0.075199` in
  AutoResearch and `+0.013847` in DeepScientist. The no-joint-reversal gate
  therefore passes, although one task-level candidate effect and one task-level
  final effect are negative.

## Rejected Routes

- **Rerun UCI as efficacy evidence:** rejected because the V2 contract froze no
  automatic retry and the valid Acc pair already failed the two-task gate.
- **Modify and rerun the old treatment:** rejected because it would create a
  post-outcome treatment and break comparability with the frozen V14 blocks.
- **Continue opportunistic benchmark search:** rejected for the current
  campaign because UCI was preregistered as the final fast screen; continuing
  until a positive task appears would increase task-selection bias.

## Evidence Paths

- `docs/egab-v14-robustness-audit.md`
- `docs/egab-system-audit-and-complete-experiment-plan-20260725.md`
- `docs/egab-v14-cross-domain-results-20260725.md`
- `docs/EGAB_ALL_EXPERIMENTS_SUMMARY_20260724.md`
- `docs/egab-v14-uci-har-independent-domain-preregistration-20260725.md`
- `egab_runs/uci_har_independent_block_v1_20260725/har_v14_discordant_pilot_v2/PILOT_V2_STOP_DECISION.md`
- `egab_runs/egab_v14_hill_hidden_external_validation_20260725/HIDDEN_EXTERNAL_VALIDATION.json`

## Next Direction

Follow `docs/egab-system-audit-and-complete-experiment-plan-20260725.md`:

1. Treat the completed Hill-Valley audit only as post-public external
   validation; label any DREAM4 cross-network result as transfer evidence.
2. Add one symmetric metric-blind implementation repair and require real
   owner-only endpoints for new tasks.
3. Freeze and run the six-task prospective PriorBench pool with all four arms
   and both research-agent frameworks.
4. Move to writing only after the preregistered endpoint and mechanism gates.
