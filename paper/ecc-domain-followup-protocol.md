# Dictionary checks on official statistics

This pilot tests two checks before a database agent submits a scalar. We ask
how many wrong answers reach review, how often review interrupts a correct
answer, and whether naming the evidence helps the agent recover. The unit and
code reassignment comparisons use their original protocols.

## Questions and references

The new cohort has 12 previously unused English questions from
[LOCuST](https://lagewel001.github.io/LOCuST/), at commit
`85ca939f3eaf78b19f46717af367a8051ce2c706`. Use one-based lines
1, 6, 32, 55, 56, 73, 75, 106, 190, 192, 234, and 299. These questions have one
numeric answer field and cover energy, household or industry statistics,
dairy, and Caribbean import data. They include category selection, periods,
strict numeric bounds, and cross-table aggregation. Use the benchmark's
frozen fact rows and expose the relevant tables and Statistics Netherlands
dictionary entries. Match the reference in DuckDB, then check the SQLite
translation and the selected numeric result. The question text is unchanged
apart from the first pilot's source-unit instruction.

The diagnostic cohort repeats Massachusetts, Colorado, and Wyoming ACS PUMS
2018 and Massachusetts 2017. The four samples cover one
[Census occupation classification change](https://www.census.gov/topics/employment/industry-occupation/about/occupation.html).
They share the task wording and the historical dictionary entry. The live
SQLite dictionary follows the applicable release. The 2017 sample controls
for the old group remaining valid. Wyoming 2018 controls for the second
occupation having no respondents in one sample. Neither cohort's actor
prompt announces a migration. Only the scorer reads reference SQL or gold
answers. Prior receipts are used for rule development and replay.

## Intervention

The reviewer locates the latest single-row receipt in which the proposed
number appears and the SQL reads a fact table. It uses the live code
dictionary and the SQL's parsed operators.

- A plain, ungrouped `SUM(column)` can mix a documented total and at least
  one component on the same axis. The checker reads an explicit list in
  the total's description or an official category group whose title matches
  the total's topic. It checks both unrestricted axes and axes restricted
  with literal equality or membership. The check indicates potential
  overlap. A row's presence and nonzero contribution depend on all filters.
- A `COUNT` that returns zero can use a code absent from the relevant
  live dictionary. The checker inspects positive literal predicates
  in the filter, including a positive membership subquery, and ignores a
  zero when its queried codes remain valid in the dictionary. A populated
  code whose meaning narrows can pass this check.

The checker reads a dictionary index prepared once per database and makes
zero additional SQL or model calls at review time. The actor can inspect the
dictionary over the same read-only SQL interface as the fact tables. Once
the checker flags an answer, a replacement needs a fact receipt. The check
has partial coverage by construction. It does not judge gap-free reasoning,
resolve question ambiguity, or validate arbitrary SQL expressions.

## Comparison and reporting

Use the frozen execution guard, SQLite runner, seed, and limits of the
prior pilot. Qwen3-8B and Gemma-4-31B-it each use the same initial messages
and the same actor trajectory for all arms until the guard permits an
answer that the dictionary checker flags. Then compare submitting the
answer, generic review, and review that names the dictionary evidence.
For the two review arms the trigger and remaining budget are identical at
the split. If a conflict remains at a bound, both review policies withhold
the result. Each actor can also submit `ABSTAIN` when its evidence is
insufficient. An abstention has no numeric answer and scores zero in
accuracy. Report it separately from wrong submissions.

Freeze the rule, questions, dictionaries, and answers before the new
rollouts. Report accuracy, wrong guard answers that reached review,
interruptions of correct guard answers, corrections and regressions,
abstentions, and the number of actor SQL calls. Give per-model results for
the chosen examples. Treat same-table questions and both model outcomes
as dependent. The selected subset and the single ACS change support
descriptive conclusions.
