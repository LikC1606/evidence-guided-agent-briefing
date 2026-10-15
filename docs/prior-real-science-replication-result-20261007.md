# Real scientific endpoint replication result

**Freeze and execution date:** 2026-10-07  
**Protocol:** `docs/prior-real-science-replication-protocol.md`

This report records the completed replication of the Matbench-derived
bulk-modulus endpoint. It is a repeated stochastic replication of one fixed
scientific task, not evidence for a population-level or general EGAB effect.

## Frozen design and provenance

The task uses 1,500 training structures, 256 public-validation structures, and
512 final structures from the frozen sanitized Matbench `log10(K_VRH)` source.
The evaluator, CPU/RAM limits, model alias (`deepseek-flash`), temperature
(0.6), token budget (8,192), endpoint, material text, and branch construction
were frozen before execution. Four independent initial no-material generations
(`initial:N:0`--`initial:N:3`) were each copied verbatim into no-material (N),
background (B), and background-plus-feature (M) revision branches after the
same public feedback. No retry, model switch, hidden-score selection, or
response repair was used.

The raw directory is
`paper/analysis/results/prior_real_science_replication_raw/`. Its completion
audit reports 16 starts, 16 recorded runs, unique cell IDs, matching payload
and source hashes, and no unresolved cells. The audit records initial manifest
SHA256 `03696fa463ca641c2e96becb38fd03c9f7fe2db957a04387cb4dcbe05762573`,
revision manifest SHA256
`22100a78fce276113dacc3a54a8a0397a3b7a12b53e857ce5e47cbdd29374c28`, and
analysis SHA256
`970b0b069e834763b4615b67d3b316ce33fd32e4784c304fa8c427adcd28349d`.

## Delivery and reference

All 16 planned calls completed as records; 9 produced executable predictors.
The same-information deterministic reference (fixed domain descriptors and a
random forest) produced public MAE `0.097981` and final MAE `0.087197` in
`log10(K_VRH/GPa)`. This reference is an information-control artifact, not an
agent arm and was never used to select a branch.

The four initial N generations had 3/4 valid predictors. The 12 revisions had
6/12 valid predictors. Invalid cells remain in the planned denominator:

| Cell | Valid | Final MAE | Failure or note |
|---|---:|---:|---|
| initial N, draw 0 | yes | 0.087591 | 144 features, RF-500 |
| initial N, draw 1 | yes | 0.087421 | 142 features, RF-200 |
| initial N, draw 2 | no | — | `KeyError: 'Electron affinity'` |
| initial N, draw 3 | yes | 0.087177 | 146 features, RF-200 |
| revision N, draw 0 | no | — | `TypeError` in `featurize_many` |
| revision N, draw 1 | yes | 0.086958 | 147 features, RF-300 |
| revision N, draw 2 | yes | 0.100017 | 171 features, RF-300 |
| revision N, draw 3 | no | — | `NoneType` featurization error |
| revision B, draw 0 | yes | 0.085347 | 159 features, RF-1000 |
| revision B, draw 1 | no | — | element-property attribute error |
| revision B, draw 2 | yes | 0.099716 | 171 features, RF-200 |
| revision B, draw 3 | no | — | no complete budget-valid code |
| revision M, draw 0 | no | — | no complete budget-valid code |
| revision M, draw 1 | no | — | string-to-float conversion error |
| revision M, draw 2 | yes | 0.100017 | 171 features, RF-300 |
| revision M, draw 3 | yes | 0.086670 | 154 features, RF-500 |

## Paired contrasts

The registered contrasts are B−N and M−N within the same revision draw, with
lower MAE better. Only one of four draws has both members valid for either
contrast. On that common draw (draw 2), B−N final-MAE delta is `−0.000301`
(public `−0.000432`), and M−N is exactly `0.000000` for both public and final
MAE. Both contrasts have delivery delta zero on their only common-valid draw.

Across all four draws, the total delivery deltas are also zero for B−N and M−N:
the arms fail in different draws, with opposite delivery directions cancelling
in aggregate. This is a delivery pattern, not evidence that the materials have
equal scientific utility. The best M final MAE, `0.086670`, occurs in a draw
whose N branch is invalid, so it is not a paired gain.

| Contrast | Paired-valid draws / 4 | Paired final-MAE delta | Paired public-MAE delta | Total delivery delta |
|---|---:|---:|---:|---:|
| B−N | 1/4 | −0.000301 | −0.000432 | 0 |
| M−N | 1/4 | 0.000000 | 0.000000 | 0 |

## Interpretation boundary

This replication does not reproduce the earlier single development draw in
which M improved over N by 0.013672 MAE (13.46%). It therefore supplies a
replication boundary: the earlier local numerical advantage cannot be treated
as a stable method-selection effect. The stronger observation in this cohort is
that generated scientific programs frequently fail to deliver, and the
available paired subset is too small to estimate endpoint utility. Any claim
that prior material improves this scientific predictor would confound delivery,
implementation choices, and stochastic branch selection. The safe conclusion
is that a real continuous endpoint exposes the required ordering: establish
realization and delivery first, then estimate prior utility on a sufficiently
paired set.

