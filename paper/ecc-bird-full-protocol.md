# Follow-up on the complete BIRD development split

Evaluate all 1,534 questions from the official BIRD development release
2024-06-27 on the 11 original SQLite databases. Use the released question
and external evidence text, the live schema, and the released column
documentation. The output is one SQLite statement per question. Keep
every item, including empty or multi-row results. The evaluation uses
the official execution equality function and the release's main reference
SQL. Report results by difficulty and database. This study covers the
public BIRD development split.

The actor and reviewer use Gemma-4-31B-it in non-thinking mode with greedy
decoding, seed 42, and up to 1,024 generated tokens per call. Each policy
gets six model calls and five executed SQL statements including the
shared history. The SQL interface previews up to eight rows and serves
repeated statements from the episode cache. The grader runs the submitted
SQL against the original database without these display limits.
Each episode presents the shared database schema and column descriptions
before the question and its evidence, allowing prefix caching across
questions from the same database. Before the first executable proposal,
every policy receives the same SQL execution feedback. A proposal that
cannot be produced within the initial budget is a failure for every arm.

- Guard submits the first executable proposal.
- Generic and targeted review use the same check on that proposal.
  Generic asks for another check. Targeted supplies rule-specific
  feedback of the same kind used in the controlled studies. The check
  uses the existing unit, zero, scope, ratio, date, join grain, and
  universal exclusion rules. The scorer accepts arbitrary row sets, so
  the review checks the proposed SQL and its receipt directly. It does
  not check for a scalar answer string. No dataset-specific rule is added.
- Independent probe review asks the model to assess every first
  executable proposal and provides the same live database access. It
  decides which observations are worth requesting.

Reviewers make decisions from the proposed SQL, its execution preview,
and any earlier actor-visible evidence. They can execute additional probes
and retain or revise the proposal. All revised proposals must execute.
If review cannot produce a valid decision within the remaining budget,
the original proposal stands. The review trigger is evaluated once at
the shared fork. Reference SQL and grading results are inaccessible
during model inference.

Compare targeted and generic on the full split, with paired wins and
losses and an exact database sign-flip test. Report independent review
and the execution guard alongside them. Report corrections and regressions,
the number of first proposals that trigger review, and total and
additional model calls, executed SQL, and tokens. This benchmark does not
present pre-change and post-change database versions. It measures the
review policy on the original text-to-SQL workload.
