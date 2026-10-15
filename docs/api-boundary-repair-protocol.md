# API boundary repair with independently audited task semantics

Version 0.2, 2026-10-06, amended before any model calls. A controlled diagnostic, not a natural-error prevalence
study or an EGAB deployment result. Earlier frozen queues remain unchanged.

## Evidence needs

1. Can a task be scored without bitwise float equality or version-sensitive
   reference conventions? Read only its visible contract to construct an
   independent scalar/elementwise semantic checker. Before calls, compare a
   correct candidate with both this checker and the official DS-1000 scorer.
2. Does the candidate contain an actual executable semantic defect? Freeze a
   manually constructed incorrect candidate differing at an API boundary, and
   verify its failure on independent probes. Never choose by model outcomes.
3. Does source material address that boundary? Retain verbatim installed public
   docstring slices and source hashes. Compare targeted boundary facts with
   same-API introductory documentation, visible-task reminder, and no material.

## Tasks, states and sources

Five curated original DS-1000 tasks, repository-unused library/family keys:
310 (C-order minimum index), 487 (row min-max scaling),
21 (reverse binary category), 733 (vertical CSR stacking),
815 (non-strict row-local minima). Selection is visible-contract based and
purposefully exposes distinct API boundaries; it is not a random benchmark
sample. If an independent specification check, reference check or source quote
fails before calls, stop and record the feasibility failure; no adaptive
replacement after model generation. The initial six-task proposal stopped at
preflight: task 167's original reference uses group aggregation with np.std,
which produces population standard deviation in the installed Pandas while
the visible numeric example requires sample standard deviation. Its independent
reference check fails all four probes. This version excludes that task before
freezing or calling the model, retains the failed check, and reduces the queue
from 96 to 80 calls. No replacement task is added.

Each task has one manually correct and one manually incorrect full continuation.
Both compile and execute on the original visible scaffold. These are supplied
candidate states, not model-generated natural errors. Each state is repeated
twice independently in every arm: five tasks x two states x two draws x four arms
= 80 requests. Do not pool the repeats as independent tasks.

Arms:

- N: no optional material; common task/revision instructions still apply.
- G: same-API introductory documentation, omitting the targeted boundary.
- T: a short exact quote of the decisive visible task requirement/example.
- F: verbatim public API documentation explicitly exposing the boundary.

G/F source names and provenance are retained. Materials differ in content and
length; usage is reported. There is no pure formatting, length or authority
claim. F can reveal API implementation facts; T only reminds an already visible
requirement. A supplied correct seed may already embody the fact. The study
does not establish that the underlying model lacked the knowledge.

## Feedback and scoring

All arms for one state receive exactly the same initial continuation and public
execution record. That record contains runtime status and bounded output
type/shape/representation, without semantic pass label or evaluator expectations.
The correct/incorrect state label is host-only. No independent probe, hidden
input/output, official reference or hidden feedback enters the model payload.

Primary: every independent semantic probe passes. Integers, labels, shapes and
CSR type are checked exactly where requested; continuous values use
rtol=1e-10 and atol=1e-12, with no bitwise requirement. Independent expected
results use nested/scalar loops and Python statistics, not the chosen seed's
same library operation. Probe inputs include rectangular layouts, unequal row
ranges, unequal group sizes, column-label permutations, sparse block shapes,
plateaus and boundary positions. These are bounded semantic probes, not a proof
of universal correctness.

Task 815 uses clipped endpoints, as the public argrelextrema documentation
specifies and the audited reference implements. This convention is recorded;
the task prose does not fully specify it. Correct seed and official reference
must agree with the independent checker before calls. Original prompts remain
unchanged. Secondary: unmodified official DS-1000 tests. The semantic checker
is frozen before model calls and never adjusted to observed outputs.

## Execution and analysis

GLM-Flash at http://47.114.62.223/v1, temperature .6, max_tokens=8192,
timeout 240s, four workers, one attempt. Schedule seed 550312. Strict extraction
accepts bare continuation or one complete Python fence and preserves indentation;
length-terminated output is a failure. No retries, expanded budgets or extraction
rescues. Workers have a credential-free environment and bounded resources.

Report final semantic passes, official passes, repairs from incorrect states,
regressions from correct states, two-draw results, per-task contrasts, delivery
failures, API bodies/usage and cost. Primary F-N, F-G, F-T paired wins/losses/ties
are separated into differences between extracted programs and missing-delivery
cells. Correct-state preservation and incorrect-state repair remain separate.
No significance, natural-error repair rate, latent cognition or universal prior
law is claimed from five curated tasks. Stop after 80 recorded requests and the
frozen analysis, regardless of sign.
