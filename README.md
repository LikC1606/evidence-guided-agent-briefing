# EGAB: Evidence-Guided Optimization for Autonomous Agents

EGAB is an outer optimization layer for autonomous scientific agents. It gives
an agent a short source-grounded prior, then combines it with public online
feedback so a finite experiment, compute, or fitting budget is spent on useful
search. The prior ranks untested routes; observed results decide whether to
continue or pivot.

The downstream agent remains responsible for proposing hypotheses, choosing
legal actions, executing experiments, and submitting the result. EGAB changes
the information and routing state around that loop; it does not replace the
agent, close the hypothesis space, reveal hidden answers, or claim a universal
endpoint improvement.

The package, CLI, and legacy integrations retain `EGAB` for compatibility. The
paper-facing method is Evidence-Guided Experiment Planning.

## Paper positioning

The central question is workflow efficiency under a fixed budget:

> With the same agent, task, public feedback, evaluator, seed, and budget, can
> EGAB produce more useful decisions with less wasted search?

The method has only four pieces: an optional short external prior, a three-event
current-vs-incumbent feedback window, one proposed action, and incumbent
retention. The prior is advisory and public feedback overrides it. Evidence-card
graphs, weights, decay, backoff, and candidate portfolios belong to the legacy
advisor and are not EGAB runtime components. The primary evidence is
cost-to-success, fixed-budget utility, incumbent trajectory, and decision
reliability; final endpoint scores are reported separately and only under
matched runs.

## Development Evidence

Controlled development studies provide two positive signals for the ideas that
EGAB carries into its lightweight runtime:

| Study | Matched comparison | Positive result | Claim boundary |
|---|---|---|---|
| [Hardened Yelp v3](docs/yelp-autoresearch-pilot-v3.md) | structured source-grounded cards vs. evidence-equivalent prose | `+0.663` accuracy percentage points on average; `5` wins, `1` tie, `0` losses across six balanced chronological blocks | Single-task development evidence; the native arm remained higher. |
| [ActiveSciBench-Chem v8c](docs/evidence-guided-experiment-planning-results.md) | evidence-guided planning document vs. native planning | `7/10` vs. `5/10` exact recoveries; mean RMSLE `0.1396` vs. `0.2231` | Positive development direction, not a confirmatory effect (`p=0.6499`). |

The supported takeaway is narrow: compact source-grounded structure can change
how an agent allocates experiments and, in one controlled development setting,
converted evidence into successful candidates more reliably than an equivalent
prose brief. These studies motivate the current minimal controller; they do not
establish that the current runtime or EGAB in general outperforms a full-budget
`Base` agent. That remains the primary matched evaluation target.

## Current EGAB Runtime

The paper's primary system is the lightweight feedback controller described in
[docs/minimal-egab-controller.md](docs/minimal-egab-controller.md). It wraps an
existing agent, summarizes public feedback, selects the next affordable
non-immediate-repeat action proposed by the agent, keeps the best candidate,
and uses the same evaluation budget as the baseline. A worse intermediate edit
cannot replace the incumbent, but remains active so a later edit can complete a
multi-step improvement. The quality target records cost-to-success without
ending the run early. Each proposal sees an explicit current-vs-incumbent score
and configuration contrast, so it can reverse a failed direction without
re-reading an unbounded trajectory. When provided, the same proposal also sees
one frozen `external_prior` containing at most four falsifiable recommendations
and their HTTPS sources. Only the `EGAB` arm receives this object.

### System Flow

```text
frozen external prior (EGAB only) + baseline incumbent
                         |
                         v
current candidate/score + best candidate/score + signed score delta
+ last 3 public trials + legal actions + remaining budget
                         |
                         v
same agent proposes exactly one next action and a short reason
                         |
                         v
validate allow-list, cost, immediate repeat, and adapter no-op
                         |
                         v
execute the action and observe its public score/feedback
                         |
                         v
advance current state; replace best only on a strict valid improvement
                         |
                         v
repeat to the matched budget, then return the best retained candidate
```

The external prior is frozen before the run and is never treated as ground
truth. It ranks untested routes at cold start; current public evidence overrides
it after execution. A contradicted recommendation should cause a pivot, not a
retry. Invalid, unaffordable, repeated, or malformed proposals stop the loop
without a fallback action. Because the starting baseline remains an eligible
incumbent, the returned EGAB candidate has `gain_over_baseline >= 0`, although a
strict improvement over a full-budget `Base` run remains an empirical question.

The matched arms isolate the treatment: `Base` uses the agent's native public
history, `EGAB` alone receives the external prior and compact contrastive state,
and `No-reflection` follows a fixed legal-action order. All three use the same
task, evaluator, seed, and full evaluation budget.

Run a deterministic replay with:

```bash
egab minimal-loop <input.json> --output <result.json>
```

Run the matched three-arm adapter experiment with:

```bash
egab experiment examples/minimal/egab_demo_input.json \
  --output artifacts/egab-demo
```

The first real benchmark adapter is AgentHPOBench TabMini:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_input.json \
  --output artifacts/egab-agenthpobench-tabmini-smoke
```

The bundled input uses a deterministic scripted proposer for infrastructure
smoke. Change `provider` to `codex` only when the proposal Agent and credentials
are ready; scripted smoke output is not an effectiveness result.

The real-proposer wiring smoke is also checked in:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_codex_input.json \
  --output artifacts/egab-agenthpobench-tabmini-codex-smoke
```

This validates strict proposal output, legal action decoding, and the handoff
of the external prior plus public history/incumbent state between rounds. The
checked-in TabMini prior is based on the PMLBmini low-data study and the TabMini
task definition; it is a route-ordering hypothesis, not benchmark ground truth.
This is not a paper effectiveness result; use a pre-registered multi-seed
matched study for that claim.

The older multi-component selective prior advisor and its many study commands
remain as legacy/compatibility surfaces; they are not additional components of
the minimal runtime.

## Paper Evaluation

The first matched study uses only three arms:

| Arm | Controller behavior | Purpose |
|---|---|---|
| `Base` | existing agent loop | native reference |
| `EGAB` | short external prior + online feedback, one proposal, keep-best | proposed runtime |
| `No-reflection` | the same checks and budget, default action order | reflection ablation |

Keep task, model, seed, public feedback, execution settings, and budget
identical. Report fixed-budget quality, gain over the starting baseline,
cost-to-success, and incumbent AUC. These are the only required components and
metrics for the initial paper result.

Incumbent retention guarantees that EGAB does not return a candidate worse than
the starting baseline. It cannot guarantee a strict gain over a full-budget
`Base` trajectory before evaluation; that is the primary matched empirical
hypothesis.

## Recommended Related Work

These papers are the closest methodological references for the minimal runtime.
The table distinguishes the idea EGAB keeps from the larger mechanism it omits.

| Paper | Why it is relevant to EGAB | What EGAB keeps | What EGAB deliberately omits |
|---|---|---|---|
| [PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications](https://arxiv.org/html/2409.01635v1) (Knauer et al., 2024) | Shows why low-data tabular optimization should retain a credible simple baseline and treat HPO gains as conditional. | A short, falsifiable route prior for the bundled TabMini task. | Any claim that logistic calibration or a complex model family is universally best. |
| [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) (Shinn et al., 2023) | Uses task feedback and short verbal reflection to improve later agent decisions without updating model weights. | Recent proposal reasons and observed public outcomes inform the next action. | An unbounded episodic memory or a separate reflection call. |
| [Automatic Prompt Optimization with "Gradient Descent" and Beam Search](https://ar5iv.labs.arxiv.org/html/2305.03495) (Pryzant et al., 2023) | Demonstrates that natural-language criticism can guide iterative optimization. | Directional textual feedback tied to measured results. | Beam search, bandit selection, and multiple prompt candidates. |
| [Offline Training of Language Model Agents with Functions as Learnable Weights](https://arxiv.org/abs/2402.11359) (Zhang et al., 2024) | Treats agent functions as optimizable parameters and uses downstream performance to improve an agent without changing LLM weights. | The outer optimization view and protection of the best observed result. | Function synthesis, rollback, and early stopping, which can block delayed multi-step gains in EGAB's setting. |
| [Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs](https://arxiv.org/html/2406.11695v1) (Opsahl-Ong et al., 2024) | Grounds proposals in the program, data, and downstream metric while optimizing LM pipelines. | Task-, metric-, incumbent-, and legal-action-aware proposals. | Surrogate models, stochastic minibatch search, and joint multi-module optimization. |

Recommended reading order is AgentOptimizer for the overall agent-optimization
framing, Reflexion for online feedback, PMLBmini for the external-prior example,
then ProTeGi and MIPRO for broader automatic-optimization context. EGAB's method
is intentionally the intersection of these ideas, not their combined systems:

```text
short external prior + compact online evidence + one proposal + keep-best
```

## Legacy Extension: Selective Prior Advisor

The remaining prior-advisor interfaces are retained for old studies and
optional follow-up work. They do not define the current EGAB runtime.

### Why Abstention First

Completed development studies showed that aggregate gains can coexist with a
failed mechanism: injected prior actions produced no hits, displaced successful
native actions, or consumed search opportunities before runtime withdrawal.
Recovery from wrong advice is not evidence that the advice helped.

The refactored method separates three decisions:

```text
frozen task + independent sources
        -> private candidate cards
        -> pre-execution advice eligibility
             -> NO_ADVICE: native research policy
             -> ADVISE: eligible cards only
        -> public-feedback runtime adaptation
        -> sealed endpoint audit and evaluation
```

Abstention is a valid product output. Candidate cards are never rendered when
the decision is `NO_ADVICE`.

### Legacy Contracts

- `schemas/prior_advice_decision.schema.json`: seven-gate `ADVISE` /
  `NO_ADVICE` decision.
- `schemas/prior_bundle.schema.json`: frozen sources, cards, decision, review,
  and abstention state.
- `scripts/prior_protocol.py`: deterministic validation and rendering.
- `references/abstention-first-method.md`: paper objective, hypotheses,
  benchmark rubric, experiments, analysis, and go/no-go rules.
- `references/workflow.md`: artifact order and endpoint boundary.

Legacy bundles without `advice_decision` remain readable for replay and produce
a validator warning. Every new skill output must include the decision contract.

### Legacy Quick Start

```bash
python -m pip install -e .
egab doctor
egab self-test

egab prior-render <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json --overwrite

egab prior-validate <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --manifest <task_root>/prior_manifest.json
```

All new experiments use an `autoresearch` propose-evaluate-feedback loop.
DeepScientist is retained only for explicitly requested legacy reproduction or
artifact inspection. Persistent outputs belong under `artifacts/`; endpoints
remain sealed until matched searches complete and pass audit.

### Legacy Prior Evaluation

The historical prior-advisor study uses this matched design:

| Arm | Visible intervention | Purpose |
|---|---|---|
| `NATIVE` | none | native reference |
| `ALWAYS_ADVISE` | candidate prior regardless of eligibility | unsafe default |
| `SELECTIVE_ADVISOR` | eligible advice or `NO_ADVICE` | proposed policy |
| `IRRELEVANT_PRIOR` | matched irrelevant content | attention control |

Primary outcomes are advice coverage, harm among advised tasks, conditional
benefit, total policy benefit, displaced native actions, experiment opportunity
cost, and calibration. A confirmatory cohort must be selected outcome-blind,
use task as the independent unit, and retain every negative or invalid run.

## Documentation

- Related-paper experimental protocols and direct-use assessment:
  [docs/related-work-experimental-methods.md](docs/related-work-experimental-methods.md),
  [docs/five-paper-egab-reuse-experiment-plan.md](docs/five-paper-egab-reuse-experiment-plan.md)
- Getting started: [docs/quickstart.md](docs/quickstart.md)
- Current runtime and AgentHPOBench integration:
  [docs/minimal-egab-controller.md](docs/minimal-egab-controller.md),
  [docs/agenthpobench-egab-development-v1.md](docs/agenthpobench-egab-development-v1.md)
- Complete skill, paper, method, and experiment design:
  [docs/skill-paper-method-and-experiment-design.md](docs/skill-paper-method-and-experiment-design.md)
- Method and claim boundaries: [docs/paper-draft.md](docs/paper-draft.md),
  [docs/PAPER_STORYLINE.md](docs/PAPER_STORYLINE.md),
  [docs/PAPER_GAPS_AND_NEXT_STEPS.md](docs/PAPER_GAPS_AND_NEXT_STEPS.md),
  [docs/paper-story-lock.md](docs/paper-story-lock.md),
  [docs/paper-claim-ledger.md](docs/paper-claim-ledger.md)
- Confirmatory protocol: [docs/confirmatory-protocol-v1.md](docs/confirmatory-protocol-v1.md)
- Vectorization sealed endpoint procedure and results:
  [docs/vectorization-endpoint-scoring.md](docs/vectorization-endpoint-scoring.md),
  [docs/vectorization-endpoint-results.md](docs/vectorization-endpoint-results.md)
- Hardened Yelp pilot: [docs/yelp-autoresearch-pilot-v2.md](docs/yelp-autoresearch-pilot-v2.md)
- Hardened Yelp v3 preregistration: [docs/yelp-autoresearch-v3-preregistration.md](docs/yelp-autoresearch-v3-preregistration.md)
- Hardened Yelp v3 results: [docs/yelp-autoresearch-pilot-v3.md](docs/yelp-autoresearch-pilot-v3.md)
- Method card: [references/egab-method-card.md](references/egab-method-card.md)
- CLI and collaborator guides: [docs/cli-reference.md](docs/cli-reference.md),
  [docs/collaborator-handoff.md](docs/collaborator-handoff.md)

## Legacy Surface

Frozen studies and old consumers may still use `NO_BRIEF`, `FREE_TEXT_BRIEF`,
`VERIFIED_POLICY_BRIEF`, `policy_ir.json`, `agent_brief.md`, and commands such
as `egab protocol`, `egab arm-artifacts`, `egab prior-pilot`, `egab prior-power`,
`egab prior-runtime`, `egab prior-feedback`, `egab prior-study`,
`egab prior-workspace-audit`, `egab prior-cohort`, `egab prior-freeze`,
`egab prior-confirmatory`, `egab prior-endpoints`, and `egab prior-gate`.
These interfaces support replay; they do not define the new primary method.

Historical design material remains in
[docs/project-initiation-report.md](docs/project-initiation-report.md),
[docs/evidence-to-policy-compiler.md](docs/evidence-to-policy-compiler.md), and
[docs/experiments/t3-gpt55-strict/README.md](docs/experiments/t3-gpt55-strict/README.md).

## Development

```bash
python -m pytest tests/test_prior_protocol.py -q
python /workspace/.codex/skills/.system/skill-creator/scripts/quick_validate.py .
make release-check
```

Licensed under Apache-2.0.
