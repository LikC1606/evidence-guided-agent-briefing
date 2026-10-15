# Vectorization mechanism audit (2026-10-08)

This audit reads the completed proposal search and opened endpoint for
`vectorization-westlake-stream-full-20261007`. It does not rerun a provider or
reopen an endpoint. The 288 proposal slots are the three proposal rounds in
24 repeats and four arms; per-arm `round-04-finalize` records are excluded.

## What separated before the endpoint

| arm | valid proposals | public correctness | kept candidates | valid feedback | transport timeouts |
| --- | ---: | ---: | ---: | ---: | ---: |
| ADAPTIVE_PRIOR | 64/72 (88.9%) | 60/72 (83.3%) | 45/72 (62.5%) | 64/72 (88.9%) | 0 |
| EVIDENCE_PROSE | 66/72 (91.7%) | 61/72 (84.7%) | 46/72 (63.9%) | 62/72 (86.1%) | 0 |
| NATIVE | 61/72 (84.7%) | 58/72 (80.6%) | 45/72 (62.5%) | 61/72 (84.7%) | 0 |
| STATIC_CARDS | 65/72 (90.3%) | 61/72 (84.7%) | 47/72 (65.3%) | 64/72 (88.9%) | 2 |

The adaptive arm therefore had no measurable advantage at the proposal,
correctness, or candidate-retention stages. Its rates are close to the static
card arm, while the endpoint comparison also found no clear runtime effect.

## The adaptive mechanism was effectively inactive

Across 24 adaptive repeats:

- 72 runtime events produced 127 card outcomes: 119 `supported`, 7
  `contradicted`, and 1 `no_change`.
- All 127 outcomes had `materially_new_evidence=false`.
- Evidence references were dominated by the same public checks: 74 timing
  observations and 53 correctness observations.
- Every final adaptive runtime state entered the `finalized` gate with
  `global_influence=0.0`.

Thus, the experiment tested a mostly static prior with bookkeeping updates. It
did not test whether adaptive evidence can change the influence of a prior in
response to genuinely new or contradictory observations.

## Endpoint result

The opened endpoint had 96/96 valid observations and 24/24 valid matched
blocks. For `ADAPTIVE_PRIOR - STATIC_CARDS`, where lower runtime is better:

- mean relative delta: `+2.63%`;
- median relative delta: `-2.97%`;
- bootstrap 95% interval: `[-10.34%, +17.01%]`;
- sign test: 14 adaptive wins vs 10 static-card wins, `p=0.541`;
- recommendation: `NO_CLEAR_ENDPOINT_EFFECT`.

## Design implication

The null endpoint result is consistent with a treatment that never received a
diagnostic opportunity. The next benchmark should force a distinction between
old and new evidence: inject a known API, shape, environment, or solver
failure; expose its failure signature; and provide matched priors that are
descriptive, actionable-and-correct, or actionable-but-stale. The primary
endpoint should be recovery success within a fixed repair budget, with runtime
as a secondary measure.

The current vectorization run should remain as a routine-task negative control,
not be expanded as the main confirmatory benchmark.

