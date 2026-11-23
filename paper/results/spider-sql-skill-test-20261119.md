# Frozen SQLite skill on Spider 1.0 Test

Evaluate all 2,147 public test questions on their 40 original SQLite
databases. The run freezes the value lookup, SQL guidance, and ordering
helper previously evaluated on BIRD Dev. The plain and grounded prompts
use Gemma-4-31B-it with thinking disabled, the same read-only execution
tool, and the same independent reviewer. Spider supplies the question
and the database schema. The value lookup reads the original database.
[Spider release](https://yale-lily.github.io/spider) · [Protocol](../spider-sql-skill-protocol.md)

Execution accuracy compares full results on each original database using
the result comparison function from the pinned Test Suite evaluator.
It preserves row multiplicity and preserves row order when the reference
has `ORDER BY`. The model supplies its own literals. All 2,147 reference
queries in the published `test_gold.sql` executed successfully. Inspection
of the central directory of the authors' public distilled archive
found fixtures for the 20 Spider Dev schemas and eight other datasets.
The execution scores below use the 40 original Test databases.
[Pinned evaluation code](https://github.com/taoyds/test-suite-sql-eval/blob/e97acc546ecbee8fa27fa8dbf025ef61493a876c/exec_eval.py) · [Public distilled archive](https://drive.google.com/file/d/1mkCx2GOFIqNesD4y8TDAO1yX1QZORP5w/view?usp=sharing)

| Policy | Correct | Execution accuracy | Model calls | Rollout SQL | Model tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain first proposal | 1,854 | 86.35% | 3,096 | 2,341 | 1,778,629 |
| First proposal with value lookup | 1,877 | 87.42% | 3,021 | 2,304 | 1,845,736 |
| Plain with independent review | 1,882 | 87.66% | 5,304 | 2,486 | 3,516,558 |
| Value lookup with independent review | 1,882 | 87.66% | 5,203 | 2,402 | 3,625,604 |

The lookup adds verified values to 538 prompts and shares the original
trajectory on the other 1,609. The lookup pass runs 450 read-only SQL
statements across the 40 databases in 0.21 seconds. It wins 30 questions
and loses 7 at generation (+23, +1.07 pp, exact database sign-flip
p = 0.0303). One example is item 72, where the lookup shows that
`Customers.gender_code` stores `Female`. The plain first proposal
used `F` and the lookup proposal used the stored spelling.

The plain reviewer fixes 44 answers and breaks 16. The reviewer with
lookup fixes 22 and breaks 17. The plain reviewer also corrects 23 of
the 30 initial wins for lookup. The two reviewed policies finish with
six wins apiece in their paired comparison. Compared with the plain
reviewed policy, the lookup first proposal uses 47.5% fewer model
tokens and answers five fewer questions correctly (21 wins, 26 losses).

The ordering helper executed 31 additional queries for each of the four
policies. Each query returned the same rows in the same order as its
original SQL. It changes no item scores on this original test split.

Frozen inputs and rollout traces are in `full`. Predictions, scores,
paired comparisons, and the pinned comparator are in `scored`. Both
directories are under
`/data/lzh/workspace/outputs/research/spider-sql-skill-test-20261119`.

From the EGAB root, regrade the complete archive into a fresh directory.

~~~sh
spider_study=/data/lzh/workspace/outputs/research/spider-sql-skill-test-20261119
/usr/bin/python3 -B paper/analysis/spider_sql_skill_results.py \
  --run "$spider_study/full" --official "$spider_study/official-exec-eval.py" \
  --out "$spider_study/scored-recomputed" --workers 8
~~~
