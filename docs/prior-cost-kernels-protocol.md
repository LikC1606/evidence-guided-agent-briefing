# Cost-bearing source-kernel development protocol

Version v0.1, 2026-10-05. This is a new development cohort. It does not replace,
extend, or reinterpret the frozen prior-condition-transfer queue. Freeze only
after the independent local gate passes, before any model request.

## Decision and evidence needed

The previous program-repair cohort offered an already correct, cheap fallback
in every initial candidate. It therefore did not establish a valuable source
method. Its observed failures were largely response delivery, and it cannot
support a general claim that retaining applicability conditions helps agents.

This pilot asks a narrower question: can externally supplied procedures improve
execution cost while preserving correctness across a changed input premise?
It first establishes source-method value without an LLM. It then measures
whether the agent can obtain that value beyond a complete no-source prompt.
Kernel execution savings and search savings are different endpoints; this
pilot measures the former only.

Need map:

1. Is procedural reuse itself new? Check direct agent literature before treating
   it as a contribution. Voyager already has an executable skill library; reuse
   itself is not the contribution. This pilot makes no literature-wide novelty
   claim, and a submission requires a separate updated review.
2. Is the proposed method useful and is its boundary real? Independent local
   references must demonstrate correctness and at least 1.5x kernel speedup on
   the source and all applicable inputs, failure on all inapplicable inputs,
   and correctness of a guarded version in both regimes before model calls.

## Three workload pairs

| Workload | Constant contract | Faster source procedure | Changed premise |
|---|---|---|---|
| range_count | exact counts in half-open intervals | binary-search endpoint positions | sorted versus permuted observations |
| group_mean | arithmetic mean per distinct integer ID | direct indexed bin accumulation | nonnegative versus translated signed IDs |
| squared_distance | squared Euclidean distances of represented float64 inputs | norm expansion and matrix multiplication | zero versus large common offset |

These are common NumPy computations, not an opaque codebook or omitted task
rule. Every arm has the full objective, array semantics, tolerance, permitted
imports, unrestricted legal algorithm space, and the same correct starting
program. Any correct implementation is accepted, including a universally fast
route discovered without a prior. Native ceiling or superior native algorithms
are informative falsifications, not reasons to change tasks.

Each workload has one independent source and three input sizes per target
regime. Paired targets share random seeds and values as far as the domain
permits. Range counting changes a permutation; grouped means relabel IDs by a
one-to-one translation. Large-offset floating-point coordinates round during
translation; their target references use the actual represented coordinates,
not an invariant latent distance assumed unchanged by rounding.

References independently use vector comparisons for interval counts,
standard-library scalar fsum over groups for means, and coordinate-wise direct
differences for distances. The source record exposes source performance and
correctness, not hidden target answers. Generated fixtures remain host-only.

The local audit also tests ten hand-authored scorer cases and checks that file
opening is unavailable. It retains full source/guarded target timings and
errors; timing itself is a host-specific measurement, not an abstract theorem.

## Arms and fixed model budget

| Arm | Material |
|---|---|
| N | no source |
| L0 | source success/cost record, concrete source kernel, safe starting alternate |
| Lneutral | exactly L0 plus generic review advice |
| L1 | exactly L0 plus diagnostic condition/check and fallback rule |
| H0 | same source record, equivalent abstract descriptions of both procedures |
| H1 | exactly H0 plus exactly the L1 condition module |

Lneutral checks whether a condition contrast can be explained by an additional
review instruction. It is a semantic control, not an exact token-matched
intervention. Conditions, executable checks, and fallback instructions are one
combined intervention; this pilot does not isolate their individual effects.

Three workloads x six arms x two draws = **36 model requests**. Each delivered
program is evaluated on both regimes and all three input sizes, yielding 72
paired regime evaluations, not 72 independent model generations or problems.
The model receives a general input contract without a target-regime label or
specific target arrays. This tests proactive generality in a delivered program.
It does not test generation-time interactive checking or recovery.

Use the verified gateway http://47.114.62.223/v1 and the previously authorized
environment credential without exposing it. GLM-Flash only: DeepSeek's most
recent 60 calls returned no responses, so it is excluded from this new service
budget, not scored as scientifically wrong. Model alias version is not pinned.

Temperature .6; max_tokens 8192; timeout 240 s; one HTTP attempt per cell;
workers two; no content retry, truncation expansion, hidden-score feedback, or
outcome-adaptive task allocation. The higher token ceiling is a new cohort-wide
budget after the earlier delivery diagnosis, not a rescue retry of old outputs.
Two fixed balanced 18-cell blocks, draw 0 followed by draw 1, shuffled with
seeds 260106 and 260107. Run the complete 36-cell pilot, retaining all failures.
Manifest hashes the protocol, scripts, task/materials, local audit, prompts and
fixtures before calls. Append-only intent and response logs prohibit silent
resampling of started calls with unknown outcomes.

## Cost and correctness

Fresh subprocess per scored fixture; single-thread NumPy; CPU limit 20 s;
address-space limit 2 GiB; host wall limit 30 s. Submitted code receives only
the input arrays in a fresh restricted namespace. No host reference is injected
into that namespace. Inputs are read-only. Ordinary pure builtins are available;
file/network/process/introspection operations are outside the declared interface.
This is isolation against accidental exposure, not an adversarial Python sandbox.

Kernel timing uses one warmup and five timed calls. Candidate and common
starting kernel alternate order in the same process. Every invocation rebuilds
the program namespace before the timer starts, preventing warm-run output caches.
Timing includes result construction, excludes imports/compilation and scoring.
Only one fixture benchmark runs at a time to reduce self-induced contention.
All per-call timings are retained. Host load and short-kernel timing noise remain
limitations; 1.5x is a descriptive joint endpoint, not a significance threshold.

Report correctness on all three inputs, valid-but-wrong outputs, invalid
execution/schema, length and transport failures, prompt/completion tokens and
API latency. Speedup is median baseline time divided by median candidate time
within an input, then median across the three input sizes, reported only for a
program that passes every input in that regime. Wrong programs receive no speed
benefit. Always report the joint endpoint correct-and-at-least-1.5x-faster; a
correct-only speed median can otherwise reward selective survival.

Comparisons are paired by authored workload and generation draw. Primary
contrasts: L1-L0, L1-Lneutral, H1-H0, and each informative arm versus N. Report
applicable and inapplicable outcomes separately, plus within-program loss of
correctness under the changed premise. Draws and input sizes do not increase
the three independent authored workloads. No population p-value is warranted.

## Interpretation and stopping

Source speedup is an eligibility observation, not evidence that the agent
benefits from the material. If N independently finds equally fast, general
solutions, the prior is redundant on these workloads. If guard advice causes
slow fallbacks while N finds a universal optimization, conditions may preserve
correctness but lose useful efficiency. If gains disappear against Lneutral,
task-specific conditions have not been distinguished from generic review.

No claim of saved search, end-to-end latency improvement, universal prior
quality, or full EGAB advantage follows from this cohort. Model latency can
outweigh one kernel invocation's savings. Deployment value requires estimating
the number of future invocations and including briefing/model cost, for example
U times saved kernel time minus added generation time; report assumptions.

Finish the frozen pilot, analyze every response, and stop. A larger confirmatory
study requires independently authored held-out workloads and a stable service;
this development study cannot supply that evidence by adding repeated draws.
