# Ground a SQLite query on Spider 1.0 Test

Use the full public Spider 1.0 test split with 2,147 original questions
and 40 original SQLite databases. Keep question wording and database
contents as published. Use the released reference queries in
`test_gold.sql`. Spider provides no per-question evidence field.
[Spider release](https://yale-lily.github.io/spider)

Freeze the installed value lookup, SQL guidance, and ranking helper
before inference. Use the same Gemma-4-31B-it checkpoint as the BIRD
experiments with thinking disabled, greedy decoding, and seed 42. Both
prompts have the original SQLite schema, the read-only SQL preview,
and the same independent review. Each phase shares a limit of six model
calls and five SQL executions per episode.

Use the plain prompt as the control. Ground the other prompt with stored
values selected by the installed helper and its existing SQL guidance.
Reuse the plain trajectory when the lookup supplies no values and the
prompts are identical. Pair the two prompts on every question. Apply the
frozen ascending-ranking helper after each first proposal and independent
review, with at most one extra check within the same SQL budget. Keep
the previously executable SQL if the revised SQL errors.

Measure execution accuracy on each original database using the result
comparison from Spider's Test Suite evaluator. Keep `DISTINCT` and the
model's own literals. Use `ORDER BY` in the reference to determine
whether row order matters. A leaderboard Test Suite score would require
the distilled fixture databases for the corresponding split. Report
paired wins and losses and token and query costs for value lookup and
ranking at each stage.
[Evaluator documentation](https://github.com/taoyds/test-suite-sql-eval)
