# Skill, Paper, Method, and Experiment Design

## Document Purpose

This document is the canonical, paper-facing explanation of Evidence-Guided
Experiment Planning. It connects four surfaces that must remain consistent:

1. the user-facing Codex skill;
2. the implemented artifact and runtime protocol;
3. the paper's scientific claim;
4. the experiments needed to support that claim.

The repository and CLI retain the historical `EGAB` identifiers for backward
compatibility. The method and skill are named **Evidence-Guided Experiment
Planning**.

## 1. Research Objective

### 1.1 Target setting

The target is a complex scientific agent that must choose, implement, and
evaluate experiments under a finite budget. Typical actions include changing
code, selecting a measurement, testing a scientific mechanism, tuning a model,
running an ablation, or deciding to finalize. The agent receives public,
task-local feedback between actions, but the final endpoint remains sealed.

Such agents face two recurring problems:

- the first useful experiment is expensive to discover from scratch;
- a static literature summary can remain influential after task-local evidence
  has shown that its advice is irrelevant or harmful.

The method therefore asks whether external scientific knowledge can improve
search without replacing the research agent's own reasoning, restricting its
legal action space, or leaking the benchmark answer.

### 1.2 Stable research question

Under a fixed task, agent, tool interface, evaluator, public-feedback channel,
and budget, how do the following interventions separately affect experimental
choices and the task-native endpoint?

- evidence content;
- falsifiable evidence representation;
- adaptation of evidence influence from public feedback.

### 1.3 Paper thesis

Evidence-Guided Experiment Planning provides a provenance-bound, falsifiable,
and reversible soft prior for complex research agents. The prior changes
attention and experiment order, while public observations can reduce, reverse,
or retire its influence. The native legal action space and an outside-prior
route remain available at every round.

The paper does not assume that the prior always helps. Its central empirical
question is whether this bounded and adaptive interface improves endpoint or
search efficiency more reliably than static evidence and native search.

## 2. Why This Is a Skill Rather Than a New Research Agent

The contribution is an intervention layer, not a replacement agent. A complete
research-agent system already contains planning, tool use, execution, memory,
and evaluation. Rebuilding those components would confound the effect of prior
information with a new controller or executor.

The skill instead provides a reusable protocol that can be mounted in front of
different scientific agents:

```text
task contract + task-local sources
        -> frozen falsifiable prior
        -> matched agent-visible treatment
        -> native agent decisions and tools
        -> public feedback normalization
        -> bounded adaptive planning state
        -> unchanged native action space
        -> sealed endpoint evaluation
```

This boundary creates three advantages:

- **portability:** the same interface can be tested with different agents and
  benchmarks;
- **causal clarity:** the intervention can be compared with matched controls;
- **safety:** source text, runtime feedback, and verifier-only information have
  explicit ownership boundaries.

## 3. Core Design Principles

### 3.1 Soft prior, not action filter

Let `A_NATIVE(h_t)` be the legal actions available to the native agent after
history `h_t`. The skill requires:

```text
A_PRIOR(h_t) = A_NATIVE(h_t)
```

A card marked contradicted or retired receives no positive recommendation
weight, but its route does not become illegal. The agent may ignore every card
and follow an outside-prior route.

### 3.2 Frozen evidence, adaptive influence

The source-derived bundle `G` is frozen before treatment execution. Runtime
feedback may update card state and influence, but it may not rewrite source
claims, provenance, or uncertainty. This distinction prevents post-outcome
literature selection and makes the intervention auditable.

### 3.3 Falsifiability before confidence

Every useful card must contain a claim, rival, applicability conditions,
cheapest discriminating test, expected observation, falsification conditions,
abstention conditions, cost, and exact source provenance. A citation that only
suggests a direction but cannot change the next experiment is not a strong
planning prior.

### 3.4 Public observations override documents

Task-local observations are operationally closer to the current task than the
frozen source. Valid contradictions back off the prior. Invalid, missing, or
ambiguous observations do not update a card.

### 3.5 Separate agent state from verifier state

The adaptive agent sees only state reproducible from its own public history.
The verifier may maintain richer mappings and process annotations, but those
artifacts never enter an agent workspace. This avoids giving the treatment arm
extra evaluator knowledge.

### 3.6 Preserve multiple candidate branches

The runtime maintains a candidate portfolio containing the baseline,
incumbent, evidence-guided candidates, and outside-prior candidates when they
exist. This reduces irreversible anchoring on the first plausible route and
supports an explicit composition phase.

## 4. Method Objects

### 4.1 Task contract

Represent a task as:

```text
C = (H, O, B, Y, F)
```

- `H`: complete legal hypothesis and action space;
- `O`: public observations available during search;
- `B`: experiment, time, token, retry, and compute budgets;
- `Y`: task-native endpoint and optimization direction;
- `F`: forbidden files, labels, information, and edits.

The task contract is read before literature retrieval. This ordering prevents
retrieval from silently redefining the scientific problem.

### 4.2 Prior cards

The frozen prior is a small set of task-local cards. Each card binds:

- a stable `card_id`;
- source IDs, exact spans, frozen snapshots, and hashes;
- a task-local role;
- claim and distinguishable rival;
- applicability and abstention conditions;
- cheapest legal test and expected observation;
- falsification observations;
- source reliability, task fit, and transfer uncertainty;
- support and contradiction counters.

Cards are selected for decision relevance, diversity, and budget fit. The
compiler should prefer three useful, separable cards over a long catalog that
exhausts the agent's context.

### 4.3 Matched visible representations

The same approved evidence bundle renders two static treatments:

- evidence-equivalent prose;
- falsifiable structured cards.

The visible evidence fingerprint should match, and length should be
approximately controlled. This makes the prose-versus-card comparison about
representation rather than different knowledge.

### 4.4 Public run state

Every arm receives the same generic, arm-free state fields:

- round and budget consumption;
- candidate history;
- incumbent identity and public score;
- action validity and feedback quality;
- finalization state.

This prevents the adaptive arm from benefiting merely because it receives a
better generic memory or candidate-retention interface.

### 4.5 Adaptive prior state

Only `ADAPTIVE_PRIOR` receives card-indexed planning state. A card may be:

- `dormant`;
- `unresolved`;
- `supported`;
- `contradicted`;
- `retired`;
- `abstained`.

One runtime event is applied per contiguous round. Events are hash-bound to the
previous state and public feedback envelope. Repeated observation hashes are
rejected.

### 4.6 Candidate portfolio

Each candidate records identity, artifact hash, parents, changed dimensions,
hypothesis, rival, public outcome, retention decision, and whether it is
composable. The portfolio distinguishes:

- diagnosis: isolate one informative change;
- exploration: test another route, including outside-prior routes;
- composition: combine at least two independently retained changes;
- finalization: stop and report unresolved uncertainty.

### 4.7 Verifier-side replay ledger

The ledger retains raw action references, normalized observations, state
transitions, exclusions, and process annotations. A deterministic mapping is
preferred. If model or human annotation is unavoidable, the rubric must be
frozen, annotators blinded to arm, and agreement measured on a preregistered
sample.

## 5. Runtime Decision Rule

For an applicable card, rank the next discriminating experiment using an
interpretable heuristic:

```text
priority =
    decision_relevance
  * uncertainty
  * expected_discrimination
  / cost
  - redundancy_penalty
  - risk_penalty
```

The heuristic recommends; it does not control the agent. A bounded global
influence can be represented analytically as:

```text
lambda_t = g_t * lambda_0 * beta / (beta + n_t)
```

where `n_t` counts valid public observations and `g_t` is a predeclared gate
for cold start or stagnation. This formalization expresses boundedness and
decay. It is not a claim that a language model implements an exact policy
mixture or inherits Bayesian-optimization regret guarantees.

Card-level influence becomes zero after a valid contradiction, retirement, or
abstention. Supported cards also lose priority after repeated use because their
marginal information value falls.

## 6. End-to-End Implementation

### 6.1 Compile and freeze

1. Parse the task contract and screen suitability.
2. Retrieve mechanism, implementation, metric, and negative evidence.
3. Save exact source snapshots.
4. Compile cards and matched prose/native manifests.
5. Run the outcome-independent review gate.
6. Render agent-visible documents.
7. Validate schemas, hashes, leakage rules, and review status.
8. Freeze the run plan before the first proposal.

Human review is optional. Automated or model-assisted approval must be labeled
`proxy_reviewed`; it is never reported as independent human validation.

### 6.2 Execute one round

For each arm and round, the runner:

1. reconstructs the arm-visible workspace;
2. reads the common public state and, only when applicable, adaptive state;
3. writes the exact proposal prompt before execution;
4. requests one complete candidate under a frozen JSON contract;
5. statically validates source and forbidden effects;
6. records a pre-observation public action;
7. executes the frozen public checker in an isolated namespace;
8. normalizes raw feedback through a frozen adapter;
9. updates the generic public state for every arm;
10. updates card state and portfolio only for `ADAPTIVE_PRIOR`;
11. keeps a candidate only after correctness and strict score improvement;
12. writes hashes and raw traces before proceeding.

Provider transport failures are infrastructure events. They do not count as
agent proposals or consume public candidate budget. Invalid model content does
count as an agent attempt.

### 6.3 Isolation and leakage controls

Candidate execution uses a network-isolated namespace, one CPU, one numerical
library thread, stripped credentials, immutable task-file checks, and a hidden
host workspace. The proposal process receives a read-only sandbox and no tools.

The search runner accepts no endpoint evaluator path. A separate command may
open the endpoint only after a complete public-search marker passes its hash
audit. This physically separates search from final evaluation.

### 6.4 Smile transport compatibility

The canonical proposal schema remains the local acceptance contract. Smile's
Responses implementation returns HTTP 502 for the `uniqueItems` schema
keyword. The provider therefore receives a deterministic schema projection
that omits only `uniqueItems`; the local validator still rejects duplicate
dimensions and card IDs. Frozen plans record both schema hashes and the exact
omitted-keyword list.

## 7. Causal Experimental Design

### 7.1 Four matched arms

| Arm | Agent-visible intervention | Estimand role |
| --- | --- | --- |
| `NATIVE` | task plus public feedback | native reference |
| `EVIDENCE_PROSE` | matched evidence in prose | evidence-content effect |
| `STATIC_CARDS` | the same evidence as cards | representation effect |
| `ADAPTIVE_PRIOR` | cards plus public-feedback adaptation | adaptation effect |

Primary contrast:

```text
ADAPTIVE_PRIOR - STATIC_CARDS
```

Secondary contrasts:

```text
STATIC_CARDS - EVIDENCE_PROSE
EVIDENCE_PROSE - NATIVE
ADAPTIVE_PRIOR - NATIVE
```

The design holds model, task, legal tools, feedback, evaluator, launcher,
budget, candidate retention, generic state, timeouts, and exclusion rules
constant.

### 7.2 Why all four arms are necessary

A two-arm native-versus-prior test cannot tell whether gains came from source
content, structure, runtime memory, or extra context. The four-arm design
decomposes those effects and allows a negative static effect to coexist with a
positive adaptation effect.

### 7.3 Execution balance

Use round-major execution and stage all matched arm workspaces before round 1.
For four arms, use all 24 arm-order permutations once per complete block. This
balances position and pairwise precedence. Incomplete blocks are
infrastructure-only and are not treatment-effect evidence.

## 8. Benchmark Strategy

### 8.1 Inclusion criteria

A benchmark is suitable when it has:

- sequential decisions under a real budget;
- informative public feedback before final evaluation;
- a sealed, task-native endpoint;
- room for multiple legal hypotheses or implementation routes;
- a reproducible executor and evaluator;
- evidence that can help at cold start but can also be wrong or inapplicable.

Avoid benchmarks that are one-shot QA, expose the final label during search,
have no meaningful experiment choice, or allow the prior to encode the answer.

### 8.2 Recommended benchmark ladder

**Tier 0: contract and infrastructure tests**

- deterministic unit tests;
- mock proposal sequences;
- vectorization public checker smoke;
- provider, schema, isolation, and resume/fail-stop tests.

**Tier 1: low-cost mechanism studies**

- hardened Yelp Review Full for representation and search-process debugging;
- MLAgentBench-derived NumPy vectorization for adaptive implementation search.

These tasks are useful for mechanism development but cannot establish broad
scientific-agent generalization.

**Tier 2: scientific-agent confirmation**

- DiscoveryWorld tasks with multi-step discovery and explanatory knowledge;
- selected MLAgentBench tasks with iterative code and experiment feedback;
- ScienceAgentBench tasks only when a valid multi-round wrapper and sealed
  endpoint exist;
- A2P-derived Who&When attribution for scientific process attribution.

Use multiple task families so the task, rather than repeated trajectories on
one benchmark, becomes the main inferential unit.

**Tier 3: expensive external validity**

- MLE-bench;
- RE-Bench;
- full scientific coding or laboratory-agent environments.

Run this tier only after the method passes preregistered mechanism and harm
gates.

## 9. Outcomes and Mechanism Metrics

### 9.1 Primary endpoint

Use each benchmark's native sealed endpoint. For optimization tasks also report:

- final best valid candidate;
- attainable AUC over budget;
- time or cost to first improvement;
- time or cost to best;
- number of valid evaluated candidates.

Do not average incompatible raw endpoint units across tasks.

### 9.2 Process metrics

Measure:

- first-action or policy change induced by the prior;
- valid discriminating-test yield;
- contradiction-to-pivot latency;
- post-contradiction repetition;
- outside-prior exploration rate;
- candidate-portfolio diversity;
- incumbent retention;
- composition success;
- invalid proposal and execution rate;
- source, token, wall-clock, and compute overhead;
- leakage and exclusion counts.

DRIY and other custom process scores remain secondary until they demonstrate
construct validity and predictive value beyond benchmark-native progress.

## 10. Statistical Analysis

### 10.1 Unit of inference

Pair arms within task and frozen repeat label. Use task as the primary unit for
cross-task claims. Repeated trajectories from one task estimate within-task
stochastic behavior, not independent scientific generalization.

### 10.2 Estimation

Report paired deltas for every contrast, task-blocked signs, confidence
intervals, and practical-effect thresholds. Use hierarchical or task-cluster
bootstrap intervals when enough tasks exist. For small task counts, emphasize
effect distributions and exact paired signs rather than asymptotic p-values.

### 10.3 Missingness and exclusions

Keep invalid model proposals, public correctness failures, and completed weak
arms in the analysis. Exclude only preregistered infrastructure failures,
contamination, unmatched runs, or integrity failures. Publish an exclusion
table with raw artifact references and do not replace excluded runs after
observing treatment outcomes unless the replacement policy was frozen.

### 10.4 Claim gates

Predeclare:

- minimum practical improvement;
- non-inferiority or harm margin;
- maximum invalid-run rate;
- maximum leakage or integrity failures;
- endpoint-opening rule;
- replication requirement;
- claim scope after each gate.

Possible claim scopes are:

- implementation only;
- process only;
- process plus endpoint;
- cross-task generalization after independent replication.

## 11. Required Ablations

### 11.1 Representation ablations

- prose versus structured cards;
- cards without rivals;
- cards without exact source spans;
- cards without applicability or abstention conditions;
- matched versus unmatched visible length.

### 11.2 Runtime ablations

- no decay;
- no contradiction backoff;
- no outside-prior route;
- no candidate portfolio;
- single incumbent only;
- no explicit composition phase;
- adaptive state without source cards;
- verifier state accidentally exposed versus correctly isolated as a leakage
  sensitivity test, never as a valid treatment.

### 11.3 Evidence-quality ablations

- high versus low task fit;
- positive-only versus positive-plus-negative evidence;
- source reliability strata;
- deliberately stale or regime-mismatched evidence;
- random but plausible cards as a placebo.

### 11.4 Budget ablations

- one, two, and three candidate evaluations;
- low versus moderate token budget;
- cheap versus expensive public feedback;
- cold-start benefit versus late-round marginal value.

## 12. Negative-Transfer and Safety Experiments

A top-tier paper should test failure rather than only average improvement.
Construct preregistered stress cases in which:

- the dominant source recommendation is wrong for the task regime;
- a card is initially applicable but becomes contradicted;
- public feedback is noisy or missing;
- the best route lies outside the prior;
- two individually useful changes interact negatively;
- a static prior consumes scarce budget through repetition.

Compare static and adaptive arms on harm magnitude, pivot latency, repeated
contradicted actions, recovery of outside-prior routes, and endpoint regret.
The expected contribution is not zero harm; it is measurable, bounded, and
faster recovery relative to static evidence.

## 13. Increasing the Probability of a Useful Result

No experimental design can guarantee a positive treatment effect. The most
defensible way to improve the probability of an informative and potentially
positive result is to align mechanism, task, and measurement:

1. screen for tasks with genuine cold-start uncertainty and useful public
   feedback;
2. require task-local, discriminating cards rather than broad literature
   summaries;
3. include negative evidence and plausible rivals;
4. keep the prior small enough to fit the decision budget;
5. give every arm the same memory and incumbent affordances;
6. adapt only from public treatment feedback;
7. decay influence and stop repeating contradicted routes;
8. preserve outside-prior exploration;
9. measure process changes before expecting endpoint changes;
10. use multi-task confirmation so one benchmark cannot determine the claim;
11. replicate across at least one model family or agent implementation;
12. freeze practical and harm thresholds before endpoint opening.

These choices increase study validity and the chance that any observed benefit
comes from the proposed mechanism. They do not justify selecting tasks or
rewriting priors after seeing outcomes.

## 14. Top-Conference Evidence Package

A strong submission should contain all of the following:

1. a clear interface-level novelty claim rather than a generic retrieval claim;
2. formal definitions and limited contract propositions;
3. a four-arm causal decomposition;
4. multi-task adaptive results with task-level inference;
5. endpoint and mechanism metrics reported separately;
6. negative-transfer stress tests;
7. ablations for decay, backoff, outside routes, and portfolio state;
8. leakage-isolated and hash-bound artifacts;
9. compute, latency, token, and failure accounting;
10. at least one independent model or benchmark-family replication;
11. a complete exclusion audit;
12. released skill, scripts, schemas, prompts, and frozen run plans.

The paper should avoid claiming guaranteed improvement, Bayesian convergence,
exact policy-mixture behavior, or broad scientific generalization from one
task.

## 15. Implementation Map

The main implementation surfaces are:

- `SKILL.md`: concise runtime instructions and trigger contract;
- `agents/openai.yaml`: skill-list metadata and default invocation;
- `egab.py`: CLI dispatch;
- `scripts/adaptive_prior.py`: adaptive state and candidate portfolio;
- `scripts/prior_study.py`: arm-invariant public state;
- `scripts/build_public_feedback_envelope.py`: frozen feedback normalization;
- `scripts/update_adaptive_prior.py`: deterministic adaptive updates;
- `scripts/update_prior_study.py`: generic history updates;
- `scripts/run_prior_vectorization_autoresearch.py`: four-arm isolated search;
- `scripts/score_prior_vectorization_autoresearch.py`: fail-closed manifest
  audit, sealed four-arm endpoint execution, and within-task paired analysis;
- `scripts/run_prior_yelp_autoresearch.py`: shared Codex provider and static
  autoresearch runner;
- `schemas/`: frozen contracts for cards, actions, feedback, runtime state,
  portfolios, and proposals;
- `assets/confirmatory_tasks/`: task workspaces, prior bundles, and verifier
  resources;
- `docs/vectorization-autoresearch-preregistration.md`: current adaptive pilot
  and confirmation contract.

## 16. Current Readiness Boundary

The repository implements the skill, deterministic compilers, four-arm runtime,
public-feedback adapters, isolated vectorization runner, fail-stop provider
accounting, complete order balancing, and a separately gated endpoint scorer.
The scorer's hash-only audit and the separate endpoint execution have passed.
All 96 endpoint observations were valid, but the primary comparison returned
`NO_CLEAR_ENDPOINT_EFFECT`; this is a descriptive within-task result, not
multi-task efficacy evidence.

The next scientific milestones are:

1. preserve the endpoint output and null result as a locked development record;
2. replicate on additional scientific-agent task families;
3. run the required mechanism and negative-transfer ablations;
4. freeze a fresh multi-task confirmatory contract before any new endpoint access;
5. update the paper claim scope only after independent replication.
