# EGAB Frozen Evidence-Conditioned Bayesian Prior Design

**Date:** 2026-07-12

**Status:** Direction approved in conversation; written-spec review pending

**Scope:** This document narrows and formalizes the task-local soft-prior design.
It supersedes the prior semantics, experiment contrast, and claim boundary in
Sections 10, 14, and 20 of
`2026-07-12-egab-task-local-soft-prior-design.md`. The retrieval, provenance,
freeze, and thin-adapter machinery remains reusable.

## 1. Paper Objective

EGAB is a pre-execution prior-construction method for autonomous scientific
agents. It asks one causal question:

> Does a task-matched Bayesian prior, compiled from external scientific evidence
> before any task-local experiment is observed, improve finite-budget scientific
> search?

EGAB is not a new autonomous scientist and not a second online optimizer. It
constructs the initial information state. DeepScientist or AutoResearch retains
full ownership of proposal generation, experimentation, feedback interpretation,
and any posterior or Bayesian-optimization behavior after execution begins.

The paper contribution is therefore a method for converting unstructured external
scientific evidence into a frozen, probabilistic, auditable task prior, plus a
matched experiment that isolates the value of that prior.

## 2. Formal Prior Object

For task `t`, let:

- `T_t` be the public task contract;
- `E_t` be evidence acquired before the counted run;
- `Z_t = {z_1, ..., z_K}` be task-specific, executable research-route families;
- `Y_t(z)` be the unknown endpoint utility obtained from interventions in route
  family `z`;
- `F_0` be the information available before the first task-local experiment.

EGAB produces:

```text
pi_t(z) = P(z contains an epsilon-optimal intervention | T_t, E_t), z in Z_t
```

The distribution is a Bayesian prior relative to the task-local experimental
filtration because it is measurable with respect to `F_0` and cannot depend on
any current-run endpoint. It may use previous publications, repositories,
documentation, or explicitly allowed historical knowledge.

The prior is compiled once, frozen, and mounted unchanged. EGAB never computes
`P(z | T_t, E_t, Y_1, ..., Y_r)` during the counted run. Any such update belongs
to the downstream agent.

## 3. Evidence-To-Prior Construction

### 3.1 Route extraction

The independent Prior Compiler maps the task contract and retained evidence to a
small set of mutually interpretable route families. A route must be executable
under the public task API. Baseline reproduction, unavailable methods, and vague
research themes are not candidate routes.

The route taxonomy is task-local rather than drawn from one global benchmark
ontology. The compiler records the evidence IDs, assumptions, expected mechanism,
and first feasible experiment for each route.

### 3.2 Evidence contributions

For retained evidence item `e_j` and route `z_k`, the compiler emits bounded,
auditable judgments:

- task relevance `a_j` in `[0, 1]`;
- source reliability `r_j` in `[0, 1]`;
- directional support `d_jk` in `[-1, 1]`;
- applicability `m_jk` in `[0, 1]`.

The deterministic prior transform computes a route log score:

```text
L_k = b_k + sum_j a_j * r_j * m_jk * d_jk
```

where `b_k` is a preregistered base log weight. The default base distribution is
uniform unless task-public information justifies another base measure.

The evidence-conditioned distribution is:

```text
p_evidence(z_k) = softmax(L_k / tau)
```

To avoid false certainty from sparse or contradictory evidence, EGAB shrinks the
distribution toward the base measure `q`:

```text
pi_t(z_k) = (1 - lambda_t) * q(z_k) + lambda_t * p_evidence(z_k)
```

`lambda_t` is a preregistered function of evidence coverage, agreement, and
source quality. It is fixed before evaluation. Weak evidence therefore creates a
weak prior close to uniform rather than causing a hard source-count failure.

This is a logarithmic evidence pool followed by conservative shrinkage. The LLM
is used to extract structured judgments; normalization, shrinkage, validation,
and freezing are deterministic. Development-task calibration may tune `tau` and
the mapping used for `lambda_t`, but evaluation-task endpoints may never do so.

### 3.3 Required probabilistic validity

For every frozen prior:

- each actionable route has finite `prior_probability` in `(0, 1)`;
- actionable route probabilities sum to one within numerical tolerance;
- `prior_strength = lambda_t` lies in `[0, 1]`;
- each non-base log-score contribution resolves to retained evidence;
- no current-run endpoint, baseline trajectory, or hidden evaluator state is an
  input;
- uncertainty is represented by shrinkage and entropy, not only prose labels.

## 4. Minimal Prior Interface

`prior.json` is the authoritative treatment artifact. A route needs only the
existing executable description plus these paper-facing fields:

```json
{
  "route_id": "R002",
  "title": "Adaptive residual sampling",
  "prior_probability": 0.46,
  "prior_log_score": 1.27,
  "evidence_ids": ["E003", "E007"],
  "hypothesis": "...",
  "first_experiment": {"change": "...", "fixed_conditions": ["..."], "metrics": ["..."]}
}
```

The package-level object records `prior_strength`, `prior_entropy`, the base
measure, transform version, and evidence snapshot hash. `prior.md` is only a
human-readable rendering of the same probabilities and route semantics.

DeepScientist and AutoResearch receive byte-identical core prior content through
thin adapters. The adapter may explain where to read the prior but must not add,
remove, reorder, or reinterpret route probabilities. The prior remains advisory:
the agent can reject it, and that rejection is mechanism evidence rather than a
run failure.

## 5. Theoretical Prediction

Let `G_epsilon` be the set of route families containing an intervention within
`epsilon` of the task optimum. If the initial candidate generator draws `B`
independent route proposals from distribution `p`, then:

```text
P(hit G_epsilon by B) = 1 - (1 - p(G_epsilon))^B
```

Therefore, for the same finite budget, an informative EGAB prior has a higher
probability of reaching a good route than base prior `q` exactly when:

```text
pi_t(G_epsilon) > q(G_epsilon)
```

This proposition supplies a mechanism, not a universal improvement guarantee.
A mismatched prior can reduce early performance. An autonomous agent may also
ignore the prior, in which case the treatment has little effect. Consequently,
the experiment must measure both endpoint outcomes and prior adoption without
conditioning the primary endpoint analysis on adoption.

The expected signature is an early-budget advantage that may shrink as the
downstream agent gathers its own task-local evidence. A large late-only effect
without an early route-choice change would not support the proposed mechanism.

## 6. Falsifiable Hypotheses

- **H1, finite-budget utility:** EGAB improves normalized best-so-far AUC over the
  early search horizon relative to no prior.
- **H2, probabilistic compilation:** EGAB outperforms evidence-only and uniform
  route-prior controls, showing that benefit is not explained by extra text or a
  route menu alone.
- **H3, mechanism:** Higher prior mass on a route predicts higher early adoption
  and a higher probability that the route produces an improvement.
- **H4, task matching:** A prior compiled for a different task provides no
  advantage and may hurt early search.
- **H5, temporal signature:** The EGAB effect is largest early and need not
  persist after the downstream agent has accumulated substantial local evidence.

Failure of H1 or H2 refutes the main endpoint claim. Auditability, provenance, or
better-looking briefs cannot substitute for a failed endpoint contrast.

## 7. Causal Experiment

### 7.1 Main arms

1. `NO_PRIOR`: public task context only.
2. `EVIDENCE_ONLY`: the same retained evidence as EGAB, without compiled routes
   or probabilities.
3. `UNIFORM_PRIOR`: the same route descriptions as EGAB with uniform route
   probabilities.
4. `EGAB_PRIOR`: the frozen task-matched evidence-conditioned prior.

`MISMATCHED_PRIOR` is a preregistered diagnostic arm on a representative subset,
not a source of training data or a replacement for the four main arms.

The primary causal estimand is the intention-to-treat difference between
`EGAB_PRIOR` and each control under matched task, agent, model, seed, budget,
starting code, evaluator, and allowed edit surface.

### 7.2 Tasks and agents

Tasks must support multiple valid research routes, cheap objective evaluation,
at least 10 comparable iterations, and an unambiguous endpoint metric. Tasks with
multi-hour iterations, only one legal intervention, unstable evaluators, or
hidden manual scoring are excluded before prior construction.

The development pilot uses three fast tasks and at least three matched seeds. A
paper-facing study should expand to at least six tasks across three task families,
five matched seeds when affordable, and both DeepScientist and AutoResearch.
Task selection and exclusions are frozen before treatment outcomes are inspected.

### 7.3 Endpoints

Primary endpoint:

- normalized best-so-far AUC over the preregistered early horizon.

Secondary endpoints:

- `Best@1`, `Best@3`, `Best@5`, and `Best@10`;
- rounds and wall-clock time to a preregistered target;
- final best score;
- valid-improvement rate;
- invalid or non-executable proposal rate.

Mechanism endpoints:

- probability mass of the selected route;
- top-prior-route adoption rate;
- prior-to-action rank correlation;
- route-level prior calibration;
- prior entropy and treatment effect interaction.

Missing prior-use traces do not remove an otherwise valid endpoint run from the
intention-to-treat analysis. They are reported as missing mechanism data.

### 7.4 Statistical analysis

Use matched seeds and task-agent blocks. Report paired differences, bootstrap or
randomization confidence intervals, standardized effect sizes, and per-task
results alongside the pooled estimate. The primary contrast and horizon are
chosen before the main matrix. Multiple secondary comparisons are labeled and
corrected; exploratory results are not promoted to the primary claim.

## 8. Minimal System Boundary

Retain:

- task-local retrieval and legal source download;
- evidence provenance, exact locators, and snapshot hashes;
- independent prior compilation;
- immutable arm artifacts;
- thin DeepScientist and AutoResearch adapters;
- endpoint and prior-use traces.

Add only:

- numeric evidence contributions;
- deterministic normalization and shrinkage;
- a uniform-prior control projection;
- probabilistic validation and calibration reports.

Do not add:

- an EGAB online posterior update;
- Thompson sampling or another EGAB runtime controller;
- hierarchical Bayesian models;
- a global vector database requirement;
- route enforcement, retries, or hidden repair;
- hard minimum source counts used to manufacture apparent readiness;
- additional agents whose outputs do not identify the causal effect of the prior.

Only provenance failure, leakage, invalid probability mass, no executable route,
or an invalid endpoint contract should block a run. Sparse evidence lowers
`prior_strength`; it does not automatically prevent evaluation.

## 9. Pilot And Paper Gates

The three-task pilot is successful enough to justify the paper matrix only if:

1. all treatment priors are frozen before downstream execution;
2. the four arms remain context-, budget-, seed-, and evaluator-matched;
3. the probability transform is deterministic and auditable;
4. `EGAB_PRIOR` improves the preregistered early-AUC contrast over both
   `EVIDENCE_ONLY` and `UNIFORM_PRIOR` in the pooled pilot;
5. route-adoption evidence is directionally consistent with the endpoint effect;
6. no improvement depends on one contaminated, retried, or manually repaired run.

The paper claim is supported only if the expanded matrix preserves the pooled
effect, reports heterogeneity honestly, and shows that matched and mismatched
priors behave differently. A positive result against `NO_PRIOR` alone is
insufficient because it cannot distinguish a Bayesian prior from extra context.

## 10. Literature Foundation

- Snoek, Larochelle, and Adams, *Practical Bayesian Optimization of Machine
  Learning Algorithms* (NeurIPS 2012): finite-budget optimization depends on the
  surrogate's initial beliefs. <https://arxiv.org/abs/1206.2944>
- Hvarfner et al., *piBO: Augmenting Acquisition Functions with User Beliefs for
  Bayesian Optimization* (ICLR 2022): explicit user beliefs can be introduced as
  informative optimization priors. <https://arxiv.org/abs/2204.11051>
- Wang et al., *Pre-trained Gaussian Processes for Bayesian Optimization*
  (2021): prior information transferred across related tasks can improve sample
  efficiency. <https://arxiv.org/abs/2109.08215>
- Kim, Kim, and Choi, *Learning to Warm-Start Bayesian Hyperparameter
  Optimization* (2017): related-task knowledge can improve the initial search
  state. <https://arxiv.org/abs/1710.06219>
- Genest and Zidek, *Combining Probability Distributions: A Critique and an
  Annotated Bibliography* (Statistical Science 1986): opinion pooling provides a
  foundation for combining heterogeneous probabilistic judgments.
  <https://doi.org/10.1214/ss/1177013825>
- Bissiri, Holmes, and Walker, *A General Framework for Updating Belief
  Distributions* (JRSS B 2016): loss- or evidence-based belief updates motivate
  explicit, auditable transformations from evidence to distributions.
  <https://doi.org/10.1111/rssb.12158>

These precedents support informative priors and knowledge transfer. EGAB's novel
empirical question is whether externally retrieved scientific evidence can be
compiled into such a frozen prior for general autonomous research-agent search,
while separating probability structure from retrieval text and route structure.

## 11. Claim Boundary

The strongest intended claim is:

> Under matched finite budgets, task-matched evidence-conditioned priors improve
> the early scientific-search efficiency of autonomous research agents relative
> to no-prior, evidence-only, and uniform-prior controls on the evaluated tasks.

The study will not claim universal improvement, that literature is always
correct, that EGAB replaces online optimization, or that a text brief alone is a
Bayesian method. Generality is supported only through task-family and agent
heterogeneity in the measured experiment.
