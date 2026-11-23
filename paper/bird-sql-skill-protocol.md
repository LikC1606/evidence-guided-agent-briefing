# SQLite query grounding skill on BIRD Dev

The study uses all 1,534 original questions, external evidence, column
descriptions and 11 SQLite databases from BIRD Dev 2024-06-27. Inference
uses Gemma-4-31B-it with thinking disabled, the original execution tool,
and the same six call and five executed SQL limits as the archived BIRD
review study. The official EX function grades complete result sets with
the 30-second limit. The manifest pins the benchmark, tool, model files,
skill text and settings before the full run.

The first version appends the ground-sqlite-query skill to the
system message. It asks for a short plan that names the output and
determines the relevant predicates and calculations before proposing
SQL. It calls for a data probe when competing interpretations depend on
an unresolved fact. The model has the same query and answer actions in
both runs. During inference the plan is generated inside the original
call budget and recorded in the response. The tool uses the SQL action
and content fields.

The primary comparison is execution accuracy for skill with independent
review versus the archived plain prompt with independent review.
Compare skill and plain prompts at the first executable proposal to
measure initial generation separately. The archived baseline uses the
same model configuration and official dataset. Within each run, the
first proposal is shared by the guard and independent reviewer. The
independent review instruction is the same in both runs. In the skill
run the skill remains visible throughout the episode.

Use all questions, including failures to produce valid SQL. Report
paired wins and losses, two-sided exact sign flips over the 11 databases,
accuracy by difficulty, and actual model calls, SQL, and token use.
This tests a complete skill under common resource limits. Differences
in prompt length and realized costs are part of the measured policy.
The exact skill is written after the earlier aggregate BIRD study.
Treat this release as a public development benchmark.

## Candidate selection

The second version compares the independently reviewed plain SQL with
the first skill version's initial SQL. Both judges run when both SQL
statements fit in the shared budget and differ in both text and preview.
The judges see the same question, schema, evidence and saved previews.
The reviewed plain SQL is always candidate A. The generic judge checks
which SQL answers the question. The skill judge compares the output,
grain, predicates and calculations. Both can repair an error in the two
statements. The other items retain the reviewed plain SQL. Grade each
policy on all 1,534 questions, including the regraded incumbent, and
account for both generation branches when reporting the cost.

## Retrieval from BIRD Train

The third version retrieves up to three worked question, evidence and
SQL examples from the [official BIRD Train questions](https://github.com/user-attachments/files/15820826/train.json).
The corpus contains 9,428 examples from 69 databases. Its SHA-256 is
`abf17d3def22f56f41b3e139b94bba3fa4a986280abcbf6df2d7f30150695520`.
The retriever ranks examples using BM25 over words and adjacent word
pairs in the question. It normalizes numbers, takes at most one example
per training database, and skips exact normalized question matches.
Train and Dev database identifiers are disjoint. Retrieval uses the
target question and database identifier. Evaluation answers and
outcomes are unavailable to the retriever and model.

Place the worked examples between the target schema and target
question. Use the skill's SQL guidance for initial generation and
retain it in independent review. The guidance treats examples as SQL
patterns and binds all identifiers, codes, and values to the target.
It allows a live probe to resolve ambiguity about values, join grain,
or comparison scope. Keep the model, data, tool, and per-episode limits
from the earlier runs. Freeze the full example assignment, skill, and
runner before inference. Compare initial generation and independent
review to their respective plain baselines. Report paired outcomes,
including the comparison between skill alone and plain with review,
alongside model calls, executed SQL and tokens. The experiment tests
retrieval and the shorter SQL guidance together on the same Dev split.

## Lookup of live SQLite values

The fourth version searches the current database before generating SQL.
Candidates are spans of up to six words from the question and strings
quoted in the question or the supplied evidence. A separate read-only
pass looks for case-insensitive exact matches in text and date columns
or columns without a declared type. The helper batches lookups by
database. Each question receives only values matching its own input.
The prompt preserves the actual table, column and stored spelling. It
shows up to 12 matches, prioritizing quoted strings and longer spans.
No training examples, gold SQL, or scoring results enter the prompt.

Use the same prompt and independent reviewer as the plain run. If the
helper finds matches, add the values and the skill's instructions for
using them to ground SQL. Otherwise the prompt is exactly the plain
prompt. Report separate generation and review comparisons, the number
of questions receiving matches, and the cost of both the read-only
lookup pass and the model rollouts. Freeze the matches, driver and skill
before the full rollout. Treat comparisons between all skill versions
as development results on the same public split.

## Filtered value lookup

The fifth version keeps the SQL guidance from version four. Its lookup
recognizes column and literal pairs in explicit comparisons in the
provided evidence. It confirms each pair against the current database.
When the evidence names a matching column, only values in the named
columns are shown for that literal, and those records receive priority.
This also lets the helper find unquoted codes such as those in
comparisons of a column to a single letter.

For matches from question wording alone, suppress a short match when
all its occurrences fall inside a longer matched phrase. In columns
whose names contain "name", a lowercase unquoted single word must match
the stored spelling to appear as a result. This reduces coincidences
with capitalized names. The rest of the lookup rules and the twelve
record cap follow version four.

Compare first proposals and independently reviewed answers against
version four on all 1,534 questions. Record the number of prompts
changed, the lookup cost, and the model calls and tokens. Use the
plain prompt for questions without a match. The report also retains
comparison with the original plain prompt and reviewer.

## Lookup of dates in timestamp columns

The sixth version checks ISO dates and ISO day prefixes in explicit
column comparisons. For every requested day the helper checks the
named column for stored timestamps with a space or a T after the date.
It returns one observed timestamp per matching column and day and labels
it as a format example. For that literal, a match in the named column
takes priority over exact text matches in unrelated columns. The
comparison extractor also accepts single inequality operators and
spaced compound operators in the supplied evidence.

Use the same generation guidance and independent review prompt as
version five. Compare both SQL generation and independently reviewed
answers on the complete split. Report how often a timestamp is supplied,
how often the retrieved context changes, and the cost of the additional
read-only lookups. Freeze the skill package and retrieved inputs before
inference.

## Review based on a concrete mismatch

The seventh version extends the earlier independent review prompt. It
asks the reviewer to check which fields, filters and calculations the
question and evidence require, and to identify a specific mismatch
before replacing the proposal. For an empty or surprising result, it
asks for a focused check of the relevant predicate or join.

Replay the fifth version's recorded first proposals and tool
observations on the complete split. Use the same histories, budgets
and value context for the two review policies. Only the added review
guidance changes. Count generation costs as part of the end-to-end
policy cost, and record model calls and tokens used in the review
continuation. Compare the two final answers on all 1,534 questions,
including any with no available proposal to review. Report the number
of initially correct answers that each review breaks alongside the
number of initially wrong answers that it repairs.

## Compact schema with column descriptions

Version eight changes the fifth version's schema presentation. List
every table, view, and column with its declared type, nullability and
key information. List declared foreign keys and full unique constraints.
Place column descriptions next to their columns, merging repeat phrases
and type labels already in the listing. Keep descriptions that lack a
matching column in a separate block. The listing omits nonessential DDL
formatting, default values, and implementation details such as
autoincrement. The question, supplied evidence, lookup records, rollout
instructions, and independent review prompt are the same as in version
five.

On the complete split, compare prediction accuracy and realized token
cost with version five at generation and after review. Record model
calls and SQL executions along with the paired correct and incorrect
counts. The output schema inventory comes from read-only SQLite
metadata and the released column dictionaries.

## Lookup of values in evidence lists

Version nine extends version five's lookup to simple `IN` and `NOT IN`
lists in the supplied evidence. It looks for each listed literal in the
named column and prioritizes matches there. When at least one list member
is absent and the named column has at most eight distinct non-null values,
it can supply the complete set of stored text alongside the missing
literals. The model uses the question and evidence to interpret those
values. This helps distinguish local code encodings from coincidental
matches in other columns.

Keep the full schema, generation and review guidance, model, and budgets
from version five. Freeze the lookup implementation and inputs before
running the complete split. Report official execution accuracy, paired
wins and losses overall and on questions whose retrieved context differs,
and the query and token cost. Record differences from grading timeouts
where identical SQL was submitted.

## Missing sort values in ascending rankings

The ranking review checks questions about a small measured value or an
early known date. For a submitted `SELECT` with a single bare ascending
sort key and a terminal positive `LIMIT`, the helper can suggest adding
`NULLS LAST` so a known value has priority. The helper recognizes explicit
ranking words in the question and skips questions about missing values.
It leaves SQL with an explicit null ordering to the existing workflow.

Replay the helper on the archived proposals and independently reviewed
SQL for every question. Try the suggested query once in the same
read-only tool when the original episode has a query remaining. Keep
the submitted SQL on execution error. Use the pinned official grader
for changed SQL and reuse the archived score for identical SQL on the
same snapshots. Compare paired wins and losses, and report the extra SQL
executions with the original model costs.

## Fresh rollout for the ranking review

Generate and independently review new SQL on the complete BIRD Dev
release with the same Gemma checkpoint, full schema, filtered value
bindings, prompts, and budgets. Freeze the installed ranking helper
before inference. On the new first proposals and reviewed SQL, run the
same ranking review and compare each answer with its own unmodified
counterpart. Report paired gains and losses, extra SQL and the overlap
in corrected questions with the first ranking replay. Both runs use the
same public development questions.

Apply the same review to two other complete archives with version five's
stated model and budgets. Use the original plain prompt with independent
review and the compact schema with filtered lookup and independent
review. Compare each against its own SQL before the ranking review.
Report their scores and token costs alongside the full-schema results.
