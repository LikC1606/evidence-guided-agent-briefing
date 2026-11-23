# ECC v2.1 with matched stage evidence: results (2026-11-18)

On 111 scalar questions from 20 Spider development databases, ECC v2.1 did
not improve accuracy or SQL efficiency over a cache plus a simple execution
guard. Both arms had the same post-migration schema and cache from step 0.
All 444 scored episodes completed with no infrastructure errors. The four
smoke episodes (one per model and arm) are excluded.

## Comparison

The [frozen protocol](../ecc-matched-stage-protocol.md) selected databases
outside the earlier EGAB evaluation pools. The builder renamed table and
selected column identifiers and checked that all 111 reference queries
returned the same scalar before and after migration. Each arm started with
the same catalog and `PRAGMA` receipts, rendered schema, and budgets: up to 12
environment SQL queries, 20 actor calls, and 4,096 completion tokens per call.
Both could reuse exact queries. Cache + ECC used the frozen pre-query and
pre-answer checks in place of the control's simple execution guard. The
comparison estimates the effect of that policy swap given common evidence.

| Outcome | Cache + execution guard | Cache + ECC v2.1 |
| --- | ---: | ---: |
| Qwen3-8B Thinking, correct | 99/111 (89.19%) | 97/111 (87.39%) |
| Gemma-4-31B-it Thinking, correct | 96/111 (86.49%) | 93/111 (83.78%) |
| All model-question pairs, correct | 195/222 (87.84%) | 190/222 (85.59%) |
| Scored environment SQL queries | 321 | 354 |
| Actor calls | 563 | 641 |
| Verifier calls | 0 | 0 |
| Actor tokens (input + output) | 570,832 | 733,695 |
| Cache hits / forward interventions | 0 / 0 | 3 / 4 |
| Answer rejections (events) | 10 | 48 |

| Model | Guard SQL / actor calls / tokens | ECC SQL / actor calls / tokens |
| --- | ---: | ---: |
| Qwen3-8B Thinking | 114 / 240 / 269,739 | 126 / 276 / 327,944 |
| Gemma-4-31B-it Thinking | 207 / 323 / 301,093 | 228 / 365 / 405,751 |

ECC won 0 pairs, lost 5, and tied 217. Accuracy changed by **-2.25 percentage
points** (95% database-cluster bootstrap interval **[-4.50, -0.45]**;
pre-specified two-sided exact sign-flip test **p = 0.125**). The interval is
based on 20,000 resamples of databases with both models and their questions
kept together. The exact test did not reject at 0.05. ECC used **10.28% more
SQL** (95% database-cluster bootstrap interval for the increase **[4.24%,
15.41%]**) and **28.53% more actor tokens**. Neither the accuracy superiority
nor the SQL efficiency criterion in the protocol was met.

The shared stage snapshot holds 100 catalog and column metadata receipts.
Constructing it used 200 metadata reads: the frozen builder read the catalog
and column information for both the schema in the prompt and the cached
receipts. These reads were shared across both arms and are excluded from
scored SQL, along with migration and evaluator operations.

## What changed in the trajectories

A retrospective audit compared parsed actor actions and policy feedback in
all 222 pairs. In 148 pairs, the actions matched through submission. In 62
pairs, including four of the five ECC losses, the parsed actions first
differed before the policies had returned different feedback. In the
remaining 12 pairs, a difference in policy feedback came first.

- On `spider-dev-0218` (`flight_2`, Gemma), both arms ran the same first four
  queries and first proposed the reference answer `0`. The execution guard
  accepted it. ECC rejected it with `C3_UNANCHORED_ZERO`; the actor then used
  `TRIM` to match three rows stored with the source code `' AHD'`. This is the
  one loss where different policy feedback preceded different actor actions.
- On `spider-dev-0220` (`flight_2`, Gemma), the actions differed before the
  first policy intervention. ECC later rejected two submissions of `0`, and
  the actor submitted `3` after trimming the destination code. The reference
  SQL uses exact city and code matching; trimming both brings the reference
  count from `0` to `3`, since `'Aberdeen '` has a trailing space and the
  matching destination codes have leading spaces.
- On `spider-dev-0711` (`world_1`, Qwen), the arms issued different first SQL
  queries before any policy feedback. The control queried for the region and
  submitted the correct answer; the ECC episode queried the district and
  submitted it. A difference in final scores alone cannot identify a check as
  the cause of a loss.

Both flight tasks are losses under the frozen reference SQL, which compares
airport and city strings literally. Their final answers agree with a
whitespace-normalized reading of the questions. The audit retains the original
labels and does not estimate accuracy under a different scoring rule.

This comparison covers renamed identifiers on public Spider development data.
It does not test live migration detection, data changes, unit conversions, or
whether the models saw the tasks in pretraining. The score measures scalar
answer correctness, not official Spider Text-to-SQL accuracy. The earlier
[390-task study](epistemic-coverage-contract-20261113.md) uses different
protocols and baselines; the results are reported separately.

## Offline verification

From the repository root, recompute the [summary JSON](ecc-matched-stage-20261118.json)
from [per-pair metrics and receipt hashes](ecc-matched-stage-20261118-inputs.json)
with Python's standard library:

```bash
python -B paper/analysis/ecc_matched_stage_results.py \
  --inputs paper/results/ecc-matched-stage-20261118-inputs.json \
  --check paper/results/ecc-matched-stage-20261118.json
```

The same [analysis script](../analysis/ecc_matched_stage_results.py), with
`--run-dir` in place of `--inputs`, can verify the freeze, regrade submitted
answers, and check budgets and token counts against the raw trajectories. The
raw run, including the freeze, database copies, and evaluator labels, is in
the local archive
`/data/lzh/workspace/outputs/research/egab-acl-matched-stage-20261118`.
The [rollout runner](../analysis/ecc_matched_stage.py) is in the repository.
The compact inputs above reproduce the statistics without the raw archive or
model access.
