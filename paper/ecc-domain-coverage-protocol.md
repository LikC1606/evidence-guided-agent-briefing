# Coverage checks on official statistics

This diagnostic asks whether a review can detect that a scalar depends on
an omitted year or occupation code and whether identifying the omission
helps the actor recover. The checks extend the earlier domain pilot on
two cases that passed its dictionary rules. The actor sees the question,
the schema documentation, and read-only SQL observations.

## Questions

- Use 12 previously unused English questions from LOCuST v0.4 at commit
  `85ca939f3eaf78b19f46717af367a8051ce2c706`. The selected question numbers
  are one-based lines in the test set. Omitting the final year changes the
  reference scalar on 8, 20, 42, 51, 163, and 210. On 91 the scalar stays
  the same. Lines 54 and 178 ask about a single year, 66 and 69 ask about
  months, and 253 asks about a quarter. Use the released fact rows, retain the
  question wording with the source-unit instruction from the prior pilot,
  and make the source dictionaries available through SQLite. Check every
  reference query in DuckDB and SQLite.
- Use six author-written ACS PUMS questions and ask for unweighted counts
  of groups defined in the 2017 occupation codebook. Four test a split in
  PUMS coverage. Codes 7950 and 6765 remain populated in 2018. Codes 4520
  and 6440 are retired. The controls use a single successor for 4610 and a
  2017 release for 7950. Provide the applicable Census mappings in a
  crosswalk table. Independently reproduce the reference counts on the
  source sample using SOC membership.

The questions are selected to exercise the two checks. The reference SQL,
gold values, cohort labels, and deliberately incomplete queries are kept
out of the actor messages and the online checker. Use the earlier LOCuST
234 and ACS Massachusetts receipts only for development replay.

## Checker

Find the latest single-row, single-column receipt from a fact query that
supports the proposed number. Consider plain scalar aggregations on one
table with a separable scope filter.

1. When the question specifies a single closed annual range, evaluate the
   period predicate on the source dictionary. The selected codes must be a
   nonempty proper subset of the annual codes in the range, and the
   dictionary must document the entire range. Replace only the period
   predicate with the complete annual scope. CBS codes for individual
   quarters and months are outside this check.
2. For a count of an explicitly named 2017 ACS occupation group, read that
   group's mapping in the visible crosswalk. If the group has multiple
   successors and the count uses a literal restriction that omits any of
   them, replace only the occupation code predicate with the full mapping.
   The eligible selection can contain successors or the old code itself.

Evaluate the revised query against the same snapshot. Send the proposal to
review if the scalar changes under the shared scoring tolerance or if the
revised query has no numeric scalar. The targeted message describes the
omitted codes without giving the recomputed value. The actor verifies a
replacement with a fact query. A continued conflict at the budget limit
withholds the answer. The check addresses the specified scope only. Its
eligibility depends on the witnessed SQL and the documented dictionary.

## Paired comparison

Qwen3-8B and Gemma-4-31B-it each run one rollout per question. Hold the
initial prompt, SQLite executor, cache, execution guard, seed, and actor
budget fixed. Use the prior pilot's initial prompt without its invitation
to abstain, as in the prompt control. `ABSTAIN` remains available and both
review messages explicitly allow it.

Compare the execution guard alone, the same guard plus generic feedback,
and the same guard plus feedback that identifies the missing evidence.
The three policies share calls, queries, and the first proposal that
triggers review. Both review policies receive the same trigger, have the
same remaining limit of 12 model-issued SQL statements and 20 calls, and
use the same checker again after the fork. Allow up to four answer
rejections. At most two read-only checker statements run per reviewed
proposal. Report their cost separately from model-issued statements and
count the shared probes once when describing the physical run.

Freeze tasks, reference files, SQLite snapshots, actor code and model
settings before model inference. Report matches to reference, wrong
submissions, actor abstentions, withheld proposals, and answers stopped at
the call limit. Count wrong and correct guard answers reaching review and
compare subsequent answers and costs. Report each cohort and model, with
descriptive paired comparisons. On the frozen snapshots, run a separate
offline diagnostic with the complete reference query and a query that
omits the final year or an occupation code. Show the same-value and
granularity controls alongside the changed scalars.
