# Adaptive Evidence-Guided Experiment Planning: Formal Analysis

## Status And Scope

This document defines the paper-facing formal model for Evidence-Guided
Experiment Planning. It replaces the earlier action-masking, PAC, game-theory,
and proxy-calibration arguments. Those arguments required assumptions that the
current language-agent interface and evidence artifacts do not satisfy.

The method is an advisory intervention for a downstream research agent. It may
change which legal experiments receive attention and when they are attempted.
It does not remove legal actions, alter the evaluator, reveal hidden labels, or
guarantee that the downstream language model follows the advice.

The formal claims below are deliberately limited to properties of the
intervention contract. Endpoint benefit remains an empirical question.

## 1. Sequential Research Setting

Let a task contract be

$$
C = (\mathcal{A}, \mathcal{O}, B, Y, F),
$$

where:

- $\mathcal{A}(h_t)$ is the set of legal actions after public history $h_t$;
- $\mathcal{O}$ is the space of task-visible observations;
- $B$ is the experiment, compute, token, or wall-clock budget;
- $Y$ is the task-native endpoint and its direction;
- $F$ is the set of forbidden information and edits.

At round $t$, the native agent samples or selects an action from a
history-conditional policy $\pi_t^N(a \mid h_t)$, receives a public observation
$o_t$, and updates $h_{t+1} = h_t \cup \{a_t, o_t\}$. An action can be a
measurement, code change, experimental configuration, analysis, or a decision
to finalize.

For tasks with independently evaluable candidates, let $f(a)$ denote expected
task-native utility. The main endpoint is the best evaluated candidate at
budget $B$:

$$
Y_B = \max_{a \in \mathcal{E}_B} f(a),
$$

where $\mathcal{E}_B$ is the set of valid candidates evaluated within budget.
Simple regret $f(a^*) - Y_B$ is reportable only when a defensible reference
$f(a^*)$ exists. Otherwise, report $Y_B$, best-at-budget, and cost-to-best
without inventing an optimum.

## 2. Intervention Objects

The adaptive skill has three distinct objects:

1. A frozen prior bundle $G$ compiled before treatment execution. Each card
   contains a claim, rival, applicability conditions, a discriminating test,
   falsification conditions, uncertainty, and provenance.
2. An agent-visible planning state $S_t^A$ derived only from the treatment
   agent's own public actions and observations.
3. A verifier state $S_t^V$ derived from raw traces under one frozen annotation
   rule shared across arms.

The evidence and card content in $G$ remain frozen. Runtime adaptation changes
only card state, influence, suggested tests, and candidate-portfolio state. It
must not retrieve treatment outcomes from sibling arms, final labels, hidden
evaluator state, or post-endpoint analysis.

$S_t^A$ and $S_t^V$ serve different purposes. The former allows the treatment
agent to act on contradictions and diminishing value. The latter supports
arm-invariant evaluation. Verifier-only labels, card mappings, and endpoint
information may not be copied into $S_t^A$.

## 3. Legal-Action Preservation

The intervention contract requires

$$
\mathcal{A}^{G}(h_t) = \mathcal{A}^{N}(h_t).
$$

An avoid list is therefore a caution list, not an action mask. A retired card
means that the skill no longer recommends spending budget on that route without
new evidence. It does not make the route illegal.

For analysis, represent the advisory intervention as a mixture between the
native policy and a finite prior-guided recommendation policy $q_t$:

$$
\pi_t^G(a \mid h_t)
= (1-\lambda_t)\pi_t^N(a \mid h_t)
+ \lambda_t q_t(a \mid G, S_t^A, h_t),
\qquad 0 \leq \lambda_t < 1.
$$

This is a behavioral abstraction, not a claim that a document-only language
agent exposes or exactly implements token-level action probabilities.

**Proposition 1 (Native-support preservation).** If
$\pi_t^N(a \mid h_t) > 0$ and $\lambda_t < 1$, then
$\pi_t^G(a \mid h_t) > 0$.

**Proof.**

$$
\pi_t^G(a \mid h_t)
\geq (1-\lambda_t)\pi_t^N(a \mid h_t) > 0.
$$

This proposition preserves support relative to the native policy. It does not
claim positive probability for a legal action to which the native model itself
assigns zero probability.

## 4. Decay, Contradiction, And Backoff

Let $n_t$ be the number of valid treatment observations available before round
$t$. Define the global prior influence as

$$
\lambda_t = g_t \lambda_0 \frac{\beta}{\beta+n_t},
\qquad 0 \leq g_t \leq 1, \quad 0 \leq \lambda_0 < 1, \quad \beta > 0.
$$

The gate $g_t$ is high at cold start or after a predeclared stagnation event,
and lower while the native search is improving. This design is inspired by
decaying expert priors in prior-guided Bayesian optimization, but no Bayesian
optimization convergence result is transferred to language agents.

Each card $j$ also has a state-dependent influence multiplier $c_{j,t}$:

| State | Runtime meaning | Allowed influence |
| --- | --- | ---: |
| `dormant` | Applicability is not established | $0$ |
| `unresolved` | Applicable and not adequately tested | $(0,1]$ |
| `supported` | Valid observations favor the claim | $(0,1]$, decreasing after use |
| `contradicted` | A valid discriminating observation favors the rival | $0$ until materially new evidence |
| `retired` | Marginal decision value is exhausted | $0$ |
| `abstained` | Fit or evidence quality is insufficient | $0$ |

The prior-guided recommendation $q_t$ may use card influence
$\lambda_t c_{j,t}$, expected discrimination, cost, redundancy, and risk. It
must include an outside-prior option whenever the task permits one.

**Proposition 2 (Vanishing intervention).** If $g_t$ is bounded and the number
of valid observations grows without bound, then $\lambda_t \to 0$.

**Proof.** The numerator is bounded and $\beta+n_t \to \infty$.

**Proposition 3 (Bounded policy deviation).** For the mixture above,

$$
\operatorname{TV}(\pi_t^G, \pi_t^N) \leq \lambda_t,
$$

where $\operatorname{TV}$ is total variation distance.

**Proof.**

$$
\operatorname{TV}((1-\lambda_t)\pi_t^N+\lambda_t q_t,\pi_t^N)
= \lambda_t\operatorname{TV}(q_t,\pi_t^N) \leq \lambda_t.
$$

These propositions bound and decay the intervention itself. They do not prove
lower regret, better endpoint performance, or recovery to the exact native
trajectory after a harmful early action.

## 5. Candidate Portfolio

A single active trajectory discards useful candidates and makes early
anchoring difficult to reverse. Represent evaluated candidates as a directed
acyclic graph $P_t=(V_t,E_t)$, where every node records:

- candidate and artifact identity;
- parent candidate;
- changed experimental dimension;
- stated hypothesis and rival;
- public evaluation and validity;
- whether it is the incumbent, retained, contradicted, or composable.

At minimum, preserve the baseline, the current incumbent, a prior-guided branch,
and an outside-prior branch when each exists. A supported diagnostic change may
be composed with another retained change during an explicit composition phase.
Diagnostic rounds and composition/exploitation rounds must be distinguished in
the task contract; controlled measurement is not itself the final objective.

The portfolio is an organizational interface. This paper does not claim that a
particular tree-search policy is optimal.

## 6. Falsification Contract

For card $j$, a discriminating test is

$$
T_j=(a_j, o_j^+, o_j^-, Q_j, c_j),
$$

where $a_j$ is a legal action, $o_j^+$ and $o_j^-$ distinguish the claim and
rival, $Q_j$ defines valid observation quality, and $c_j$ is cost.

A card changes state only when $Q_j(o_t)$ is valid. Invalid, missing, or
ambiguous observations do not count as contradictions. On noisy tasks, one
unreplicated score decrease is not sufficient for statistical falsification;
the task contract must predeclare replication, practical-effect, uncertainty,
or sequential-testing rules appropriate to the endpoint.

Sequential Type-I error control is claimed only when an implemented test and
its assumptions are explicitly present. The presence of a rival or a
falsification sentence alone provides no statistical guarantee.

## 7. Causal Estimands

Use four matched arms for the adaptive study:

| Arm | Visible intervention | Identified role |
| --- | --- | --- |
| `NATIVE` | Original task and public feedback | Native reference |
| `EVIDENCE_PROSE` | Frozen evidence-equivalent prose | Evidence-content effect |
| `STATIC_CARDS` | Frozen falsifiable cards | Representation-structure effect |
| `ADAPTIVE_PRIOR` | The same cards plus public-feedback state, decay, and backoff | Runtime-adaptation effect |

Hold the task, evidence fingerprint, model, tools, evaluator, public feedback,
budget, launcher, candidate-retention affordances, and exclusion rules fixed.
If the adaptive arm receives a generic incumbent or history summary, all other
arms must receive an evidence-free summary with the same fields and update
timing. Only card-indexed state may differ.

For endpoint $Y$ define:

$$
\tau_{content}=E[Y(EVIDENCE\_PROSE)-Y(NATIVE)],
$$

$$
\tau_{structure}=E[Y(STATIC\_CARDS)-Y(EVIDENCE\_PROSE)],
$$

$$
\tau_{adapt}=E[Y(ADAPTIVE\_PRIOR)-Y(STATIC\_CARDS)],
$$

$$
\tau_{total}=E[Y(ADAPTIVE\_PRIOR)-Y(NATIVE)].
$$

The primary new estimand is $\tau_{adapt}$. The previous static three-arm study
can estimate content, structure, and static total effects, but cannot estimate
runtime adaptation.

Randomize or balance arm order within task and seed. Treat task, not repeated
trajectories from one task, as the main unit for cross-task inference. Natural
direct and indirect effects are not identified merely by recording process
metrics; mediation claims require additional assumptions and a separate
analysis plan.

## 8. Endpoint And Process Evaluation

Use the benchmark-native endpoint as primary. For sequential optimization also
report best-at-budget, AUC over an attainable budget grid, time/cost-to-best,
and valid-candidate count.

Use process metrics to test the proposed mechanism:

- prior-induced first-action or route change;
- valid discriminating-test yield;
- contradiction-to-pivot latency;
- post-contradiction repetition;
- outside-prior exploration and portfolio diversity;
- incumbent retention and composition success;
- invalid actions, finalization, cost, and leakage audits.

DRIY remains secondary until it demonstrates incremental construct validity and
predictive value beyond benchmark-native progress and task-relevant-action
metrics. Do not use a positive process metric to substitute for a negative or
unresolved endpoint.

### Implemented benchmark interface

The bundled MLAgentBench-derived vectorization task now instantiates this
contract mechanically. Its public checker emits a correctness pass rate and a
same-process, paired reference-to-candidate speedup under
`egab.benchmark_public_feedback.v1`. A pre-outcome adapter maps only targeted
card measurements through frozen scalar thresholds. The materialized
`study_bundle` binds the checker hash, three provenance-backed cards, the prose
control, native/structured manifests, and the adapter configuration.

A no-model four-arm smoke exercises initialization, one public observation,
adaptive card transitions, planning-view refresh, verifier-only envelope hash
chains, finalization, and replay validation. It does not edit a candidate, run
a research model, open verifier-only cases, measure an endpoint treatment
effect, or establish adaptive efficacy. Those empirical tests remain pending.

## 9. Assumptions And Failure Modes

The design depends on the following empirical assumptions:

1. The downstream agent reads and can operationalize the planning state.
2. Public observations are informative enough to distinguish at least some
   claims and rivals.
3. The deterministic or blinded mapper does not use arm identity or hidden
   endpoint information.
4. The task budget contains enough rounds for diagnosis, pivoting, composition,
   and finalization.
5. Candidate retention does not differ across arms.

Violations should be reported as `brief_ignored`, `uninformative_feedback`,
`state_mapping_failure`, `insufficient_adaptation_budget`, or
`portfolio_affordance_mismatch`, rather than interpreted as evidence about the
scientific value of priors.

## 10. Claims Explicitly Excluded

Do not claim from this framework alone that:

- evidence cards reduce the effective legal action space;
- a misleading prior cannot cause irreversible finite-budget harm;
- the language agent implements the mixture policy exactly;
- prior decay proves convergence or regret improvement for language agents;
- evidence-card counts define a valid VC dimension or PAC sample complexity;
- qualitative confidence labels are calibrated probabilities;
- conformal coverage follows without exchangeable labeled calibration data;
- proxy reviewers have independent errors or constitute human validation.

The defensible theoretical contribution is narrower: a full-native-support,
bounded, decaying advisory intervention with explicit observability and causal
evaluation contracts.

## 11. Paper Integration

Use Sections 1-4 for the problem formulation and prior manager, Section 5 for
the candidate portfolio, Section 6 for scientific rigor, and Section 7 for the
experimental design. Put Propositions 1-3 and their assumptions in the method
or appendix. Present prior-guided Bayesian optimization, sequential
falsification, and evaluation-guided tree search as design influences, not as
guarantees inherited by this system.

The paper-facing contribution statement is:

> Evidence-Guided Experiment Planning is a provenance-bound, falsifiable, and
> reversible prior interface for complex research agents. It separates the
> causal effects of evidence content, representation structure, runtime
> adaptation, and total endpoint change while preserving the native legal
> action space.
