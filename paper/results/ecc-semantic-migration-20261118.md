# Additive ECC under semantic migration (2026-11-18)

With a shared execution guard and identical actor actions until the first
policy difference, adding ECC v2.1 improved accuracy on the migrated BIRD
tasks and on a two-database currency pilot. The same currency questions
showed no accuracy gain without the scale change. ECC used more SQL and
actor tokens in every condition.

## Comparison

The [frozen protocol](../ecc-semantic-migration-protocol.md) compares a cache
and an execution guard with the same policy plus frozen ECC v2.1. Both actors
see the same historical schema and change notice, and can query the same live
data and metadata cache. The harness requests each actor action once and
shares the history until ECC changes a policy decision. Both arms account
for the shared work in their logical costs.

The BIRD comparison reuses all 30 post-migration questions from the earlier
BIRD-Migration 60Q archive across six databases. The pilot uses 12 new
questions on `sakila_1` and `wine_1`, two Spider databases absent from previous
EGAB evaluations. Both pilot conditions add an unchanged dollar column to the
live schema. Only the scale-change condition stores cents in the original
column. The same old SQL returned an incorrect scalar on all 12 questions in
that condition; both the dollar column and an explicit conversion reproduced
the original gold answer. Selection and grading were frozen before rollout.
Qwen3-8B Thinking and Gemma-4-31B-it Thinking completed all 108 scored model
pairs (216 policy outcomes) with zero infrastructure errors. Separate smoke
tests passed for both models.

## Accuracy and cost

| Condition | Cache + execution guard | Guard + ECC | Difference | ECC wins / losses / ties | Exact database-level p |
| --- | ---: | ---: | ---: | ---: | ---: |
| BIRD post-migration (6 databases) | 29/60 | 41/60 | +20.0 pp | 12 / 0 / 48 | 0.0625 |
| Currency: dollars to cents (2 databases) | 9/24 | 24/24 | +62.5 pp | 15 / 0 / 9 | 0.5 |
| Currency: dollars retained (same 2 databases) | 24/24 | 24/24 | 0.0 pp | 0 / 0 / 24 | 1.0 |

On BIRD, Qwen went from 5/30 to 13/30 and Gemma from 24/30 to 28/30.
Seven of the 12 gains came from `student_club`. Both policies failed to
submit on BIRD task `bird-009` with both models; the actor used its full call
budget and the policies never diverged. In the scaled currency pilot,
Qwen went from 0/12 to 12/12 and Gemma from 9/12 to 12/12. Both scored
12/12 per arm without the scale change. The policy gap was 62.5 percentage
points larger with the scale change, a descriptive comparison across two
databases. Neither positive comparison meets a 0.05 threshold at the
database level.

| Condition | Executed SQL: guard / +ECC | Actor calls: guard / +ECC | Actor tokens: guard / +ECC |
| --- | ---: | ---: | ---: |
| BIRD post-migration | 125 / 187 (+49.6%) | 242 / 388 | 562,411 / 856,651 (+52.3%) |
| Currency: dollars to cents | 42 / 71 (+69.0%) | 78 / 139 | 96,620 / 220,337 (+128.0%) |
| Currency: dollars retained | 32 / 62 (+93.8%) | 69 / 127 | 85,979 / 179,534 (+108.8%) |

There were no verifier model calls. The physical experiment made 658 actor
calls and 324 online SQL queries and consumed 1,271,044 actor tokens after
counting the shared prefix only once. Database preparation used 150
historical metadata reads and 192 live metadata reads, the latter building
96 cached receipts. Preparation and smoke costs are outside the table.
Per-model and per-database totals are in the [statistics JSON](ecc-semantic-migration-20261118.json).

## What the checks did

- **Unit sampling corrected a real error.** In the scaled `wine_1` question
  `currency-wine_1-03`, both arms computed `MAX(Price) = 8500` and proposed
  `8500` dollars. ECC requested a side-by-side sample of `Price` and
  `Price_major`; Qwen then submitted the reference answer `85` dollars.
  Without a scale change, the same check withheld the already correct `85`
  and the actor had to sample before successfully submitting it again.
- **A successful query can still use a stale label.** On `bird-058`, Qwen's
  SQL with the old legality label returned `0`. ECC flagged an unverified
  filter, the actor inspected the current status codes, and the corrected
  query using `DCI_LEGAL` returned `35`.

All 27 wins started with a backward answer rejection. Nine BIRD wins
involved a `C3b` unit or sibling check, and three started with the zero-value
check. All 15 scaled currency wins involved `C3b`. The policy also withheld
at least one gold-matching answer in 16 BIRD, 3 scaled currency, and 21
unchanged currency rollouts; all eventually submitted a correct answer.
This comparison measures the ECC policy including the extra chance to
investigate. It does not separate its targeted feedback from a generic retry
prompt with the same budget. The evidence is from benchmark-derived storage
changes, including a BIRD pool exposed in earlier studies and a small new
currency pilot. It does not establish general performance under partition
changes or in live deployments.

## Reproduction

From the repository root:

```bash
python -B paper/analysis/ecc_semantic_migration_results.py \
  --inputs paper/results/ecc-semantic-migration-20261118-inputs.json \
  --check paper/results/ecc-semantic-migration-20261118.json
```

The [compact inputs](ecc-semantic-migration-20261118-inputs.json) preserve
per-pair metrics and receipt hashes. With `--run-dir` in place of
`--inputs`, the analysis also validates the freeze, shared prefixes,
forking actor actions, and scores from the full receipts. The local archive
`/data/lzh/workspace/outputs/research/egab-acl-semantic-migration-20261118`
contains the databases, labels, trajectory files, and runner freeze
`d916bb8a22ab97f4742c7f88bf558705f87f1006ee73fefa1fefa86d3f6d387d`.
See [the builder and rollout runner](../analysis/ecc_semantic_migration.py)
for the preparation and inference commands.
