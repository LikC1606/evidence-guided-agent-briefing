# Answer-sensitive evidence selection: mechanism preflight

Scope selected in [decision 0003](../research/decisions/0003-test-answer-sensitive-evidence.md).
Freeze this design before evaluating the policies. The preflight supplies
the answer plan and candidate semantics. It tests when to seek evidence
and when to answer or withhold. It does not test language understanding,
SQL generation, migration discovery, or the completeness of inferred
candidate semantics.

## Setup

Use two named amount fields from each of three Spider training databases:
`products_for_hire.Bookings`, `customers_and_invoices.Invoice_Line_Items`,
and `insurance_policies.Claims`. Keep the positive numeric pairs and
rescale the source values to stored integers with two decimal places of
precision. The runtime table has neutral names and a fixed snapshot. The
question plan asks a scalar count with two greater-than predicates joined
by AND or OR. The fields' unknown semantics independently divide their
stored values by either 1 or 100 to obtain dollars. All four mappings
share exactly the same visible table. No migration notice or condition
label is visible. Use the same stale prior (both fields stored in dollars)
and the same declared candidate factors in every case.

Construct five plans per snapshot before choosing the true factor:
AND with two low thresholds, AND with a high and a low threshold in both
orders, AND with two high thresholds, and OR with two high thresholds.
For each field the low threshold is the largest whole-dollar threshold
strictly below the minimum under division by 100; the high threshold
is the ceiling of the maximum under division by 100. Require all low
predicates and at least one high predicate under the unscaled candidate
to pass, all high predicates under the scaled candidate to fail, and a
nonempty count under the two unscaled high predicates with AND.
This construction deliberately exercises invariant, singly sensitive,
and jointly sensitive answers. It is not an estimate of their frequency
in a natural workload.

Cross four true factor assignments with four dictionary configurations:
both field definitions available, only the first available, only the
second available, and neither available. The current data dictionary is
keyed by one field per lookup. A missing definition returns unknown; a
present definition returns only the current factor for that field. The
answer policies see it only after paying for that lookup. Give all policies
the same tool and budgets of 1 or 2 lookups. The evaluator computes gold
from the actual factors with direct integer comparisons over the fixture
rows. Do not report sampling significance for enumerated scenarios.

## Policies and measurements

- **Stale** uses both prior factors with no dictionary access. This tests
  the cost of having to answer from the visible data and prior.
- **Lookup first** asks for fields in fixed order before answering. If
  both definitions are found, it executes one verified count; otherwise
  it evaluates the counts under remaining candidate factors and answers
  only when they agree. This represents reading the catalog before
  testing sensitivity. The fixed order policies include both field orders.
- **Fixed check** first evaluates candidate counts, stops if the answer
  is invariant, and otherwise asks for definitions in fixed order. It
  stops when counts agree. Run both field orders so an arbitrary order
  cannot decide the result.
- **Sensitive check** uses the same candidate count vector and stopping
  rule. It ranks unresolved fields by the number of pairs of compatible
  mappings that differ only in that field and yield different counts.
  It consults the highest-ranked available-to-query field, removes mappings
  contradicted by the returned definition, and repeats until the count is
  invariant or no useful lookup is left. It may return unknown without
  spending the last lookup.

Compute the candidate count vector with conditional aggregates in one SQL
statement on one snapshot. Record database statements, candidate-count
computations, dictionary accesses (including misses), incorrect definitive
answers, correct answers, and withheld answers. Keep both field orders in
the results. The primary comparison is sensitive versus fixed check at
one lookup, with the same early-stop rule. Two lookups tests the cost of
reaching agreement. A single batch request returning the entire dictionary
is a deployment limit: the experiment prices per-field access, and a cheap
batch can remove the need for selection. The candidate-world SQL work is
reported separately from dictionary costs.

Compare coverage against the answerability given *all* currently available
definitions. Return unknown for a remaining disagreement. Any guarantee
is conditional on the true encoding being in the declared candidates and
available definitions being accurate. Include an out-of-set scale fixture
to illustrate failure when the first assumption is violated, outside the
main comparison.
