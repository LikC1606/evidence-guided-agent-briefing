# Paper Story Lock

This document freezes the simplified paper story. The older EGAB pipeline,
DeepScientist task-family plans, five-arm protocol, and formal-theory appendix
are implementation history or future extensions, not the main contribution of
this paper.

## Method Name

**Evidence-Guided Experiment Planning**

The repository and CLI retain `EGAB` as a compatibility identifier. Do not use
the former release suffix in the paper, skill metadata, or result labels.

## One-Sentence Thesis

Evidence-Guided Experiment Planning turns source-grounded scientific insight
into a falsifiable soft prior that helps an open-ended research agent allocate a
finite experimental budget without restricting its legal hypothesis space.

## Stable Research Question

Under a fixed task contract, model, tool interface, and measurement budget, does
adding a compact source-grounded prior change the agent's measurement choices in
a more informative direction than the native agent, and does that process
change sometimes improve task-native recovery?

## Problem

Scientific agents repeatedly choose experiments under limited budget. Papers and
researcher knowledge can suggest which factors, controls, and rival mechanisms
are worth testing, but a generic literature summary does not tell an agent how
to spend the next measurement. Existing agent studies also tend to bundle task
context, retrieval, memory, and human guidance with the downstream agent.

## Method

The intervention is a frozen task-local document, normally `AGENTS.md`. It is
constructed from source-grounded cards. Each card states:

- a task-local role;
- a falsifiable claim;
- a competing explanation;
- the cheapest matched test;
- a falsification condition;
- a qualitative transfer strength.

The runtime protocol requires the agent to read the task contract and feedback
before every decision, preserve reference conditions when feasible, allocate
task-declared coverage and challenge reserves, test card-named interactions
before unrelated all-pairs designs, and finalize when the budget is exhausted.
It does not impose a domain-specific activity or shape floor; if the budget
cannot identify a shape, the ledger records that limitation. Feedback overrides
the prior.

The card-indexed ledger is verifier-side and is derived from raw traces with a
common frozen mapping. It is not mounted into `NATIVE` or `FREE_TEXT`; otherwise
the control arms would receive the treatment ontology.

The document does not define an equation, candidate list, mechanism menu,
controller, or hidden answer. It changes the starting information state only.

## Primary Experimental Contrast

| Arm | Visible intervention |
|---|---|
| `NATIVE` | Original task package and agent instructions. |
| `FREE_TEXT` | Same retained evidence as an evidence-equivalent prose document. |
| `STRUCTURED_PRIOR` | Same retained evidence rendered as frozen falsifiable cards. |

The primary comparison is `STRUCTURED_PRIOR` versus `FREE_TEXT`; `NATIVE` is a
secondary total-effect baseline. The earlier `NO_BRIEF`, `FREE_TEXT_BRIEF`,
`SEARCH_ONLY`, and `VERIFIED_POLICY_BRIEF` arms remain compatibility or
diagnostic surfaces, not additional interventions in this paper.

## Evaluation Logic

The primary endpoint is the benchmark-native scientific result, such as exact
structure recovery or RMSLE. The primary mechanism evidence is information
allocation:

`DRIY@h = weighted resolved claim/rival distinctions through h / measured cost through h`.

Count a distinction only after a valid matched contrast (or pre-registered
equivalent discriminating test) changes a card state with an evidence
reference. Report DRIY at the first half of the fixed budget as the primary
process estimand, then report coverage, redundancy, contradiction-to-pivot
latency, challenge coverage, finalization, endpoint, and audit metrics
separately.

- key-factor coverage;
- successful matched contrasts;
- card-triggered interaction coverage;
- redundant or non-discriminating measurements;
- continued use of a contradicted route;
- finalization and uncertainty-ledger compliance.

Report endpoint, process, and audit evidence in separate tables. Pair runs by
task and seed. Keep incomplete, contaminated, unmatched, and post-hoc runs in
an exclusion table rather than silently dropping them.
Endpoint values remain in their benchmark-native units. Compare arms within
each task and use equal-task signs against frozen task-local practical/harm
thresholds; do not average heterogeneous raw scores. The final gate must label
the claim `process_only` unless the frozen endpoint analysis is supported.

## Current Demonstration

The current example is ActiveSciBench-Chem with a maximum of 12 measurements
(`4+4+4`, then finalization). The v8c ten-trial result is directional but not
confirmatory (`p=0.6499`). v9 and v10 are one-pair mechanism-development
probes. These artifacts motivate a confirmatory matched evaluation; they do not
establish universal endpoint improvement.

## Contributions

1. A compact source-grounded card format that links a scientific claim to its
   rival and cheapest discriminating experiment.
2. A document-only runtime protocol that keeps the downstream agent's legal
   hypothesis and action spaces open.
3. A matched evaluation framework that measures information allocation and
   endpoint quality separately.
4. An auditable development package that reports positive, negative, and
   unresolved evidence without promoting exploratory runs to causal claims.

## Claims To Avoid

- The prior always improves final score.
- Literature evidence alone proves a scientific mechanism.
- The skill is a controller or a fixed equation library.
- One benchmark or one pair establishes generalization.
- A model-edited document is independent human validation.
- Current treatment outcomes can be used to rewrite the treatment prior.
- The method has completed direct DeepScientist task-family validation.

## Abstract Guardrails

The abstract should:

- name the document-only soft prior;
- define the card fields and free-route boundary;
- state the fixed-budget matched comparison;
- report information-allocation metrics separately from endpoint metrics;
- label v8c-v10 as development evidence;
- state that endpoint effects remain conditional and heterogeneous.

The abstract should not describe the old five-arm policy-IR protocol as the
main experiment or list unmeasured theoretical guarantees.

## Paper Verdict Template

> Evidence-Guided Experiment Planning provides a source-grounded, falsifiable
> soft prior for open-ended scientific agents. The current artifacts show a
> plausible information-allocation mechanism, while replicated matched runs
> are still required before making endpoint or cross-task claims.
