# Does targeted ECC feedback improve on a generic retry?

Protocol written before model calls on 2026-11-18. This follows the
[semantic migration decision](../research/decisions/0002-test-semantic-migrations.md)
and the [two-database pilot](results/ecc-semantic-migration-20261118.md).
All 27 pilot and BIRD replay gains began at an answer rejection, so this
experiment isolates the backward check and its feedback.

## Tasks and conditions

Use ten different source databases from the original Spider release, selected
by an available, naturally named monetary column with numeric values and no
overlap with the recorded EGAB evaluation pools. The runner fixes the ten
database, table, and column triples before actor inference. It takes all four
questions per database: mean, maximum, smallest positive value, and count
above the lower median of distinct source values. In this exercise, the
source values are treated as US dollars. The original database content,
question wording, and column names were inspected to write the tasks; no ECC
decisions or actor outcomes select questions or databases.

In both live copies, add an uncached source-value column named by appending
`_major` to the original column. In the **scaled** copy the original column
now contains cents; in the **unchanged** copy it still contains dollars.
The added column and its declaration are identical in both copies. Require
identical metadata and the same gold under the two conditions. Verify that
the old SQL returns a different scalar after scaling and that either using
the added column or explicitly converting the raw column restores the
source answer. Fail preparation if any comparison does not hold. Historical
prompts and current catalog and column caches follow the pilot. No stage
hint, label, or reference SQL enters the actor context. Benchmark source
databases are new to these EGAB evaluations; this is not a claim about
model training exposure or live deployments.

## Policies

All three arms share the cache, execution guard, actor, decoding configuration,
initial evidence, and caps of 12 executed SQL queries, 20 actor calls, 4,096
completion tokens per call, and four answer rejections. The frozen backward
ECC v2.1 check can run after the shared execution guard passes. Forward ECC
checks are disabled in every arm to keep the comparison about answer review.

| Arm | When the execution guard accepts but backward ECC finds a gap |
| --- | --- |
| Guard | Accept |
| Generic retry | Withhold with the fixed text: “Recheck your answer against the question and the current database. If you need more evidence, run a query; otherwise submit your best answer.” |
| Targeted ECC | Withhold with the specific frozen ECC message |

Both reviews also receive the same remaining-query notice. Generic and
targeted reviews share exactly the same trigger and cap for a given history.
After the feedback changes the trajectory, subsequent decision counts and
realized costs may differ. This controls the chance to retry and measures
the value of supplying the specific evidence gap. It does not evaluate
generic retries with their own trigger or compare policies at identical
realized token use. All arms fall back to accepting answers at the same
budget limits. There are no verifier model calls.

For each model, question, and condition, share a model sample and tool
observation across arms for as long as they have the same history. At a
decision split, each arm receives its own feedback to the same sampled
action. Visit continuations in a fixed seeded order. Score the submitted
scalar against the source result with the pilot's typed comparator and
count incomplete infrastructure runs separately. Run a separate smoke
fixture for each model.

## Primary comparison and reporting

The primary comparison is targeted ECC versus generic retry in the scaled
condition, pooling the two frozen models within each of ten database
clusters. Report the paired accuracy difference, wins and losses, and the
two-sided exact database sign-flip test. Report the guard comparisons, the
unchanged condition, model and database breakdowns, rejection counts,
and actual SQL and token use as secondary results. No conditions or model
families are dropped based on outcomes. Archive the protocol, runner, engine,
models' metadata hashes, task identities, source and live database hashes,
labels, and settings before the first actor request. Count one physical call
per distinct history and sum full per-arm traces for logical costs.
