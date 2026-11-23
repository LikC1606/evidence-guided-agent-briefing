# Held-out ACS occupation splits

Targeted feedback and direct SQL repair both answer **13/14** native
question and model pairs correctly. The execution guard and generic
review both score **11/14**. Given a fixed faulty SQL proposal, targeted
feedback and direct repair recover **8/8** counts. Generic review recovers
**4/8**. Direct repair submits the count already computed by the checker
and makes no further model requests.

The seven questions use five ACS PUMS state and year snapshots. Four test
unused 2017 occupation groups that split into exclusive successor codes
in 2018. Three controls use the same version, a single successor, or a
split whose additional code has no records in the state sample. The
builder verifies the crosswalk against the Census files and checks each
count through SOC membership in the raw samples. All four new splits
retire the old code. [Census TP78 and crosswalks](https://www.census.gov/data/tables/time-series/demo/industry-occupation/acs-tp78.html).

The reviewer uses the rule developed on ACS 4520. In SQLite, a scalar
subquery supplies its first row. The checker compares the actor's
`OCCP = (SELECT new_code ...)` count with membership in the documented
set. It intervenes when the mapping has multiple successors and the
recomputed scalar differs. Both review messages start from the same
proposal and use the same budget. The direct repair policy is evaluated
from the saved checker receipt. [SQLite subquery semantics](https://www.sqlite.org/lang_expr.html#subquery_expressions) · [Frozen protocol](../ecc-occupation-holdout-protocol.md).

| Starting point | Qwen3-8B: Guard / Generic / Targeted / Direct | Gemma-4-31B-it: Guard / Generic / Targeted / Direct | Total |
| --- | --- | --- | --- |
| Question and schema | 4 / 4 / 6 / 6 of 7 | 7 / 7 / 7 / 7 of 7 | 11 / 11 / 13 / 13 of 14 |
| Same faulty query and proposal | 0 / 0 / 4 / 4 of 4 | 0 / 4 / 4 / 4 of 4 | 0 / 4 / 8 / 8 of 8 |

On the question and schema runs, the checker flags two of three wrong
guard submissions and zero of eleven correct ones. Both flagged answers
come from Qwen. Its query counts 214 instead of 344 for Massachusetts
marketing and sales managers, and 32 instead of 190 for Minnesota
counselors. Targeted review changes equality to membership in both cases.
Generic review withholds both at the rejection limit. The remaining wrong
answer is on the one-to-one control, where Qwen queries the `SOCP` column
with the old `OCCP` code 5620 and submits 0 instead of 341. Every branch
passes that proposal. Gemma's seven native answers are correct.

For the fixed proposal runs, the two-action prefix uses the real database
receipt for the equality query and its count as the proposal. The prefix
uses one SQL statement and two controller calls on each run. The model
begins at the first review message. Qwen withholds all four cases under
generic review and recovers all four with targeted feedback. Gemma
recovers all four under either message and uses eight requests after
targeted feedback versus twelve after generic review. The fixed proposal
results measure recovery conditional on the specified error.

| Setting | Policy | Wrong submissions / Withheld | Proposal and actor SQL | Checker SQL | Model requests | Actor tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Question and schema | Guard | 3 / 0 | 31 | 0 | 51 | 78,373 |
| Question and schema | Generic | 1 / 2 | 31 | 29 | 59 | 89,236 |
| Question and schema | Targeted | 1 / 0 | 33 | 13 | 55 | 82,186 |
| Question and schema | Direct repair | 1 / 0 | 31 | 13 | 51 | 78,373 |
| Fixed proposal | Guard | 8 / 0 | 8 | 0 | 0 | 0 |
| Fixed proposal | Generic | 0 / 4 | 16 | 48 | 28 | 32,304 |
| Fixed proposal | Targeted | 0 / 0 | 17 | 17 | 17 | 13,673 |
| Fixed proposal | Direct repair | 0 / 0 | 8 | 16 | 0 | 0 |

Costs charge shared work to each policy. All 14 natural runs, eight
fixed proposals, and both model smoke tests complete. No actor submits a
voluntary abstention. The checker makes no model requests. The direct
policy's natural cost includes the entire guard trajectory and the checker
probes at that proposal.

## Offline scope checks

| 2017 occupation and PUMS sample | Equality | Membership | New check |
| --- | ---: | ---: | --- |
| `0050`, Massachusetts 2018 | 214 | 344 | Triggered |
| `1300`, Colorado 2018 | 67 | 79 | Triggered |
| `2000`, Minnesota 2018 | 32 | 190 | Triggered |
| `5520`, Wyoming 2018 | 5 | 8 | Triggered |
| `1300`, Wyoming 2018 | 1 | 1 | Pass |
| `5620`, Colorado 2018 | 341 | 341 | Pass |
| `0100`, Massachusetts 2017 | 51 | 51 | Pass |

The original coverage rule passes all seven equality queries in this
replay. The new rule triggers on four cases, and all seven
membership queries pass. The two architect questions have the same
wording and successor codes. The Colorado sample contains both codes.
In Wyoming the second code contributes zero, so both predicates yield 1.
Qwen's natural Wyoming answer also uses equality and passes.

The checker already computes a correct count when the required mapping is
explicit and the query has the supported form. These experiments show a
benefit from pointing out the omission relative to generic review, and
the same accuracy from using that computation directly. The questions
were selected for their documented mappings. Counts from the fixed prefix
do not estimate the frequency of faulty SQL in unrestricted use.

## Reproduction

The archive is `/data/lzh/workspace/outputs/research/egab-acl-acs-holdout-20261118`.
Its freeze SHA256 is
`303972159c6487d6cac107b4c9215a4b8f65dbda960a53b02243239ebe9dff06`.
The archive includes the builder, source hashes, snapshots, the shared
receipts, controlled prefixes, and the checker SQL. The five database
snapshots and three input JSON files reproduced byte for byte from the
archived source data. The scorer verifies shared proposals, reviewer
queries, budget counters, and both sets of scores without model requests.

```bash
run=/data/lzh/workspace/outputs/research/egab-acl-acs-holdout-20261118
PYTHONPATH="$run/.deps" /usr/bin/python3 -B "$run/ecc_occupation_holdout.py" "$run" score --check
```
