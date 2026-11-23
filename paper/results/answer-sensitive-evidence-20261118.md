# Answer-sensitive evidence selection: preflight results

When the query plan and possible unit mappings were supplied, selecting a
dictionary field by its effect on the answer improved coverage under one
lookup and reduced lookups at the same coverage under two. The experiment
uses three SQLite tables derived from [Spider](https://aclanthology.org/D18-1425/).
It runs no language models and the policies receive no migration notice.

## Design and results

The [frozen protocol](../answer-sensitive-evidence-protocol.md) crosses
three source tables, five constructed count plans, four assignments of
dollars or cents to the two columns, and four dictionary availability
patterns: 240 scenarios per budget. Each policy sees the same stored
rows, candidate mappings, and stale prior. A lookup costs one request
even if the current dictionary has no definition for that field.
Scoring uses direct integer comparisons, checked against the scalar
counts from SQLite.

| Policy | Lookup cap | Correct | Incorrect | Withheld | Dictionary lookups | Candidate counts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Use stale prior | 1 or 2 | 144 | 96 | 0 | 0 | 240 |
| Lookup first, either order | 1 | 96 | 0 | 144 | 240 | 720 |
| Check sensitivity, then use either fixed order | 1 | 96 | 0 | 144 | 192 | 960 |
| Choose the field by its effect on the answer | 1 | 120 | 0 | 120 | 192 | 960 |
| Lookup first, either order | 2 | 144 | 0 | 96 | 480 | 540 |
| Check sensitivity, then use either fixed order | 2 | 144 | 0 | 96 | 336 | 960 |
| Choose the field by its effect on the answer | 2 | 144 | 0 | 96 | 264 | 960 |

With one lookup, the selection policy answered 24 more scenarios than
either fixed order with the same early stop, dictionary cost, and SQL
work. All 24 gains came from the plans where exactly one column could
change the count. The two policies tied on the two-column cases. With
two lookups, all evidence-aware policies answered the 144 scenarios
that the available dictionary could settle. Selection cut 72 lookups
(21.4%) relative to the fixed order with early stopping. Compared with
reading the dictionary first, selection did more candidate computations
to save lookups. Each policy used one SQL statement per scenario;
multiple candidate counts share a statement, so statement counts alone
do not measure computation or latency.

For example, in the hiring-products fixture one count asks for bookings
whose first amount is above USD 387 and second amount above USD 24.
All 15 records pass the second condition under both possible encodings.
The count is 15 or 0 depending on the first field's unit alone. Looking
up the second field cannot settle the answer, although it appears in the
SQL. In the separate counterexample, the true divisor is 1,000 and is
missing from the declared candidates. The method returns 3 without a
lookup because the declared candidates agree; the correct count is 0.
Agreement supports an answer only within the declared candidates and
with accurate current evidence.

The scenarios were designed to expose irrelevant and relevant checks.
They establish the mechanism's behavior under those conditions, not the
frequency of such cases or accuracy on natural queries. The priority
rule did not establish an advantage when both fields mattered. A cheap
bulk dictionary can also erase the savings from selecting individual
fields. A stronger test would derive candidates without access to the
true encoding, vary the number of relevant fields and evidence sources,
and compare against a query-aware lookup heuristic at matched budgets.

## Reproduction

The [statistics JSON](answer-sensitive-evidence-20261118.json) retains
counts by plan, budget, and lookup order. The local archive at
`/data/lzh/workspace/outputs/research/egab-answer-sensitive-evidence-20261118`
contains the fixed rows, query plans, source database hashes, protocol, and
runner. Its freeze SHA256 is
`66cd29285cd58e1b12e91b6ba70ab8fc60875ca69437851c30d3ddabd4ed2123`.
With Python 3.11 or later, run from the repository root:

```bash
python -B paper/analysis/answer_sensitive_evidence.py run \
  --run-dir /data/lzh/workspace/outputs/research/egab-answer-sensitive-evidence-20261118 \
  --check paper/results/answer-sensitive-evidence-20261118.json
```

The same [runner](../analysis/answer_sensitive_evidence.py) can reconstruct
the fixtures from Spider using `prepare --help`.
