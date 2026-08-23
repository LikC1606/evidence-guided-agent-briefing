# Paper Story Lock: EGAB Optimizes Agent Efficiency

This document freezes the paper story for the adaptive method. Historical EGAB
pipelines, five-arm policy-IR studies, static Yelp experiments, and unsupported
formal extensions remain development history or diagnostic evidence. They are
not silently presented as validation of the adaptive skill.

## Method Name

**Evidence-Guided Experiment Planning**

The repository, Python package, and CLI retain `EGAB` identifiers for
compatibility. The paper and user-facing skill use
`evidence-guided-experiment-planning`.

## One-Sentence Thesis

Under the same task, agent, public-feedback channel, evaluator, seed, and
finite budget, EGAB improves autonomous-agent search efficiency by directing
attention toward unresolved decisions and by making prior influence reversible
when public feedback contradicts it, without restricting the native legal
action space.

## Stable Research Question

Under a fixed task, agent, tool interface, evaluator, public-feedback channel,
and budget, does EGAB reduce wasted search and improve useful decisions per
unit cost, and which of evidence representation, public-feedback adaptation,
and candidate routing accounts for the effect?

## Problem

Complex research agents make sequential decisions under limited measurement,
compute, and context budgets. They can waste those resources by repeating
settled tests, missing a discriminating intervention, retaining a weak route,
or continuing after a prior has been contradicted.

Existing systems commonly bundle retrieval, memory, planning, execution, and
evaluation. That makes it difficult to determine whether a change improved the
agent's search efficiency or merely changed its prompt, tools, or legal action
space.

This work studies EGAB as the interface and control layer around an otherwise
unchanged downstream research agent.

## Intervention Boundary

The adaptive intervention has three objects:

1. **Frozen evidence prior.** Before treatment execution, task-local sources are
   compiled into cards containing a claim, rival, applicability conditions,
   discriminating test, falsification conditions, uncertainty, and provenance.
2. **Agent-visible planning state.** During execution, a compact state is
   updated only from that agent's public actions and observations. It records
   support, contradiction, diminishing value, backoff, and candidate branches.
3. **Verifier-side ledger.** A separate arm-invariant replay ledger maps raw
   traces to process metrics. It may contain evaluator annotations that never
   enter the agent-visible state.

Evidence content stays frozen. Runtime adaptation changes attention, influence,
and suggested next tests, not source claims or provenance. The intervention
does not define a hidden answer, candidate list, equation menu, evaluator,
execution engine, or action filter.

For every history $h_t$:

```text
legal_actions_adaptive(h_t) = legal_actions_native(h_t)
```

A contradicted or retired route stops receiving positive recommendation weight;
it does not become illegal. The skill must retain an outside-prior option and
back off when evidence is inapplicable, contradicted, exhausted, or harmful.

## Runtime Logic

The agent begins with a bounded evidence influence. The influence decays as
valid task-local observations accumulate, rises only at cold start or a
predeclared stagnation event, and becomes zero for a contradicted card until
materially new public evidence appears.

The skill maintains a candidate portfolio instead of one active trajectory.
The portfolio preserves the baseline, incumbent, evidence-guided candidates,
and outside-prior candidates when they exist. Diagnostic rounds isolate useful
changes; an explicit composition phase may combine retained changes before
finalization.

The method recommends. The downstream agent remains responsible for choosing,
implementing, and executing legal experiments.

## Primary Experimental Design

Use four matched arms:

| Arm | Agent-visible intervention | Causal role |
| --- | --- | --- |
| `NATIVE` | Original task and public feedback | Native reference |
| `EVIDENCE_PROSE` | Frozen evidence-equivalent prose | Evidence-content effect |
| `STATIC_CARDS` | The same evidence as falsifiable cards | Representation-structure effect |
| `ADAPTIVE_PRIOR` | The same cards plus public-feedback state, decay, backoff, and portfolio | Runtime-adaptation effect |

The primary new comparison is `ADAPTIVE_PRIOR` versus `STATIC_CARDS`. Secondary
comparisons identify structure (`STATIC_CARDS` versus `EVIDENCE_PROSE`), content
(`EVIDENCE_PROSE` versus `NATIVE`), and total effect (`ADAPTIVE_PRIOR` versus
`NATIVE`).

All arms receive the same task files, model, tools, public feedback, generic
history/incumbent scaffold, evaluator, launcher, candidate-retention
affordances, budget, and exclusion rules. The adaptive arm alone receives
card-indexed state. Evidence fingerprints remain equal across evidence arms.

## Evaluation Logic

The primary outcome is the benchmark-native endpoint. For sequential search,
also report best-at-budget, attainable AUC-over-budget, cost/time-to-best, and
valid-candidate count.

Primary mechanism measures are:

- prior-induced policy or first-action change;
- valid discriminating-test yield;
- contradiction-to-pivot latency;
- post-contradiction repetition;
- outside-prior exploration and candidate-portfolio diversity;
- incumbent retention and composition success;
- invalid actions, finalization, cost, and artifact leakage.

DRIY is secondary until it demonstrates incremental construct validity and
predictive value beyond benchmark-native progress metrics. Do not infer
mediation from metric ordering alone.

Pair runs by task and seed. Treat task, not repeated trajectories from one
task, as the main inferential unit. Keep incomplete, contaminated, unmatched,
and post-hoc runs in an exclusion table. Do not average incompatible raw
endpoint units across tasks; use task-local direction, thresholds, normalized
effects, or task-blocked signs as preregistered.

## Benchmark Role

Use benchmarks that require sequential hypothesis testing and allow public
feedback before final evaluation:

1. DiscoveryWorld for controlled discovery, task-relevant actions, and
   explanatory knowledge.
2. MLAgentBench for iterative ML experimentation and negative-transfer stress
   tests.
3. Selected ScienceAgentBench tasks for cross-domain scientific-code
   generalization when a valid multi-round wrapper exists.
4. MLE-bench or RE-Bench for later expensive external validity.

Yelp Review Full remains a low-cost mechanism-development task. Its three-round
static-card results do not validate the adaptive state, decay, backoff, or
portfolio components.

## Current Evidence

The frozen Yelp v3 study compared `NATIVE`, evidence-equivalent prose, and
static structured cards. Structured cards beat prose by `+0.006633` absolute
accuracy (`5/1/0`) but trailed native by `-0.005033` (`2/4`). Structured runs
also repeated contradicted routes because the agent could not see verifier card
state.

This evidence supports two limited statements:

- falsifiable structure can change how evidence is converted into valid
  candidates relative to long prose;
- static structure can anchor search and lose useful native composition.

It motivates, but does not test, the adaptive method.

The MLAgentBench-derived vectorization pack now validates implementation
mechanics for the four-arm design: standardized public correctness and paired
timing feedback, checker-bound pre-outcome thresholds, matched prior/prose/native
resources, adaptive state transitions, verifier-only hash chaining, and
finalization. The completed smoke uses the unchanged baseline and no research
model; it is neither endpoint evidence nor evidence that `ADAPTIVE_PRIOR`
outperforms any control. Model-backed, multi-task adaptive efficacy remains the
next empirical stage.

## Contributions

1. A provenance-bound card interface connecting scientific claims, rivals,
   applicability, discriminating tests, falsification, and transfer limits.
2. A bounded, decaying, and reversible runtime prior derived only from the
   treatment agent's public observations while preserving native legal actions.
3. A candidate-portfolio protocol that separates diagnosis, outside-prior
   exploration, composition, and finalization.
4. A causal evaluation design separating evidence content, representation
   structure, runtime adaptation, and total endpoint effect.

Evidence-grounded retrieval, structured cards, reflection memory, falsification,
tree search, and controlled experimentation are related-work components, not
standalone novelty claims.

## Claims To Avoid

- The skill always improves the final score.
- A prior cannot cause irreversible finite-budget harm.
- Retired routes are removed from the legal action space.
- The language agent exactly implements a probabilistic mixture policy.
- Bayesian-optimization convergence or regret guarantees transfer to language
  agents.
- One noisy score decrease statistically falsifies a claim.
- DRIY mediates endpoint improvement without a separate identification design.
- Static Yelp results validate the adaptive skill.
- Proxy/model review is independent human validation.
- One benchmark or repeated runs on one task establish generalization.

## Abstract Guardrails

The abstract should:

- describe a reversible prior interface for complex research agents;
- distinguish frozen evidence from adaptive public-feedback state;
- state legal-action preservation and outside-prior backoff;
- name the four matched arms and the primary adaptation comparison;
- report endpoint and mechanism metrics separately;
- describe static Yelp evidence as motivation only unless adaptive multi-task
  results are available.

The abstract should not describe the legacy policy-IR pipeline, unsupported
theoretical guarantees, or the static three-arm study as the final method.

## Paper Verdict Template

> Evidence-Guided Experiment Planning studies how external scientific priors
> can safely intervene in complex research agents. Its contribution is a
> provenance-bound, falsifiable, and reversible prior interface plus a matched
> design that isolates evidence, representation, adaptation, and total endpoint
> effects. Whether the interface improves research outcomes remains an empirical
> multi-task question.
