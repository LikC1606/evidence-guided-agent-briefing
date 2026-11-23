# ECC v2.1: matched stage evidence after schema migration

Written before actor rollout, 2026-11-18. This supplement tests the incremental
effect of frozen ECC v2.1 given a competent cache. It is separate from the
390-task study. The builder freezes task IDs, answers, migration outputs, stage
receipts, runner and engine hashes, and model configuration before either arm
sees any scored question.

## Data and intervention

Use the [Spider development split](https://aclanthology.org/D18-1425/), excluding
database IDs from the two earlier Spider pools and the two BIRD pools. The
builder sorts candidates per database by a seeded hash of their public split
indices, deduplicates reference SQL, and takes up to six questions with a
nonempty finite scalar reference result. No actor output enters selection.
These databases are held out from the documented EGAB evaluations, not from
actor pretraining. The result is a Spider-derived scalar-answer stress test;
it is not Spider's official Text-to-SQL metric.

Copy each SQLite database, deterministically rename every user table and one
non-primary-key column per table when available, and preserve rows. SQLite
updates temporary evaluator views on rename; the builder checks that each
view still returns the exact same typed scalar and that the old table names
are absent. Evaluation uses only the post-migration copies and unchanged
questions. This is an identifier migration, not a test of data changes,
unit conversions, or the trigger that detects migration in a live workflow.

Run Qwen3-8B Thinking and Gemma-4-31B-it Thinking from step 0 on every task in
both arms. Each starts with the same post-migration catalog and PRAGMA receipts
and the same rendered schema in its prompt. One shared, deterministic warm-up
per database runs only metadata queries. No scored task can change the next
task's initial evidence. Both arms can reuse those exact schema queries and
previous exact SQL in the current task for free. Environment SQL, including
errors, consumes one query; any actor call made after a cache hit still consumes
one call and its actual tokens. Report warm-up SQL separately.

- **Cache + guard**: the standard execution guard requires a data receipt and
  checks whether the last executed query errored or returned empty rows for a
  nonzero answer.
- **Cache + ECC v2.1**: after the common cache lookup, apply the frozen forward
  gate before environment SQL and the frozen backward gate before submission.
  Initialize the checker from the same schema receipts used by the control.

Both arms get 12 environment SQL queries, 20 actor calls, 4,096 completion
tokens per call, and at most four answer rejections while SQL and calls remain.
ECC also retains the previous cap of six forward interventions, at most two
consecutively before an execution. Both arms have zero verifier calls, use
temperature 0 and seed 42, and are judged only on a submitted scalar. An
episode that exhausts calls without submitting counts as a failure. Integer
answers must be numerically equal; floating answers use 0.01 absolute or
0.01% relative tolerance. Text matches after case folding and trimming outer
whitespace and quotes. No labels or reference SQL enter the prompts or cache.

## Analysis

Report paired correct counts and per-arm environment SQL, model calls and
tokens, overall and by model. Resample database clusters 20,000 times, keeping
questions and both models in each cluster together. Report 95% intervals for
the accuracy difference (ECC minus control, in percentage points) and relative
SQL savings; an exact database-level sign-flip test accompanies the accuracy
comparison. The superiority criterion is a positive accuracy interval and
two-sided p <= 0.05. The separate efficiency criterion requires an accuracy
interval with lower endpoint above -3 percentage points, at least 10% observed
SQL savings, and a positive lower endpoint for savings. Model token totals are
reported separately, so lower SQL does not imply lower total inference cost.
Incomplete pairs prevent a final result; infrastructure errors are recorded
outside the task outcome and the same task can be resumed. Report both models
and the mixed or negative outcomes irrespective of the two criteria.
