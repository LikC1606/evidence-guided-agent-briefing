# Hardened Yelp Autoresearch v3 Preregistration

## Claim Boundary

This is a no-human-review, CPU-only follow-up on one hardened Yelp Review Full
derivative. It estimates within-task search behavior and endpoint deltas. It is
not an official Yelp score, an independent-task confirmatory result, or evidence
of broad generalization. The structured prior remains `proxy_reviewed` and is
frozen unchanged from the v2 pilot.

## Fresh Partition

Use the pinned source snapshot
`c1f9ee939b7d05667af864ee1cb066393154bf85` and the existing
`sha256_split_index_rank_with_offsets_v2` ordering. Freeze these offsets:

| Partition group | v2 rank window | v3 rank window |
|---|---:|---:|
| train + calibration | `[17500, 35000)` | `[35000, 52500)` |
| evaluation + reserve | `[10000, 20000)` | `[20000, 30000)` |

The windows are disjoint by construction. Selection uses only seed, split, and
source index, never text, labels, proposals, calibration scores, or v2 endpoint
outcomes. Do not open v3 evaluation labels before all search arms complete.

## Treatments And Estimands

Use `NATIVE`, `FREE_TEXT`, and `STRUCTURED_PRIOR`. The primary endpoint estimand
is paired `STRUCTURED_PRIOR - FREE_TEXT` final top-1 accuracy. Secondary endpoint
estimands are structured-minus-native and free-text-minus-native. Report all
paired repeat deltas, mean, median, dispersion, confidence interval, and
wins/ties/losses without treating six within-task repeats as six independent
benchmark tasks.

The primary mechanism estimand is paired `STRUCTURED_PRIOR - FREE_TEXT` DRIY at
half of the three-round budget. Also report full-budget DRIY, weighted resolution,
coverage, matched-contrast rate, redundancy, challenge count, and invalid action
rates. DRIY measures resolved decision-relevant uncertainty, not endpoint gain.

## Frozen Execution

| Item | Value |
|---|---|
| Repeats | 6 chronological matched blocks |
| Arms per repeat | 3 |
| Candidate rounds per arm | 3 |
| Total proposals | 54 |
| Proposal model | `gpt-5.6-sol`, reasoning effort `medium` |
| Candidate limit | 180 seconds, four pinned CPU threads |
| Keep rule | strict public top-1 accuracy improvement |
| Human review | waived |

Use all six permutations exactly once per six-repeat block:

1. `NATIVE, FREE_TEXT, STRUCTURED_PRIOR`
2. `NATIVE, STRUCTURED_PRIOR, FREE_TEXT`
3. `FREE_TEXT, NATIVE, STRUCTURED_PRIOR`
4. `FREE_TEXT, STRUCTURED_PRIOR, NATIVE`
5. `STRUCTURED_PRIOR, NATIVE, FREE_TEXT`
6. `STRUCTURED_PRIOR, FREE_TEXT, NATIVE`

Stage all three arms before the first proposal. Execute round-major: within each
round, use the repeat's frozen arm order, and do not complete one arm's entire
trajectory before its matched arms. The proposal interface exposes no auditable
sampling-seed control. Therefore `repeat_seed` is a prompt/artifact pairing label
only; do not claim paired model randomness or deterministic replay.

## Verifier Annotation

Use one arm-invariant deterministic Python-AST rubric for every arm. Extract
classifier family and parameters, word and character vectorizers, n-gram ranges,
feature caps, model structure, and NB log-count-ratio signals. Map controlled
changes to cards `Y001` through `Y004`; tag joint or unidentifiable changes as
unmatched and do not count them as qualifying DRIY resolutions.

Keep all raw action profiles, card IDs, card states, and belief ledgers verifier-
side. Never include them in `NATIVE` or `FREE_TEXT` prompts. A contract-valid
controlled candidate that strictly improves public accuracy supports its card;
a valid non-gain contradicts it. Invalid or missing observations cannot change
card state. Freeze the rubric hash, raw trace hash, workspace visibility audit,
ledger, and run index before endpoint scoring.

## Gates And Analysis

Abort endpoint scoring unless all 18 arms, 54 proposal records, workspace audits,
process traces, ledgers, and information-efficiency rows exist and match the
frozen completion hashes. Keep invalid candidates in denominators and do not
exclude a completed arm after observing its score. Open the endpoint once, after
`search_complete.json` exists.

This v3 run evaluates the corrected harness and a fresh partition. It does not
retroactively repair v2, and v2 endpoint observations must not be used to edit
the prior, proposal prompts, AST mapping, keep rule, or primary estimands.
