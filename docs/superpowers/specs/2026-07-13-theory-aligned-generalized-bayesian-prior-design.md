# EGAB Theory-Aligned Generalized Bayesian Prior Design

## 1. Objective

Strengthen EGAB's novelty by making the evidence compiler, theoretical claims,
system artifacts, and empirical tests describe the same mechanism.

EGAB will compile noisy task-local scientific evidence into a frozen
generalized Bayesian distribution over executable research-route families. The
paper will characterize when that distribution improves finite-budget search,
when it causes negative transfer, and how shrinkage limits the harm of a
misspecified prior.

This remains a pre-execution intervention. EGAB does not update probabilities
after round 1, replace the downstream optimizer, sample downstream actions,
enforce routes, retry failed runs, or repair outputs after observing treatment
results.

## 2. Paper Claim

The intended claim is:

> A source-grounded generalized Bayesian prior improves the early search
> efficiency of autonomous research agents when evidence-derived route mass is
> aligned with route utility; evidence weighting and uniform shrinkage make the
> construction auditable and bound the impact of misspecification.

The paper does not claim that Bayesian priors always help, that EGAB computes a
classical posterior from a complete generative model, or that literature is
always correct.

## 3. Evidence Model

For evidence item `e` and route `z`, the Prior Compiler emits four bounded
assessments:

- task relevance `t_ez` in `[0, 1]`;
- source reliability `rho_e` in `[0, 1]`;
- route applicability `a_ez` in `[0, 1]`;
- directional support `d_ez` in `[-1, 1]`.

The first three fields define an evidence-reliability weight:

```text
w_ez = t_ez * rho_e * a_ez
```

Directional support remains separate. It is not treated as reliability or
multiplied into an opaque probability contribution.

For each actionable route, compute the neutral-pseudocount-regularized weighted
support:

```text
S_z = sum_e(w_ez * d_ez) / (lambda + sum_e(w_ez))
```

`lambda > 0` represents neutral pseudo-evidence. It prevents one weak or isolated
source from creating an extreme route score. The paper-facing default is frozen
before experiments and shared across tasks.

The raw generalized Bayesian/Gibbs distribution is:

```text
q_tilde_z = exp(S_z / T) / sum_j exp(S_j / T)
```

where `T > 0` is a preregistered temperature. The final prior is a mixture with
the uniform distribution `u`:

```text
q_z = (1 - alpha) * u_z + alpha * q_tilde_z
```

`alpha` is deterministic, evidence-only, and capped at `0.8`. Define:

```text
coverage = assessed declared pairs / all declared evidence-route pairs
n_eff_z = (sum_e w_ez)^2 / sum_e(w_ez^2)
amount = mean_z min(1, n_eff_z / n0)
certainty = sum_ez(w_ez * abs(d_ez)) / sum_ez(w_ez)
agreement_z = abs(sum_e w_ez*d_ez) / sum_e(w_ez*abs(d_ez))
agreement = weighted mean of agreement_z using sum_e(w_ez) as route weight
alpha = alpha_max * coverage * amount * certainty * agreement
```

Zero denominators produce zero for the corresponding factor. Paper-facing
defaults are `lambda=1`, `T=1`, `n0=2`, and `alpha_max=0.8`; all are frozen in
the protocol and ablated rather than tuned on treatment outcomes. The formula
must not use task endpoints, baseline trajectories, treatment results, hidden
labels, or downstream traces. Sparse or conflicting evidence reduces `alpha`;
it does not trigger hidden route deletion or post-hoc repair.

## 4. Artifact Contract

The Bayesian artifact remains versioned and frozen. A new contract version will
be used rather than changing `egab.bayesian_prior.v1` semantics in place.

Each route records at least:

- `route_id` and `role`;
- declared `evidence_ids`;
- weighted directional numerator;
- total reliability weight;
- regularized route log-evidence `S_z`;
- effective evidence amount;
- raw Gibbs probability;
- final shrunk prior probability.

The package records:

- neutral pseudocount `lambda`;
- temperature `T`;
- maximum and realized prior strength;
- prior entropy;
- deterministic transform name and version;
- evidence snapshot hash;
- uncertainties and provenance.

Duplicate evidence-route assessments are invalid. All numeric values must be
finite and bounded, probabilities must sum to one, and at least two actionable
routes are required.

## 5. Theory

The theory is supporting theory for a systems and empirical paper. It does not
claim a new general Bayesian inference framework.

### 5.1 Proposition 1: Evidence-To-Route Consistency

Treat each bounded directional assessment as a noisy observation of a route's
latent evidence support. Under conditional independence or a stated bounded
dependence approximation, positive expected margin for the best route, and
fixed reliability weights, a weighted Hoeffding or Bernstein argument bounds
the probability that an inferior route outranks the best route.

For best route `z*`, competitor `z`, expected score margin `Delta_z > 0`, and
bounded weighted observations, derive a bound of the form:

```text
P(S_z >= S_z*) <= exp(-Delta_z^2 / V_z)
```

where `V_z` is an explicit function of squared evidence weights and the
regularized denominators. A union bound gives the probability of any route
misranking. The theorem must state the independence, boundedness, and margin
assumptions and must not treat LLM assessments as automatically unbiased.

### 5.2 Proposition 2: Finite-Budget Benefit

In a stylized route-search model, let `r_z` be the probability that an
evaluation from route `z` produces a valid improvement and let route choices be
drawn from fixed distribution `q`. Define:

```text
s(q) = r^T q
```

For horizon `H`, the expected best-so-far success AUC is:

```text
E[AUC_H(q)] = (1/H) * sum_t=1^H [1 - (1 - s(q))^t]
```

It is strictly increasing in `s(q)`. Therefore EGAB improves this stylized early
AUC over uniform `u` exactly when:

```text
r^T (q - u) > 0
```

This is a sufficient mechanism result, not a claim that real adaptive agents
sample routes independently. The experiment tests whether the predicted sign
survives downstream adaptation.

### 5.3 Proposition 3: Shrinkage Safety

For `q_alpha = (1-alpha)u + alpha*q_tilde`, the one-step expected utility
difference from uniform is:

```text
r^T(q_alpha - u) = alpha * r^T(q_tilde - u)
```

Thus both benefit and negative transfer scale with `alpha`. A norm inequality
will provide a worst-case loss bound as a function of `alpha`, route utility
range, and distance from uniform. The `0.8` cap is an engineering safety choice,
not a universal theoretically optimal constant, and must be ablated rather than
presented as derived truth.

## 6. Theory-To-System Measurements

The frozen prior provides `q`. An isolated route-probe phase provides a bounded
outcome vector `r` without feeding it back into prior construction or downstream
agent prompts. After all prior and arm hashes are frozen, each route receives
the same probe budget and preregistered probe seeds under the task's machine
evaluator. Probe workspaces and outputs are inaccessible to the counted agent
runs. For route `z`, define `r_z` as the mean clipped normalized utility in
`[0,1]` across its probe seeds. A probe failure remains a zero-utility outcome;
it is not retried.

The primary theory diagnostic is:

```text
alignment = sum_z (q_z - u_z) * r_z
```

The analysis reports:

- alignment sign and magnitude;
- theoretical early-AUC lift under the stylized Bernoulli route model;
- observed paired `EGAB_PRIOR - UNIFORM_PRIOR` early-AUC delta;
- sign concordance between theoretical alignment and observed treatment effect;
- association between alignment and observed effect across preregistered blocks.

Route probes must cover the complete frozen route set with equal budgets and
seeds. They are mechanism data, not inputs to the same task's prior or task
selection. Missing route outcomes make this diagnostic unavailable but do not
invalidate endpoint ITT analysis.

## 7. Experiment Design

### 7.1 Main Arms

The four confirmatory arms remain:

1. `NO_PRIOR`;
2. `EVIDENCE_ONLY`;
3. `UNIFORM_PRIOR`;
4. `EGAB_PRIOR`.

The two required primary contrasts remain:

- `EGAB_PRIOR - EVIDENCE_ONLY`;
- `EGAB_PRIOR - UNIFORM_PRIOR`.

### 7.2 Diagnostic Arm

Add `PERMUTED_PRIOR` as a diagnostic-only arm. It uses the same frozen evidence,
route descriptions, prior strength, entropy, and probability multiset as
`EGAB_PRIOR`, but applies a preregistered deterministic permutation to route
probabilities.

The permutation must:

- be derived from a fixed analysis-independent seed;
- be frozen before any downstream endpoint;
- preserve the route set and probability multiset exactly;
- change at least the top-probability route;
- never enter the two primary comparisons.

`EGAB_PRIOR - PERMUTED_PRIOR` tests task matching rather than the generic effect
of presenting nonuniform probabilities.

### 7.3 Task Screening

Tasks are screened before treatment outcomes using only public development
assets and treatment-blind probes. A task must have:

- at least two executable, mechanism-distinct routes;
- a machine evaluator;
- measurable route-outcome heterogeneity;
- no severe uniform-baseline floor or ceiling effect;
- a bounded iteration time compatible with multiple rounds;
- a frozen baseline, target, metric direction, and early horizon.

Screening may estimate whether route choice matters, but it must not use
`EGAB_PRIOR` treatment outcomes or hidden evaluation labels.

### 7.4 Pilot And Paper Matrix

The three-task, two-framework, three-seed pilot contains 18 paired blocks and is
a large-effect screening study. It is not sufficiently powered for a medium
effect.

The paper matrix targets at least 34 complete paired blocks. A preferred minimum
is six tasks by two frameworks by three seeds, giving 36 blocks before failures.
The matrix is expanded only according to the preregistered pilot decision rule,
not by inspecting which additional tasks favor EGAB.

### 7.5 Success Criteria

Advance from pilot to paper matrix only if:

- all frozen-package, hash, leakage, and expected-block checks pass;
- pooled early-AUC deltas are positive against both primary controls;
- no result depends on retries, hidden repair, or one contaminated block;
- mechanism traces show nonzero prior use;
- alignment and observed treatment effects are directionally consistent;
- `PERMUTED_PRIOR` does not reproduce the full task-matched effect.

The paper result must report per-task heterogeneity, confidence intervals,
standardized paired effects, invalid-run rates, and negative-transfer cases.

## 8. Compatibility And Migration

- `egab.bayesian_prior.v1` remains readable for archived experiments.
- The theory-aligned compiler emits a new contract and transform version.
- Legacy `soft-prior` and verified-policy modes remain compatibility surfaces.
- No historical result is relabeled as evidence for the new transform.
- Existing four-arm Bayesian fixtures remain as compatibility tests; new tests
  cover the theory-aligned transform and diagnostic arm.

## 9. Validation

Implementation acceptance requires tests for:

- weighted score and neutral pseudocount behavior;
- zero, sparse, conflicting, duplicated, and adversarial evidence;
- deterministic Gibbs normalization and shrinkage;
- old-contract compatibility;
- frozen package byte stability;
- `PERMUTED_PRIOR` probability-multiset and entropy preservation;
- theory diagnostics on exact synthetic examples;
- negative alignment producing predicted negative transfer;
- complete route-outcome requirements;
- strict expected-block and preregistered-hash analysis.

Before any counted experiment, run the focused suite, full suite, fixture-only
dry matrix, and one synthetic theorem-to-analysis rehearsal.

## 10. Non-Goals

This change does not add:

- an online EGAB posterior;
- a learned evidence calibrator;
- a task-specific global database;
- route enforcement or sampling by EGAB;
- hierarchical Bayesian modeling;
- automatic task selection from observed treatment effects;
- a claim of universal endpoint improvement.

## 11. Paper Positioning

The novelty is not that informative priors or warm starts exist. It is the
closed theory-system-experiment chain:

```text
source reliability
-> evidence-weighted route ranking
-> frozen generalized Bayesian prior
-> downstream route adoption
-> finite-budget early-search effect
```

The paper should be presented as a theory-supported systems and empirical study,
not as a pure Bayesian inference paper.
