# EGAB Dynamic Task-Belief Design

> The claim-linked candidate-generation protocol in this document is
> superseded for main experiments by
> `2026-07-14-egab-open-hypothesis-prior-reranking.md`. Keep this document as a
> record of the earlier design and its online-update machinery, not as the
> current launch contract.

## 1. Status And Scope

This specification defines the next paper mainline for EGAB. It supersedes the
finite route-probability model as the claimed general mechanism. Existing frozen
route-prior artifacts remain historical prototypes and may be retained as
baselines, but they must not be presented as the final open-ended formulation.

The design is intentionally narrow. EGAB will:

1. acquire and freeze external sources when a task is first encountered;
2. compile a small set of source-grounded, falsifiable mechanism claims;
3. assign conservative task-local applicability priors to those claims;
4. update applicability beliefs from attributable downstream experiments; and
5. expose a bounded belief packet during downstream hypothesis formation.

EGAB will not enumerate the research action space, choose experiments, rank all
possible routes, rewrite source reliability, or replace the downstream research
agent's decision policy.

## 2. Core Modeling Correction

The earlier design placed a probability distribution over a finite menu of
research routes. That is not a faithful model of an open-ended research agent:
the action space is generated during the quest and is effectively unbounded.

The Bayesian object is instead the unknown task mechanism:

```text
theta = which source-grounded mechanisms and conditions apply to this task
```

External evidence defines an initial task belief:

```text
p_0(theta | E)
```

The downstream agent may choose any experiment `a_t` from an open action space.
An experiment produces an observation `y_t`, after which EGAB updates only the
task-local belief state:

```text
p_{t+1}(theta) proportional to p_t(theta) * evidence(y_t | a_t, theta)
```

The implementation uses a conservative generalized-Bayesian update because the
scientific-agent setting does not provide a justified complete generative
likelihood. The paper must not describe this as an exact classical posterior.

## 3. Paper Claim

The primary claim is:

> Source-grounded priors over task-mechanism applicability can improve the
> finite-budget hypothesis formation of autonomous research agents when the
> beliefs are calibrated, updated only by attributable experiments, and used as
> non-exclusive decision evidence rather than as a closed route policy.

The mechanism chain is:

```text
frozen local evidence
-> falsifiable mechanism claims
-> conservative task-applicability prior
-> claim-linked experiment
-> task-local belief update
-> posterior belief packet
-> next-round hypothesis formation
```

The paper does not claim that external knowledge always helps, that arbitrary
agent actions have known probabilities, or that improved belief calibration
guarantees improved downstream optimization.

## 4. Claim Contract

Each task package contains between 5 and 10 mechanism claims. A valid claim is
atomic enough to test, scoped enough to avoid unrestricted transfer, and linked
to immutable source locators.

Required claim fields are:

```json
{
  "claim_id": "C003",
  "statement": "Residual-scale imbalance is a primary optimization bottleneck.",
  "scope_conditions": ["PINN", "short-budget optimization"],
  "predicted_observation": "normalization decreases validation L2RE",
  "metric_direction": "decrease",
  "source_ids": ["S002", "S005"],
  "source_reliability": 0.82,
  "initial_task_applicability": 0.64
}
```

The compiler must reject claims that:

- are recommendations without a falsifiable predicted observation;
- combine multiple independently testable mechanisms;
- omit scope conditions or source locators;
- merely restate a task objective;
- depend on hidden evaluator information; or
- cannot be tested through the downstream task's allowed edit surface.

## 5. Two Kinds Of Confidence

`source_reliability` and `task_applicability` have different semantics.

`source_reliability` records the frozen quality of the supporting source and its
locator. A downstream task result must never modify it.

`task_applicability` records whether the source-grounded mechanism appears to
apply in the current task and regime. It begins as a conservative prior and may
change after attributable experiments.

This separation prevents one failed task experiment from being misrepresented
as evidence that a published source is globally unreliable.

## 6. Initial Applicability Prior

For claim `j` and supporting evidence item `e`, the compiler records:

- task relevance `t_ej` in `[0, 1]`;
- frozen source reliability `rho_e` in `[0, 1]`;
- scope match `a_ej` in `[0, 1]`; and
- directional support `d_ej` in `[-1, 1]`.

The evidence score is:

```text
w_ej = t_ej * rho_e * a_ej
S_j = sum_e(w_ej * d_ej) / (1 + sum_e(w_ej))
p_j,0 = sigmoid(kappa * S_j)
```

`kappa` is globally preregistered. The result is clipped to `[0.25, 0.75]` so
literature cannot create a near-certain task belief before any task-local test.
If no applicable evidence remains after audit, the prior is `0.5`.

The compiler may use an LLM to extract bounded assessments, but the transform
from assessments to probability is deterministic and versioned.

## 7. Downstream Integration

### 7.1 Native-First Hypothesis Formation

The downstream idea stage uses two passes:

1. The agent sees the baseline and its own experiment history and writes two
   native hypotheses without the current EGAB packet.
2. The agent writes exactly one additional hypothesis. In EGAB arms it receives
   the bounded belief packet and may use it to add or revise an
   evidence-informed hypothesis. In `NATIVE` it receives a schema-matched empty
   control packet and writes a third native hypothesis.

The agent's PI or native decision controller selects the experiment using its
existing idea gate. EGAB does not rank candidates, enforce a claim, or delete a
native hypothesis.

All arms use the same number of model calls, the same candidate count, and the
same maximum packet-token budget. Packet serialization and fixed control text
are shared; only the preregistered treatment content differs.

### 7.2 Hypothesis Registration

Before execution, the selected hypothesis must be registered as either:

- `claim_linked`, with exactly one `primary_claim_id`; or
- `native_unlinked`, when it does not directly test an EGAB claim.

A claim-linked registration also freezes:

- predicted metric direction;
- metric key;
- falsification threshold;
- baseline or incumbent reference;
- allowed edit surface; and
- the reason the experiment isolates the primary claim.

Secondary claim references may be recorded for provenance but receive no update
in the first implementation.

Attribution is audited from the frozen hypothesis registration and code diff
before the evaluator metric is revealed. The controller marks an experiment
non-attributable when the primary mechanism is not isolated; the observed result
cannot be used to reverse that judgment.

### 7.3 Update Boundary

The update occurs only after a valid main experiment is durably recorded and
before the next decision or idea pass consumes an EGAB packet. The downstream
agent's normal findings memory remains enabled in all arms.

For DeepScientist, this boundary is:

```text
artifact.record_main_experiment
-> EGAB observation validation and belief update
-> decision / next idea pass
```

For AutoResearch, the equivalent boundary is after evaluator output is frozen
and before the next `program.md` round is prepared.

## 8. Observation And Update Contract

A valid observation contains:

```json
{
  "round": 4,
  "hypothesis_id": "H004",
  "primary_claim_id": "C003",
  "metric_key": "validation_l2re",
  "metric_before": 0.759,
  "metric_after": 0.681,
  "metric_direction": "decrease",
  "noise_threshold": 0.012,
  "outcome_score": 1.0,
  "attributable": true
}
```

The evaluator converts a direction-normalized metric delta into a bounded score
`s_t` in `[-1, 1]`. Deltas inside the preregistered noise threshold map to zero.

For an attributable observation testing claim `j`:

```text
logit(p_j,t+1) = clip(
    logit(p_j,t) + eta * s_t,
    logit(0.05),
    logit(0.95)
)
```

`eta` is globally preregistered and shared across tasks. The first pilot default
is `0.5`; sensitivity values are diagnostic and may not replace the primary
setting after results are observed.

No update is permitted when:

- the experiment did not execute successfully;
- the required metric is missing or non-finite;
- the implementation changed multiple primary mechanisms;
- the metric or threshold changed after launch;
- the experiment used hidden test information; or
- the hypothesis was registered as `native_unlinked`.

OOM, timeout, controller failure, and invalid code remain downstream execution
outcomes but are not scientific evidence against a mechanism claim.

## 9. Belief Packet

The packet shown during the second hypothesis pass contains at most:

- two high-support, task-relevant claims;
- two high-uncertainty, task-relevant claims; and
- one currently contradicted but still relevant claim.

Every displayed claim includes its statement, scope, current applicability,
uncertainty/status, predicted observation, and source locators. It must not
contain imperative route language such as "must use" or "only try".

Claims are never deleted because their posterior is low. Retrieval balances
support, uncertainty, contradiction, and current task relevance so that the
packet does not collapse into repeated presentation of one favored mechanism.

## 10. Durable Artifacts

Each task run produces immutable, append-only artifacts:

```text
evidence_snapshot/
claims.json
claim_audit.json
belief_states/round_000.json
hypotheses/HNNN.json
observations/round_NNN.json
belief_updates/round_NNN.json
belief_packets/round_NNN.json
belief_history.jsonl
```

Each belief update binds to hashes of:

- the frozen evidence snapshot;
- the claim contract;
- the previous belief state;
- the hypothesis registration;
- the evaluator and metric contract; and
- the observed experiment artifact.

History is append-only. Resume may read terminal artifacts but may not silently
recompute, overwrite, or retry an update.

## 11. Experimental Design

The main four arms are:

| Arm | Correct local evidence | Belief packet | Task-local update |
| --- | --- | --- | --- |
| `NATIVE` | no | no | no |
| `STATIC_EGAB` | yes | initial beliefs | no |
| `DYNAMIC_EGAB` | yes | current beliefs | yes |
| `SHUFFLED_DYNAMIC` | mismatched | current beliefs | yes |

All arms preserve the same downstream model, agent memory, budget, evaluator,
seeds, edit surface, failure policy, and public feedback. Shuffled evidence is
selected and frozen before treatment execution.

Primary comparisons are:

- `STATIC_EGAB - NATIVE`: value of source-grounded task beliefs;
- `DYNAMIC_EGAB - STATIC_EGAB`: value of task-local correction; and
- `DYNAMIC_EGAB - SHUFFLED_DYNAMIC`: value of matched knowledge under the same
  update mechanism.

The dynamic arm is not successful merely because it differs from static EGAB.
It must improve both belief quality and downstream finite-budget behavior.

## 12. Metrics

### 12.1 Mechanism Metrics

- claim grounding and locator correctness;
- proportion of experiments validly attributable to one primary claim;
- direction prediction accuracy;
- Brier score for claim-linked outcomes;
- change in predictive score after belief updates;
- recovery rate from contradicted priors;
- belief entropy and repeated-packet rate;
- native versus evidence-informed hypothesis coverage; and
- hypothesis-family diversity.

Naturally selected experiments create selection bias. Calibration measured only
on those experiments is therefore a process diagnostic, not an unbiased global
estimate. A later confirmatory study may add preregistered held-out claim probes,
but they are not required for the first system pilot.

For direction accuracy and Brier score, the pre-experiment applicability
`p_j,t` is the predicted probability that the registered directional prediction
will be confirmed beyond the noise threshold. Positive `s_t` maps to target
`1`, negative `s_t` maps to target `0`, and neutral outcomes are reported
separately rather than forced into either class.

### 12.2 Downstream Metrics

- best-so-far AUC through rounds 3, 5, and 10;
- rounds to a preregistered task target;
- final best metric;
- valid improvement count;
- duplicate, invalid, and failed experiment count; and
- improvement per wall time and model token.

Primary completeness excludes diagnostic arms but does not exclude failed
counted rounds.

## 13. Validation Sequence

### Stage A: Contract And Synthetic Validation

Test deterministic compilation, bounds, append-only updates, neutral outcomes,
contradictory observations, malformed metrics, and resume behavior. Synthetic
sequences must demonstrate that a misspecified prior can recover without
changing frozen source reliability.

### Stage B: Single-Task Mechanism Pilot

Use opt-for-PINNs because it has fast evaluation and source-grounded optimization
mechanisms. Human-audit 5 to 8 compiled claims, then run an uncounted six-round
canary to verify claim registration, attribution, update timing, and downstream
context isolation.

### Stage C: Small Four-Arm Pilot

Run two seeds, four arms, and eight rounds. This stage tests whether the mechanism
produces any joint signal in belief quality and early best-so-far AUC before a
larger campaign is authorized.

### Stage D: Confirmatory Expansion

Expand to multiple tasks and both downstream frameworks only after Stage C
passes its preregistered gate. Expansion uses a new immutable pilot contract;
Stage C outcomes may justify go/no-go but may not change metrics or definitions.

## 14. Go/No-Go Gates

Do not expand when any of the following holds:

- fewer than 70% of intended claim-linked experiments are attributable;
- correct and shuffled evidence have indistinguishable prior diagnostics;
- most posterior movement is caused by execution failures or metric noise;
- dynamic packets reduce native hypothesis diversity materially;
- belief prediction improves without any downstream efficiency signal;
- downstream metrics improve without corresponding belief-mechanism evidence; or
- two eligible tasks show no directionally consistent early-AUC signal.

These are scientific stopping rules, not implementation bugs to repair after
treatment results are known.

## 15. Simplicity Constraints

The first implementation explicitly excludes:

- a general knowledge graph;
- correlations among claims;
- multi-claim credit assignment;
- learned embedding models;
- online web retrieval after evidence freeze;
- a route sampler or route-enforcement controller;
- exact Bayesian likelihood claims;
- automatic posterior hyperparameter tuning; and
- cross-seed or cross-arm sharing of task-local posterior states.

Independent Bernoulli-style applicability beliefs are an approximation. Their
value is that each update is inspectable and falsifiable. More expressive belief
models are justified only if this minimal mechanism first produces credible
evidence.

## 16. Paper Positioning

EGAB-Belief is an external, source-auditable task-belief layer for open-ended
research agents. It differs from retrieval-only systems because evidence is
compiled into falsifiable task beliefs and experimentally updated. It differs
from Bayesian optimization because it does not define or optimize a closed
action space or surrogate objective. It differs from agent memory because source
reliability, task-local applicability, experiment attribution, and update
lineage have explicit contracts.

The contribution is not a universal Bayesian model of scientific discovery. It
is a controlled mechanism for testing whether external scientific knowledge can
provide useful initial task beliefs, whether experiments can correct those
beliefs, and whether the resulting belief state improves finite-budget research
behavior without narrowing the agent's action support.

## 17. Theoretical Deliverable

Let the latent task-belief state be `theta in {0, 1}^J`, with a factorized
initial measure:

```text
P_0(theta) = product_j Bernoulli(theta_j; p_j,0)
```

An attributable experiment for primary claim `j_t` induces a bounded
generalized loss whose signed evidence is `s_t`. When the total loss decomposes
over the tested claim, the log-odds update in this specification is the
factorized generalized-Bayesian/Gibbs update.

For bounded losses, the paper will prove or directly instantiate the standard
exponential-weights/PAC-Bayes comparison form:

```text
sum_t E_{P_t}[loss_t]
<= sum_t E_Q[loss_t] + KL(Q || P_0) / eta + eta * T * C
```

for any fixed comparator belief distribution `Q` and a loss-bound constant
`C`. This supports three scoped statements:

1. a better initial task belief reduces the prior-complexity term
   `KL(Q || P_0)`;
2. sequential observations can correct a misspecified but non-degenerate prior;
3. conservative prior and posterior caps prevent zero support and irreversible
   certainty.

The theorem concerns belief prediction loss. It does not prove that an arbitrary
LLM agent will use the belief state optimally or that downstream task metrics
must improve. That second link is the empirical question tested by the matched
agent experiment. The research action space may remain open because it does not
appear as the support of `P_0`.
