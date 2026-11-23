# Held-out ACS occupation splits

In the earlier domain trial, an actor compared `OCCP` to a scalar
subquery returning several crosswalk codes. SQLite used the first row of
that result. On the development case, targeted feedback led the actor to
use membership in the full set. This study tests the same correction on
new occupation groups and measures the performance of returning the
recomputed count directly.

Use ACS PUMS person records and the official [Census classification crosswalks](https://www.census.gov/data/tables/time-series/demo/industry-occupation/acs-tp78.html).
Select at least four unused 2017 occupation groups whose members are
fully represented by a documented set of 2018 codes. Use only groups
whose successors contain no additional occupations from other old groups.
Verify the counts with the relevant SOC components in the original
sample. Include a single successor, a same-edition group, and an unchanged
count under a multi-code mapping when the samples support one. The
last control may repeat an occupation group in another state. The question
names the 2017 group without announcing a migration. The actor sees the same
SQL schema as in the previous ACS trial. Actor messages contain the
question, schema documentation, and SQL observations.

Use the prior coverage reviewer with the scalar-subquery check developed
on ACS 4520. It recognizes a direct `COUNT(*)` from `people` with equality
between `OCCP` and a single projection of `new_code` from
`occupation_crosswalk` for the requested old code. It looks up the documented
codes and compares the result of using membership. A trigger requires
multiple successors and a changed count. The two review messages see the
same proposal and checker output. Generic feedback requests another check.
Targeted feedback explains how SQLite treats a scalar subquery and names
the successor codes. Both allow abstention and withhold a flagged answer
when the remaining budget is exhausted. Use the execution guard, actor
prompt, caps, decoding settings and cached metadata from the previous round.

Evaluate Qwen3-8B and Gemma-4-31B-it under two protocols.

1. Start both models from the question and schema, with one shared first
   trajectory across policies. Report the naturally occurring errors and
   review triggers for each model.
2. For each new case where using equality changes the count, use the same
   frozen faulty SQL and its actual SQLite receipt as a two-action prefix.
   Both models start their continuations from the same SQL and proposed
   count. Keep the remaining query and call budget equal across continuations.
   The prefix consumes one SQL statement and two controller calls in each
   arm. It makes no model requests. This comparison measures recovery
   conditional on the specified error. The offline SQL checks include all
   controls, including the query using membership on every snapshot.

For each protocol, score a direct rewrite from the saved checker receipt.
When the checker reports a changed scalar, submit the recomputed result
as the answer. On all other cases, keep the execution guard outcome.
This comparison issues no model calls after the proposal. Charge the
checker statements used at the proposal and report the actor and checker
costs separately. The comparator includes both coverage rules, so the
scoring records whether a natural rewrite came from a literal filter or
the scalar-subquery check.

Freeze code, input databases, questions, references and controlled prefixes
before requesting model continuations. Report accuracy, wrong submissions,
withheld answers, review coverage, checker SQL, actor SQL, model calls and
tokens. Use descriptive paired scores on the selected cases. The study
estimates neither the frequency of these errors in ACS question answering
nor how a reviewer would infer an undocumented mapping.
