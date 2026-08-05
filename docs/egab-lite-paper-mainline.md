# EGAB-Lite Paper Mainline

EGAB-Lite tests one claim: a source-grounded Bayesian prior supplied once at
task start can improve the early finite-budget decisions of an otherwise
unchanged research agent.

## Minimal System

1. Freeze the task, public data, metric, budget, and hidden evaluator.
2. Retrieve papers that define one transferable scientific property and freeze
   exact, locally verifiable passages.
3. Estimate the property probability only from a separately frozen cohort of
   comparable, target-disjoint task outcomes.
4. Abstain if the literature direction and empirical calibration direction
   disagree, or if either source is not admissible.
5. Give the admitted brief to DeepScientist or AutoResearch before its first
   proposal, then let the agent search an open action space.

The prior brief contains exactly one uncertain scientific property:

- the true and false states;
- `p(true)` and `p(false)`;
- a source-grounded scientific property definition;
- observable predictions for both states;
- scope and falsification conditions;
- source identifiers and exact evidence locators.

The brief contains no algorithm, candidate list, route menu, ranking, or
controller proposal. The probability is delivered directly. It is never
converted to a sampled true/false state and is not updated during the run.

## Prior Validity

Literature and probability calibration are different evidence roles. Literature
defines the property, its scope, its two states, and its observable consequences.
Every cited quote must match an exact character span in the frozen local source.
Paper support counts never become probability observations.

Probability observations must be prospectively defined, matched to the target
context, target-disjoint, and exhaustively coded as `true`, `false`, or
`unknown`. They are outcomes from comparable historical tasks under one fixed
diagnostic. Related task families are clustered before a Beta-Bernoulli estimate
is computed. Their identities and outcomes remain controller-private.

A prior is rejected when it has target leakage, summary-only citations,
unresolved scope mismatch, fewer than five independent task families, unstable
leave-one-family-out direction, or disagreement between the literature and
empirical directions. Leave-one-family-out Brier score is only a robustness
diagnostic; it cannot establish transport to the new target.

## Experiment

The main experiment has three arms:

| Arm | Agent-visible startup context | Purpose |
|---|---|---|
| `NATIVE` | Task only | Native cold start |
| `EVIDENCE_ONLY` | Task plus the frozen raw sources | Retrieval control |
| `LITERATURE_PRIOR` | The same sources plus the compiled prior brief | EGAB treatment |

The primary contrast is `LITERATURE_PRIOR - EVIDENCE_ONLY`. It tests whether
turning sources into a usable startup prior helps beyond merely exposing the
same literature. `LITERATURE_PRIOR - NATIVE` measures the complete system.

`UNIFORM_PRIOR` is an optional ablation for later use. It may isolate the effect
of the numeric probability from the property wording, but it is not required to
establish the first system result.

Arm order is randomized within replicate blocks. All arms use the same model,
framework, workspace, public data, editable files, model-call budget, and hidden
evaluator. A failed cell invalidates its complete block rather than being
selectively omitted.

The first prospective pilot is one round with at least three complete blocks.
The main result uses at least eight complete blocks and two rounds. The primary
outcome is benchmark-native round-1 quality. Best-so-far area, final quality,
runtime, tokens, invalid-run rate, source use, and prior acceptance or rejection
are secondary outcomes.

## Explicit Non-Goals

The paper mainline does not use:

- sampled predictive states;
- fixed or controller-generated candidates;
- candidate reranking;
- changed-argmax admission gates;
- agent-generated `p=0.5` counterfactual optima;
- online or living-prior updates.

Those mechanisms may remain as historical ablations, but they cannot determine
task admission or be described as the current EGAB treatment.

## Current Status

The preregistered LLM-SRBench `bio_pop_growth` campaign passed its frozen success
rule. Literature Prior beat Native on first-round hidden OOD NMSE in all `12/12`
task-framework blocks and beat Evidence Only in all `11/11` estimable blocks.
Mean paired log10 gains were `0.7691` and `0.7931`, respectively. Six-task
cluster-bootstrap 95% intervals were `[0.0463, 1.5901]` and
`[0.0051, 1.5482]`; all six task-cluster effects had the positive direction for
both comparisons. Both DeepScientist and AutoResearch reproduced the direction.

The intervention changed the first equation family relative to both valid
control arms in `9/11` evaluable blocks while preserving an open equation-program
space. The result therefore supports the intended mechanism: a frozen,
literature-calibrated property prior can improve the first hypothesis and early
finite-budget search without supplying a candidate list.

The claim remains narrow. Large mean effects were concentrated in two tasks,
median effects were small, and round-2 final performance was not consistently
better than Evidence Only. The campaign covers one scientific domain, six
tasks, two frameworks, and one nominal model. Independent-domain replication is
still required before claiming a broad research-agent benefit. The frozen
protocol and result receipts are in
[`results/llm-srbench-bpg-confirmatory-v2/`](../results/llm-srbench-bpg-confirmatory-v2/README.md).

Earlier SICK sampled-state and UCR Yoga direct-probability runs remain negative
diagnostics. They used treatment contracts that the current system rejects,
including one-sided source-family calibration or paper counts as Bernoulli
outcomes; they are not combined with the confirmatory BPG estimate.
