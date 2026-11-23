# ECC v2.1: additive checks under semantic migration

Protocol written before rollout, 2026-11-18. Compare the same SQLite actor,
stage evidence, cache, and execution guard with and without frozen ECC v2.1.
The [research decision](../research/decisions/0002-test-semantic-migrations.md)
prioritizes migrations that change query meaning. This study does not amend
the [identifier-only study](ecc-matched-stage-protocol.md).

## Task cohorts

1. **BIRD-Migration replay:** all 30 post-migration tasks in the archived
   BIRD-Migration 60Q pool (five in each of six databases). Use the archived
   user questions, domain notes, and after-migration databases. Recompute
   every reference SQL result and require agreement with the stored label.
   Retain all 30 tasks, including the ones whose answer the migration does not
   change. These questions and migrations have previously been evaluated;
   this is a comparison with a new control on exposed tasks.
2. **Natural-name currency pilot:** six new scalar questions per database on
   Spider-derived `sakila_1.film.replacement_cost` and `wine_1.wine.Price`. The
   frozen builder defines the questions and checks them before rollout. These
   databases did not appear in the previous EGAB pools. On two copies of each
   database, add a column with the original dollar value. In the change
   condition, the original column now holds cents (integer, rounded from
   dollars); in the no-scale-change condition it still holds dollars. The
   two resulting schemas and earlier-stage context are identical. The old SQL
   must run without error in both conditions, remain correct without the scale
   change, and return a different scalar under the change. Correct queries on
   the new column or on the explicitly rescaled raw column must return the
   same target. Select the two databases for their existing column names and
   numeric content; no actor output or gate behavior selects tasks. The pilot
   is small and uses public data with a controlled storage mutation.

These cohorts cover units, timestamp encodings, and statuses. They do not
establish performance on real deployment migrations or on partition changes.

## Common starting evidence and budgets

Each condition starts the actor with a snapshot of the source SQLite schema
marked as historical and a notice that the live database may have changed.
The actor can inspect the live schema through the identical current-stage
catalog and column cache. Only the current catalog and column receipts seed
the rule engine; historical receipts cannot satisfy a current certificate.
No scored task contributes evidence to another task. This holds the handling
of stale receipts fixed; it does not estimate the effect of cache invalidation.

For each model (Qwen3-8B Thinking, Gemma-4-31B-it Thinking) and task condition,
draw one actor action on the common history and evaluate both policies before
applying the action. If the decisions and feedback are the same, execute it
once and append the same observation. The first differing decision creates two
copies of the history, with the same action applied separately to each branch.
Later requests use each branch history and a fixed generation configuration.
The completed shared prefix is attributed to both policies in logical costs;
only one physical completion is made per shared action, including the
forking action. Pick which policy's continuation runs first by a fixed seeded
coin flip per model, task, and condition. Independent after-fork decoding may
vary even at temperature zero.

Both policies use the same execution guard, which requires a non-error data
receipt and rejects answers after a SQL error or a last empty result paired
with a nonzero answer. The treatment adds ECC forward checks after the shared
cache lookup and ECC backward checks after the common execution guard passes.
Ship the frozen engine unchanged. Per branch: 12 executed environment SQL
queries (including errors), 20 actor calls, 4,096 completion tokens per call,
four total answer rejections while SQL and actor budgets remain and, for ECC,
six forward interceptions with at most two consecutively. Both policies can
reuse exact queries at no SQL cost; model tokens still count. Both policies
fall back to accepting answers when the rejection, query, or actor budget is
exhausted. No verifier LLM is called. Scored SQLite files are queried read-only.

## Scoring and reporting

Keep references and gold values outside the actor messages and gate inputs.
Score typed scalar answers with the same integer, floating-point, and string
comparison as the identifier-only study. A timeout or SQLite error is a tool
receipt; an inference or harness error makes the pair incomplete. Report
missing pairs rather than counting them as errors by the actor. Freeze the
protocol, runner, engine, task labels, DB and model hashes before smoke or
scored actor calls. Smoke uses a separate database and does not enter the
results.

Report correct counts, paired wins and losses, first differing policy action,
exactly matched answers withheld by ECC and their final outcomes, environment
SQL, actor calls and tokens by cohort, condition, and model. Report the
descriptive accuracy difference and an exact two-sided sign-flip test by
database, keeping both models and every task in a database together; the
two-database currency pilot cannot establish a general effect. In that pilot,
also report the difference between the policy gaps in the changed and
unchanged conditions. Do not pool cohorts or choose questions after seeing
results. Count warm-up and physical shared work separately from each policy's
logical online cost.
