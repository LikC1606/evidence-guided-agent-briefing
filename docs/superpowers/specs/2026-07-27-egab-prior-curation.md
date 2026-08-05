# EGAB Prior Curation

## Goal

Borrow the useful system ideas from SkillOS without changing EGAB into an
online memory system. EGAB still constructs one frozen, source-grounded prior
before a first-time task. DeepScientist or AutoResearch remains the executor,
and the hypothesis space remains open.

## Curator And Executor

- The Prior Compiler is the curator. It converts retained literature and
  reference-class cases into atomic predictive factor cards.
- DeepScientist and AutoResearch are frozen executors. They may use, modify, or
  reject each card while generating one hypothesis from the open space.
- Current-run outcomes never update the prior. V13/V14/V15 remain diagnostic
  adapters; EGAB-Lite full-distribution delivery is the paper mainline.

## Atomic Prior Cards

Each admitted card carries one uncertain task property, its true and false
states, scope conditions, distinguishable observables, probability, interval,
and source-cluster IDs. A property is useful only inside its
scope and only when its observable states can change the expected utility of a
proposed experiment.

The production card contains zero to three admitted properties. The compiler
returns fewer properties rather than filling a fixed quota. A property is
admissible only when its state remains unresolved at the first agent decision
and retained sources provide reference-class or generative uncertainty about
that state. Deterministic settings, explicit task facts, algebraic invariants,
and documented behavior remain queryable evidence; evidence confidence is not
reinterpreted as their probability of being true.

EGAB-Lite exposes
only source-eligible properties whose probability differs from `0.5` by at
least `0.1`; when none remain, the system abstains before agent execution. This
injection gate does not alter Uniform or Permuted experimental controls.

The frozen card is visible during the first evidence-query decision. Treatment
queries seek scope tests, counterevidence, or information that complements the
card instead of retrieving a direct restatement. Evidence-Only receives the
same source catalog without the card.

`prior_curation_audit.json` is controller-only. It binds the exact card hash and
checks:

1. atomicity: one factor, no route directive;
2. scope boundedness: explicit applicability conditions;
3. actionability: distinguishable true and false observables;
4. source traceability: independent source references satisfy the admission
   floor (semantic truth is not inferred from this structural check);
5. compactness: the complete card remains within the agent context budget.

The audit does not add text to treatment prompts and cannot select or rerank a
hypothesis.

Reference-case outcomes and their source documents are controller-only. They
compute probabilities but are excluded from the agent-visible local store.
Unrelated raw papers, repositories, and documentation remain available to all
non-Native arms. No decision bridge or operational boundary is mounted in the
EGAB-Lite context.

## Downstream Utility

`egab.prior_utilization.v1` summarizes valid post-run traces using prior-read
rate, prior-use rate, rejection rate, success conditional on prior use, factor
coverage, and factors used per proposal. These metrics are analysis outputs,
not online reward signals. Endpoint improvement remains the efficacy outcome.

## Non-Goals

- no trajectory-derived memory;
- no online insert, update, or delete operations;
- no RL curator in the main system;
- no fixed candidate set or controller reranking;
- no requirement that the executor use every available factor.

Reference: SkillOS, *Learning Skill Curation for Self-Evolving Agents*,
arXiv:2605.06614.
