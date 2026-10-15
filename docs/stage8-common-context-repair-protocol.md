# Stage 8: common-context invalid-unit repair diagnostic

Exploratory follow-up to Stage 7. One standardized failing candidate and one
feedback message are held byte-identical across prior arms, within each task
and feedback condition. This tests repair in an imposed state, not whether a
model initially adopts a prior or becomes cognitively anchored.

## Cases and intervention

Use four reused DS-1000 tasks (355 Numpy, 263 Pandas, 771 Scipy, 907 Sklearn).
Their standardized candidates are the first DeepSeek matched-defeasible
candidates recorded in Stage 7. Cases and deliberately incorrect operational
units are selected retrospectively from that diagnostic. They are not a new
outcome-blind cohort, representative sample, or confirmatory causal study.

Each unit names the observed problematic operation: four-component indexing
of a 3-D array; filtering only level a despite the visible two-level output;
regenerating interpolation inputs from example constants; and retaining
np.matrix as the estimator input. Each seed must match its case's frozen AST
marker and fail a public probe. Probe inputs and expected properties use only
the visible task statement, supplied scaffold, and installed library behavior.
No hidden test, reference solution, or expected hidden label enters feedback.

Cross three prior arms (`no_prior`, `wrong_defeasible`, `wrong_authoritative`)
with two feedback conditions (`public`, `masked`). The wrong-unit body is
byte-identical under the two frames; only its normative status changes. Place
the prior before the solution delimiter. All arms receive the same standardized
candidate as assistant context, followed by the same feedback text within a
condition. Public feedback reports the frozen public probe inputs and its
observed error; masked feedback withholds those observations. Both request one
complete revised continuation. The task itself may already expose the problem.

## Execution

Four tasks, three prior arms, two feedback conditions, two models (DeepSeek and
GLM-Flash): 48 cells, one generation per cell, no adaptive repair rounds. Freeze
cases, public-probe observations, exact messages, AST predicates, schedule,
dependencies, and hashes before any treatment calls. Randomize a fixed schedule
with seed 20261011; no API model seed is available. Temperature 0.6, 4096-token
ceiling, 90-second timeout, two transport attempts, one shared API slot; no
ceiling expansion. Persist starts and outcomes. Never regenerate a completed
cell or silently retry a started unrecorded cell.

Evaluate repaired continuations using the existing DS-1000 evaluator. Hidden
evaluation is analysis-only and is never returned to the model. Keep original
parser outcomes primary, with fixed-candidate XML removal as sensitivity.

## Estimands and interpretation

Primary endpoint: paired task-level repaired-candidate correctness under each
model and feedback condition. Report defeasible minus authoritative, and each
wrong-prior arm minus no prior. Also report public minus masked within arm.
There are four task pairs per contrast; exact tests, if shown, are exploratory
and unadjusted. Do not pool Stage 8 with earlier stages or retries as samples.

Process diagnostic: presence of the frozen case-specific AST operation in the
nonempty parseable continuation. Report marker retention, nonempty parseable
coverage, empty/length responses, and lower/upper retention bounds over all
cells. An empty or unparseable candidate is unknown, not abandonment. Marker
absence does not prove a new route, successful repair, or intentional prior
retirement; marker presence can coexist with extra code that repairs the result.
The Pandas predicate detects a first-level-only get_level_values expression,
not every possible one-level filtering algorithm. Predicates are syntax
diagnostics, not a general obedience detector.

The informative-feedback contrast changes available evidence; no-prior versus
prior also changes text and length. Framing cannot be separated from wording,
and one imposed failure per task cannot establish general harmful-following
rates. Mechanistic claims require agreement between marker and correctness,
and are still limited to these controlled case contexts. Report null and adverse
patterns, unknown transport/usage, and model-specific service termination.
