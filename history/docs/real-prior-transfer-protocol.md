# Real-task documentation transfer and revision

Version v0.1, 2026-10-05. Separate development study on unmodified DS-1000
tasks. Earlier artificial calculation/kernel cohorts remain unchanged.

## Decision and evidence standard

The question is whether task-retrieved API documentation improves real coding
outcomes beyond a sufficient task and generic review, and whether an extra
brief can damage an initially correct program. Primary endpoint is final
all-hidden-tests pass, not API avoidance. A positive claim needs matched final
task improvements; improvements restricted to missing output are delivery
effects. This is a bounded two-generation coding workflow, not a full autonomous
agent or a confirmatory multi-benchmark EGAB evaluation.

Local evidence used to choose the design: the DS-1000 runner/evaluator, prior
mechanism and indentation audits, prior cohort identity files and task metadata.
These show that the benchmark supplies executable scoring, hidden feedback can
leak task authority, old extraction can remove indentation, and earlier cohorts
must not be reused as independent families. New task selection does not inspect
old performance or tune toward known prior wins.

## Cohort and material freeze

Use /tmp/ds1000.jsonl, snapshot hash recorded. CPU libraries Numpy, Pandas,
Scipy, Sklearn. Four distinct families per library, sixteen total. Eligible
metadata perturbation types are Semantic and Difficult-Rewrite, visible prompt
length <=12000 characters, at least one closed visible code block and an
unambiguous BEGIN SOLUTION boundary. Perturbation types do not guarantee task
difficulty. Family key is (library, perturbation_origin_id), not origin ID alone.

Exclude every family represented in earlier round-2 DS-1000 raw runs and
stage2--stage8 raw runs, plus both previous frozen cohort identity files.
Read identity fields only; hash exclusion sources and retain the excluded keys.
Shuffle eligible IDs per library with seed 330117, accept the first four distinct
families whose official reference passes in the current environment. The
reference gate detects environmental incompatibility, not model difficulty.
Record every rejected ID/reason. The model never sees official reference code,
code_context, hidden tests, evaluation errors or final correctness labels.
No outcome-adaptive task replacement after model calls.

Freeze a task-independent API-name registry across the four libraries. Snapshot
installed callable/property docstrings, their API names, first 1800 characters,
package versions and source hashes. This is local library documentation, not
an external web retrieval benchmark. No dataset code or hidden answer enters
the corpus. Fixed TF-IDF (English stop words, word unigrams/bigrams) plus an
exact API-token bonus ranks same-library cards using the visible prompt only.
Top two cards form the retrieved brief. The bottom two form a same-library
low-match control, chosen and frozen before any generation. Neither ranking
guarantees usefulness or uselessness; inspect the actual selected documents.

All documentation-bearing arms share the same reminder: advice is optional,
compare applicability with the current contract, preserve legal alternatives,
and let conflicting task/public evidence override it. No authority manipulation.
Arms in revision:

- N: no external material; ordinary revision baseline.
- G: fixed generic correctness/contract review checklist, no task-specific APIs.
- R: same-library top-ranked documentation plus the shared applicability reminder.
- M: same-library bottom-ranked documentation plus exactly the same reminder.

R-M tests this retrieval policy's task fit. R-G tests documentation beyond
generic attention; R-N is total practical effect. Documentation lengths and
prompt tokens are recorded, not forcibly matched. Content, length and attention
remain bundled; no rendering or pure applicability-field claim is supported.

## Equal-state revision and public execution

First generate one N candidate per task (sixteen calls). Freeze all initial
generation payloads before calls; no material is supplied. The extracted
candidate and public execution record become the same starting state in all
four revision branches. Initial hidden score is host-only and does not affect
revision prompts, allocation or stopping. Correct and incorrect initial states
arise naturally; there are no researcher-injected errors or successful-candidate
selection. A truncated/missing initial response remains empty for every branch.

Public execution uses only the last closed code block visible in the task
prompt, followed by the submitted continuation. Compile and execute in a fresh
child; report exceptions and the type/shape/short representation of task-visible
output variables inferred from assignment placeholders. There is no hidden
expected value or semantic pass flag. Undefined public scaffold helpers yield
unavailable execution, not a fabricated failure. This interface may give less
feedback than a fully specified public test; that limitation is reported.

All four branches receive identical initial code and identical public feedback,
their frozen material and the same revision instruction. Always request one
revision even when the initial candidate passes public or hidden checks. The
final endpoint is the revised program, not an oracle-selected incumbent or
hidden-test best-of-two. Compile/execution traces are captured, not inferred
from model explanations. No history from another branch is visible.

## Budget, extraction and scoring

16 initial calls + 16 x 4 revisions = 80 GLM-Flash requests, at
http://47.114.62.223/v1. Plain Python, max_tokens=8192, temperature=.6,
timeout240s, one transport attempt, four workers, no API seed or config search.
Initial and revision schedules shuffled with seed330118. Each arm conceptually
has two generation slots; the shared initial call reduces executed total cost
but is not four independent initial draws. Per-arm amortized cost includes one
initial generation per task; physical executed costs count it only once.

Preserve complete payloads and API bodies, model identifiers, finish reasons,
usage and reasoning lengths. Append started/result records before/after each
call. No silent resampling of missing started outcomes. No content retry,
reasoning extraction, hidden feedback, token expansion or code repair.

Extraction accepts bare code or one complete Python fence without surrounding
prose; preserve body indentation exactly. Fence-marker line endings may be
removed; never strip/dedent the continuation or unwrap XML as a scoring rescue.
Length-terminated responses are operational failures even if partial code could
execute. Unit audit requires an indented function continuation to retain its
first-line whitespace and rejects multiple fences/prose/unclosed fences.

Use the repository's DS-1000 code_context/generate_test_case/exec_test scoring
definition in an isolated credential-free subprocess. Pin hash seed and numeric
threads; cap 45 CPU seconds, 90 wall seconds, 4 GiB address space, bounded
feedback and result data. Public execution has 8 CPU seconds, 12 wall seconds.
This is accidental-isolation hygiene, not adversarial sandbox security. Freeze
environment versions and scorer source hashes, and verify official references
before selecting tasks. Reference outcomes stay verifier-only.

## Analysis and stop

Report per library/task/arm and all-task final pass counts. Paired R-N, R-G,
R-M wins/losses/ties; decompose differences between two extracted nontruncated
continuations versus cells lacking that comparison. The raw delivery_valid
field denotes extraction only, not executable or correct code. These are descriptive location
counts, not mediation. Report separately initial hidden-pass -> final-fail
regressions and initial hidden-fail -> final-pass recoveries, split by initial
delivery status; a transport/truncation recovery is not repaired reasoning.
Do not drop initial-correct tasks or missing-output cells.

Report public-check availability, branch final validity/length/transport,
partial hidden-test counts, construction inputs, prompt/completion usage,
latency and observed backend names. Inspection of positive/negative cases
uses visible contracts and frozen source snippets; no change to material or
score. Sixteen repository-unseen families are not pretraining-unseen tasks or
population power. Mutable aliases and one revision draw do not establish stable
backend replication or a universal prior rule. No significance or top-venue
claim is made from the small cohort alone.

Finish the fixed 80 requests and stop. If reference gating cannot supply four
families per library, stop before API calls and disclose the feasibility failure.
Do not expand examples, add new synthetic tasks or alter the queue to manufacture
a positive result. A null or harm result is decision-relevant evidence for whether
EGAB should add this kind of documentation to a sufficient task.
