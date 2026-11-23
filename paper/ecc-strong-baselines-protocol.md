# Independent review of stored value changes

This follow-up compares stronger alternatives to the execution guard and the
ECC-triggered reviewers. It uses every original guard history from the
[scale study](ecc-retry-control-protocol.md) and
[code remapping study](ecc-code-remapping-protocol.md). Both models and both
database versions are included, for 232 paired histories. The original
generic versus targeted comparison keeps its primary analysis. The follow-up
was designed after those results were known.

## Independent probe review

Replay the guard's exact actor messages and SQL observations through its
first accepted scalar. Give the same model a fixed review instruction and
the remaining portion of the original budget. The reviewer can keep the
scalar, inspect the live database and recompute it, or explicitly abstain
when the evidence cannot resolve a material discrepancy. It receives the
same historical schema, cached metadata, and live SQLite interface as the
original actor. Neither ECC decisions and feedback nor gold answers and
condition labels enter its context. The reviewer sees every proposal that
reaches submission and has a call remaining. If the review runs out of
calls without a terminal action, retain the original scalar. The original
execution guard still checks revised proposals under the same limits.

The fixed instruction and runner are archived before any scored review.
Use the original model weights, backend, sampling settings, and full
episode caps of 12 executed SQL queries, 20 model calls, 4,096 completion
tokens per call, and four guard rejections. Replayed requests consume the
same budget as the originals. Report full episode costs by policy and
the extra cost over the shared prefix. Cached SQL does not count as
an executed query.

## Metadata rewrite

The deterministic comparator uses the same proposal, cached schema and
historical dictionary, and live SQLite interface. For amounts, it looks for
a unit sibling and checks the relationship between values before rewriting
the supporting SQL. For categories, it looks up historical category labels
in the live dictionary and substitutes a uniquely identified current code.
A rewrite requires a matching supporting SQL receipt and sufficient
remaining query budget. If the available evidence is insufficient for a
supported rewrite, keep the proposal. Its implementation documents the
supported SQL shapes and counts all additional queries, including a probe
that leaves the proposal unchanged. It makes no model calls.

Both baselines are post-proposal comparisons. The probe reviewer borrows
independent SQL review from SQLFixAgent and live data confirmation from
APEX-SQL. The metadata rewrite uses the documented schema and dictionary
conventions of these studies.

## Analysis

Use the original typed scalar scorer. For each database version and model,
report correct, wrong, and withheld answers, wrong proposals corrected,
correct proposals made incorrect or withheld, unchanged proposals, and
model and executed SQL costs. Also report paired accuracy differences
against targeted review with database-level sign flips within each study
and condition. Treat these follow-up comparisons as descriptive and keep
the two kinds of change separate. A higher score at higher realized cost
does not imply an advantage at the same realized cost.
