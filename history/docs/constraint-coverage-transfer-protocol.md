# Constraint-coverage prior transfer

Version 0.1, 2026-10-05. This is a new development cohort; the previous
real-task documentation queue remains immutable.

## Question

Does a prior help because it supplies missing library knowledge, because it
selects and restates constraints already visible in the task, or only when both
are present? The endpoint is the final hidden-test result of the actual revision
from one shared initial candidate and one shared public execution record.

## Cohort

Use `/tmp/ds1000.jsonl`, excluding every library/family key in all previous
DS-1000 cohorts and the previous real-task queue. Select four new families each
from NumPy, Pandas and SciPy. Sklearn is omitted because the previous exclusion
set leaves too few fresh families. Eligible tasks are Semantic or
Difficult-Rewrite, have a visible solution boundary and a closed scaffold, and
pass the current-environment reference gate. A seeded shuffle chooses the first
four distinct families per library. The reference is never used to write a
material card or a model message.

## Materials

The API registry is fixed before selection and contains task-independent public
API names. Snapshot the installed docstring for each name, retaining at most
2000 characters plus a fixed omission marker, package versions and hashes.
For long docstrings with a Returns section, retain 1400 summary/parameter
characters and at most 600 Returns-section characters. This task-independent
rule preserves return semantics without inserting a task-specific solution.
Rank same-library cards against the
visible prompt with fixed TF-IDF and an exact final-name token bonus. The API arm
receives the top two cards plus an applicability reminder.

The constraint card is generated mechanically from the visible prompt only. It
quotes high-signal paragraphs containing terms such as `want`, `should`,
`output`, `shape`, `order`, `equal`, `remove`, `insert`, `return`, or `must`, and
the final visible scaffold. It adds no inferred solution, hidden test, expected
value, reference code or evaluator detail. The card is a compressed reminder of
the task contract, not new task information.

Arms are:

- `N`: no external material;
- `A`: top-two API documentation;
- `C`: quoted visible-contract card;
- `B`: API documentation plus the same visible-contract card.

The cards are frozen before model calls. Their lengths and source hashes are
reported. Content, length and attention remain bundled; this cohort does not
identify a pure memory or attention mechanism.

## Shared-state revision

Generate two independent no-material initial candidates for each task. The two
draws are repeated states on the same twelve tasks, not twenty-four independent
tasks. Each candidate has its own four revision branches. Run the visible
scaffold and report only compile/execution status, exceptions and bounded output
type/shape/representation. The same candidate and public record are supplied to
all four revisions. Every branch receives exactly one revision, including an
initial hidden-pass candidate. No hidden result enters a prompt, allocation or
stopping decision. Final scoring uses the actual branch revision.

Use the repository DS-1000 evaluator in a credential-free subprocess. Preserve
indentation and accept only a bare continuation or one complete Python fence.
Length-terminated and malformed responses remain delivery failures. Pin hash
seed and numeric threads; use one GLM-Flash request per cell at the fixed
WestlakeHPC endpoint, with no content retry or model/configuration search.
Use temperature .6, max_tokens 8192, timeout 240 seconds and four workers.
Selection seed 440201 and schedule seed 440202 are frozen. Total requests are
24 initial generations plus 96 revisions, 120 physical calls. Costs count the
shared initial requests once physically and once per conceptual arm.

## Analysis

Report final passes, initial-failure recoveries, initial-correct regressions,
delivery status and paired wins/losses/ties. The primary contrasts are `C-N`
(visible-contract reminder), `A-N` (API documentation), `B-C` (API addition
after contract reminder) and `B-A` (contract addition after API material).
Separate differences between two complete extracted continuations from cells
where one branch is truncated or malformed. `delivery_valid` means extraction
only and never implies executable or correct code.

This is a bounded single-model development study. It cannot establish a general
prior law, pretraining novelty, population significance or full EGAB efficacy.
A null result is useful: it rejects default insertion of the tested material
under this task and budget. A positive result would motivate a larger
pre-registered study with independent task families and matched token budgets.
