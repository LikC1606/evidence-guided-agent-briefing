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

## Scope and Limitations

- The interaction rule is now card-triggered: test the rival pair named by a
  prior card before unrelated interactions.
- Activity and shape floors protect coverage without restricting the legal
  hypothesis space.
- The direct document smoke verified automatic skill loading and execution,
  but was not an efficacy experiment.
- Raw run directories, transcripts, logs, and generated artifacts remain
  local and are intentionally excluded from this repository release.

Skill SHA-256: `c81981fb6faa614008bfa6beabe588078ad36674342fa169c36503dac586684b`
