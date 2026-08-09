# Hardened Yelp Autoresearch Pilot v3

## Status And Claim Boundary

This no-human-review CPU study is a pre-registered follow-up on one hardened
Yelp Review Full derivative. It tests structured prior cards against
evidence-equivalent prose and a native no-prior arm. It is not an official Yelp
score, a multi-task confirmatory result, or evidence of broad generalization.
The proposal-model interface did not expose an auditable sampling seed, so the
six repeats are chronological matched prompt blocks, not deterministic or
independent random seeds.

The unchanged v1 prior remained `proxy_reviewed`. The v3 data used disjoint rank
windows (`train/calibration=35000:52500`, `evaluation/reserve=20000:30000`)
selected without text, labels, or v2 outcomes. The frozen search hash was
`sha256:4eafa987ae356ec00878bc4e830f355d23eb0cdd382d65706b795535bc68d33e`.

## Execution And Integrity

The runner staged all three arms before search, used every arm-order
permutation once, and executed round-major. All 18 arms and 54 proposal slots
completed. The process gate validated 18 workspace audits, 18 AST traces, 18
belief ledgers, matched run identities, and finalization. The endpoint stayed
sealed until `search_complete.json` existed.

Post-endpoint verification recomputed all paired and secondary comparisons and
validated all 18 endpoint reports with zero excluded runs. Key hashes are:

- endpoint result: `sha256:a012cd5dea6d8b0e7670b624d2d79170505afebced90b105eb8eb9aaa33f25fa`;
- endpoint summary file: `sha256:d8ac42a01c48b873ed1daefe952ff0a25755e8569cf4eccbd075eafd914df9ae`;
- endpoint scorer at scoring: `sha256:7f53dd186684cf9a0d6fed64afb0b77be1011d307283834bbc215d34d8cab11e`;
- post-endpoint audit file: `sha256:53a460f7bf35838db501ff2f424d192097ea9e74d2152ecfa2f84a3835752d0d`.

## Endpoint Results

| Repeat | NATIVE | FREE_TEXT | STRUCTURED_PRIOR | Structured - prose |
|---:|---:|---:|---:|---:|
| 1 | 0.5640 | 0.5562 | 0.5644 | +0.0082 |
| 2 | 0.5516 | 0.5516 | 0.5544 | +0.0028 |
| 3 | 0.5626 | 0.5516 | 0.5516 | 0.0000 |
| 4 | 0.5742 | 0.5516 | 0.5612 | +0.0096 |
| 5 | 0.5732 | 0.5516 | 0.5646 | +0.0130 |
| 6 | 0.5638 | 0.5568 | 0.5630 | +0.0062 |

The primary structured-minus-prose mean was `+0.006633` absolute accuracy
(`+0.663` percentage points), with median `+0.0072`, sample standard deviation
`0.004705`, and win/tie/loss `5/1/0`. A descriptive paired-t interval is
`[+0.001696, +0.011571]`. With five non-ties, the exploratory exact sign test is
`p=0.0625` two-sided (`p=0.03125` one-sided). These calculations are conditional
on this task and these unseeded model runs; they are not paper-level population
inference.

Arm endpoint means were `0.564900` for native, `0.559867` for structured, and
`0.553233` for prose. Thus structured beat evidence-equivalent prose but trailed
native by `-0.005033` on average, losing four of six native comparisons. The
positive primary result does not establish that supplying a prior is better
than unconstrained search.

Order balance does not explain the primary sign pattern. Structured was before
prose in three repeats and after it in three. Mean primary deltas were
`+0.007333` when structured ran first and `+0.005933` when it ran second; the
earlier arm did not systematically win.

## Process Results

| Measure | NATIVE | FREE_TEXT | STRUCTURED_PRIOR |
|---|---:|---:|---:|
| Valid proposal slots | 18/18 | 17/18 | 18/18 |
| Invalid candidate executions | 1 | 0 | 0 |
| Retained candidates | 8 | 3 | 7 |
| Controlled matched/equivalent actions | 4/18 | 12/18 | 14/18 |
| Full-budget mean DRIY | 0.150 | 0.564 | 0.464 |
| Full-budget matched-contrast rate | 0.167 | 0.667 | 0.778 |
| Full-budget coverage rate | 0.750 | 0.750 | 0.667 |

At the declared primary horizon, structured-minus-prose DRIY had mean `+0.15`
and win/tie/loss `2/3/1` with exploratory sign-test `p=1.0`. Because a
half-budget cost of `1.5` is not attainable with unit-cost rounds, the current
aggregator conservatively includes only round 1. This is effectively a
one-of-three-round horizon, not a literal 50% realized budget, and must be
reported as such.

Structured proposals more often made identifiable one-route changes. Retained
structured candidates included isolated character channels, controlled
classifier or ordinal changes, and one joint solver/vectorizer change. Native
search found several larger gains through joint vocabulary, solver, character,
and ordinal ensembles. That flexibility likely explains why native had the
best endpoint despite its lower DRIY and lower matched-contrast rate.

The full-budget DRIY ordering does not support a clean mediation claim. Prose
resolved more total weighted card uncertainty than structured, while structured
repeated contradicted targets more often (`0.667` versus `0.167` mean repeats).
The agent never received verifier card state, so the current document-only
treatment could not directly use the ledger to suppress such repeats.

## Interpretation

V3 reverses the negative v2 primary pattern on a genuinely disjoint endpoint:
structured cards were non-inferior to prose in every repeat and positive in
five. The stronger evidence is specific: structure improved the reliability
with which task-relevant routes were converted into valid, retained candidates
relative to a long prose rendering. It is not yet evidence that the complete
skill improves over no prior or that DRIY mediates endpoint gains.

Two measurement defects remain. First, the v1 AST mapper conservatively missed
at least one NB log-count-ratio implementation whose generic identifier was
`ratio`; this affects full-horizon route attribution but not the round-1 primary
DRIY comparison. Second, the immutable endpoint summary contains a prose-only
sentence saying "Three repeated LLM searches" even though its authoritative
`matched_repeat_count` is 6 and it contains 18 arm results. The numeric artifact
was not rewritten after endpoint opening.

## Consequences For The Next Study

Do not tune the prior on this opened Yelp partition. Before a multi-task study:

1. Separate diagnostic rounds from an explicit final composition/exploitation
   round so controlled measurement does not prohibit high-value joint models.
2. Give only the structured treatment a compact stateful planning view derived
   from its own public observations, while keeping verifier annotations hidden
   from controls.
3. Require proposal-level rival, controlled dimension, and expected observation
   fields for every arm, and freeze a tested v2 AST mapper before execution.
4. Use an attainable primary process horizon such as round 2 of 3, or increase
   the budget to four unit-cost rounds for an exact half-budget comparison.
5. Run the same primary contrast on multiple independently selected benchmark
   tasks with an auditable model-randomness policy. Treat task, not repeated
   trajectories on one task, as the inferential unit.

Raw artifacts are under `artifacts/yelp-autoresearch-pilot-v3`.
