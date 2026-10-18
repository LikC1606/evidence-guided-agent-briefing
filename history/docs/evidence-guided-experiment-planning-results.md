# Evidence-Guided Experiment Planning: Latest Skill and Results

This release contains the document-only experiment-planning intervention at
`examples/activescibench-chem/AGENTS.md`. It supplies source-grounded soft
priors while leaving the legal equation and action spaces open. It does not
use a controller, fixed candidate list, equation menu, or prior-calculation
script.

## Development Results

All runs used ActiveSciBench-Chem, `gpt-5.6-terra`, and a maximum of 12
measurements (`4+4+4`, then finalization).

| Version | Treatment | Native | Interpretation |
|---|---:|---:|---|
| v8c, 10 trials/arm | 7/10 exact; mean RMSLE 0.1396 | 5/10 exact; mean RMSLE 0.2231 | Weak positive direction; Fisher two-sided `p=0.6499` |
| v9, 1 pair | RMSLE 0.1470; exact 0 | RMSLE 0.3304; exact 0 | Exposed an ambiguous all-pairs interaction rule |
| v10, 1 pair | RMSLE 0.0186; exact 1 | RMSLE 0.8850; exact 0 | Positive mechanism-development result |

The v10 treatment completed the literature-triggered substrate/inhibitor
`2x2` contrast, covered temperature and enzyme loading, and recovered the
benchmark structure. Native found the concentration coupling but omitted the
active temperature factor. This is evidence that the compact document can
change measurement allocation in the intended direction, but it is not yet a
replicated or paper-level efficacy result.

## Hardened Yelp Autoresearch Pilot

The CPU-only v2 pilot ran `NATIVE`, `FREE_TEXT`, and `STRUCTURED_PRIOR` for
three matched repeats and three autoresearch rounds per arm. The primary
structured-minus-prose accuracy deltas were `-0.0052`, `-0.0064`, and
`+0.0100`; their mean was `-0.000533` with wins/ties/losses `1/0/2`.

This mixed result does not support structured-prior superiority. It validates
an automated, no-human-gate execution path with harness-only calibration labels,
a separately sealed endpoint, isolated candidate processes, and post-endpoint
hash verification. See [yelp-autoresearch-pilot-v2.md](yelp-autoresearch-pilot-v2.md).

The pre-registered v3 follow-up used a disjoint partition, six balanced
chronological blocks, round-major execution, and verifier-side AST/ledger
metrics. Structured-minus-prose endpoint deltas were `+0.0082`, `+0.0028`,
`0`, `+0.0096`, `+0.0130`, and `+0.0062`; mean `+0.006633`, W/T/L `5/1/0`.
Structured nevertheless trailed native by `-0.005033`, and DRIY did not provide
a consistent mediation signal. See
[yelp-autoresearch-pilot-v3.md](yelp-autoresearch-pilot-v3.md).

## Scope and Limitations

- The interaction rule is now card-triggered: test the rival pair named by a
  prior card before unrelated interactions.
- Activity and shape floors protect coverage without restricting the legal
  hypothesis space.
- The direct document smoke verified automatic skill loading and execution,
  but was not an efficacy experiment.
- Raw run directories, transcripts, logs, and generated artifacts remain
  local and are intentionally excluded from this repository release.
- The Yelp pilot is one task with repeated searches, not multi-task
  confirmatory evidence.

Skill SHA-256: `4d3f9af995a79de4aa8557c93ffa6f18ff81417a1b752e7ba7c92a00eb08f8ff`
