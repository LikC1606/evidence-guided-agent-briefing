# EGAB V4 Executable Route Menu Design

Status: selected idea design, pending user review. This document does not authorize implementation or a counted campaign.

## Objective

Create the smallest general EGAB treatment that can change an agent's scientific action choice, not merely improve post-run auditability. The treatment must compile evidence-backed route advice into a small executable action menu, let the agent check its own route-action consistency before one final submission, and let the runner independently recompute the same result from frozen output.

The real target remains early-budget endpoint performance under a frozen matched-arm experiment. Compatibility is a mechanism metric, not a replacement endpoint.

Hard constraints:

- no critic, supervisor, extra model call, retry, prompt repair, or endpoint-aware controller;
- no hidden labels, private metrics, evaluation examples, or prior counted endpoint outcomes in treatment artifacts;
- no task vocabulary in the generic EGAB checker;
- no mutation of the immutable v1/v2/v3 packages or campaigns;
- preserve endpoint scoring for a valid submission even when policy compliance fails;
- support DeepScientist and AutoResearch through the same contract.

## Current Board

The v2 policy made evidence IDs, route IDs, guards, pivots, and exceptions inspectable, but its route set mixed control statements with executable choices. For example, `route-001` is a general candidate rule and `route-005` is a pivot rule, while only the middle routes describe concrete symbolic action families.

The counted v2 development campaign was negative and incomplete. Declared policy adoption was high, but opaque route IDs did not establish which concrete strategy was submitted. V3 repaired that measurement gap with canonical action IDs and independent frozen-output recomputation.

V3 is still not a new treatment. Its policy IR, agent brief, program, starter strategy, reviewed memo, and evidence registry are byte-identical to v2. Action binding proves trace-to-output identity but does not make route advice more precise or change the agent's route selection.

The unresolved contradiction is therefore:

> The policy is evidence-grounded and structurally auditable, yet the agent can still select a broad or control-level route and submit an action whose scientific relationship to that route is too weak to guide behavior.

## Related Work Boundary

The selected route is informed by four nearby lines:

- ReAct and Reflexion show that explicit trajectories and feedback can alter agent action selection, but they do not bind evidence-backed policy routes to frozen scientific actions [1, 2].
- Process supervision evaluates intermediate reasoning steps, but its main result is a trained verifier for mathematical reasoning rather than a task-adapter contract for scientific agents [3].
- LMQL constrains language-model outputs through a programming abstraction; it establishes that declarative constraints can remain lightweight, but it mainly controls generation structure [4].
- AgentSpec, VIGIL, and ContextCov compile natural-language rules into executable runtime checks for agent safety or repository constraints [5-7]. They are the closest mechanism overlap. EGAB's narrower contribution is evidence-provenanced scientific route control, independent action binding, and matched-arm evaluation of early-budget research performance.
- AutoManual learns structured rules from environment interaction [8]. EGAB instead freezes rules from reviewed external evidence before downstream endpoint execution, which avoids treatment contamination from counted outcomes.
- The AI Scientist and Agent Laboratory provide relevant downstream scientific-agent settings, but do not isolate evidence-to-policy compilation as the treatment [9, 10].

This is an `incremental but valuable` route, not a claim that executable agent rules are unprecedented.

## Considered Approaches

### 1. Human-readable route labels only

Replace opaque IDs with names such as `ratio-first` and ask the agent to stay consistent.

Advantages: minimal code and prompt cost.

Rejection: the relationship remains narrative and cannot be independently recomputed. It repeats the central v2 failure in a more readable form.

### 2. Executable route menu with task-adapter action tags

Separate control rules from selectable routes. Each selectable route carries evidence-linked constraints over public action tags produced by a task adapter. Give the agent a deterministic public preflight helper and independently audit frozen output.

Advantages: behavior-changing, machine-checkable, no extra model call, and general through the existing adapter boundary.

Decision: selected.

### 3. Critic or supervisor agent

Ask a second model to judge whether the selected route matches the submitted action and revise it when needed.

Rejection: adds cost, latency, model variance, retry semantics, and a new causal component. It conflicts with the requirement to keep EGAB simple and makes attribution harder.

## Selected Mechanism

V4 introduces an opt-in executable route menu. It changes only the verified-policy treatment; legacy and free-text paths retain their existing contracts.

### Separate controls from actions

`decision_protocol` continues to hold candidate, guard, selection, incumbent, pivot, and uncertainty rules. These rules are not selectable route IDs.

Only route entries with an `action_constraints` object are selectable. A trace that selects a control statement is noncompliant.

### Adapter-owned action tags

Each task adapter exposes a finite public vocabulary and derives a sorted set of tags from one valid action. The generic core treats tags as opaque strings.

For the external symbolic adapter, example tags are:

- `family:ratio`;
- `family:rational`;
- `transform:log`;
- `structure:additive`;
- `terms:small`.

The adapter owns these meanings. Symbolic names never enter the generic checker.

### Evidence-linked route constraints

Each selectable route declares a small set contract:

```json
{
  "route_id": "route-003",
  "route": "Compare product and ratio before broader rational search.",
  "supporting_evidence_ids": ["E_AIF_2019"],
  "action_constraints": {
    "contract_version": "egab.route_action_constraints.v1",
    "adapter_id": "external_symbolic.strategy-tags.v1",
    "require_any": [
      "family:product",
      "family:ratio",
      "family:rational"
    ],
    "require_all": [],
    "forbid": [],
    "exception_required_for_any": ["family:rational"]
  }
}
```

The four generic operations are intentionally limited:

- `require_any`: at least one listed tag must be present;
- `require_all`: every listed tag must be present;
- `forbid`: no listed tag may be present;
- `exception_required_for_any`: the action is permitted only when the trace contains an evidence-linked exception.

There is no general expression language, temporal logic, SMT solver, or arbitrary code execution in v4.

### Compilation boundary

The generic compiler accepts route text, evidence IDs, and a selected adapter. The adapter supplies:

```python
action_vocabulary() -> set[str]
compile_route_constraints(route: dict[str, object]) -> dict[str, object] | None
describe_actions(frozen_output: object) -> dict[str, set[str]]
```

`compile_route_constraints` may use task vocabulary, but it lives only in the adapter. It must return `None` for control statements or unsupported prose instead of inventing a broad constraint. Every emitted tag must resolve against the adapter vocabulary, and every selectable route must retain at least one supporting evidence ID.

For the first symbolic implementation, exact family names and evidence-grounded qualifier phrases in the reviewed memo are sufficient. Unsupported semantic claims cause abstention at compile time.

### Agent preflight

The verified-policy workspace exposes one deterministic helper command. After choosing a route and finalizing `strategy.json`, the same agent runs:

```text
python route_action_check.py --policy-ir policy_ir.json --route-id <id> --strategy strategy.json --public-manifest public/manifest.json
```

The helper returns, per decision unit:

- canonical `selected_action_id`;
- sorted public action tags;
- compatibility status;
- whether an evidence-linked exception is required.

The agent may change its route or strategy within the same original session before writing final outputs. This is one-pass deliberation, not an external retry. The runner never repairs the output.

### Frozen independent audit

After the framework exits, the runner freezes strategy and trace first. It then:

1. recomputes the action ID and tags from frozen `strategy.json`;
2. resolves the selected route against frozen `policy_ir.json`;
3. checks route constraints and any required exception;
4. writes a frozen compatibility audit;
5. scores the endpoint independently.

The report adds:

- `route_action_status`: `not_required`, `missing`, `invalid`, `incompatible`, `exception_required`, or `compatible`;
- checked, compatible, and exception counts;
- violation codes with unit and route IDs;
- aggregate compatibility and deferred-action rates.

## Framework Behavior

DeepScientist and AutoResearch receive the same behavioral instruction and helper contract. Their orchestration remains unchanged.

- `VERIFIED_POLICY_BRIEF`: must select only executable route IDs, run the helper, and resolve incompatibility before final submission or record a grounded exception.
- `FREE_TEXT_BRIEF`: keeps the evidence-matched prose and v3 action binding, but receives no executable route menu. Its local prose-derived route labels remain non-policy labels.
- `NO_BRIEF`: remains available for paper-scale total-effect ablation, not for the first two-arm development screen.

No framework gets private feedback, a different run budget, or an extra model call.

## Falsifiable Claim

Core hypothesis:

> Relative to evidence-matched prose, an evidence-provenanced executable route menu increases valid route-to-action compatibility and improves early-budget cumulative solved performance by preventing broad, control-level, or deferred actions from being selected without an explicit exception.

Strongest alternative hypothesis:

> The v2 deficit came from wrong problem diagnosis rather than route-action ambiguity. V4 will improve compatibility metrics without improving the endpoint.

Anti-win condition:

> A high compatibility rate with no positive AUC effect is not a successful treatment result. It means the system made policy execution cleaner without improving scientific decisions.

## Minimal Validation

Implementation does not authorize a campaign. It must first pass uncounted gates:

1. Generic set-constraint tests contain no symbolic vocabulary.
2. The symbolic adapter maps every valid strategy row to deterministic tags and rejects invalid rows.
3. Control statements cannot be selected.
4. Compatible, incompatible, and exception-required cases are independently recomputed from frozen output.
5. The public helper and frozen runner agree for every development starter unit.
6. A compliance failure never changes a separately valid endpoint score.
7. V1, v2, and v3 packages and campaign hashes remain unchanged.
8. One uncounted smoke per framework produces a valid action-bound, route-compatible trace without retry.

The first counted screen, if separately authorized, remains the complete two-framework, two-arm, two-round development matrix. It is a screening experiment, not paper-scale evidence. Promotion requires:

- all eight jobs terminal and auditable;
- zero hidden-access and model-contract violations;
- no invalid-submission increase;
- route-action compatibility above the predeclared threshold in the verified arm;
- positive AUC2 effect overall;
- nonnegative AUC2 effect in each framework;
- no runtime regression large enough to erase the early-budget benefit.

If compatibility improves but the endpoint does not, stop this mechanism family rather than adding a critic or more rounds.

## Code Surface

The intended implementation is localized:

- a new generic route-action constraint module;
- one opt-in policy IR schema version;
- extensions to the existing symbolic action adapter;
- compiler support that delegates semantic mapping to adapters;
- existing decision audit, package identity, framework prompt, and frozen-run audit boundaries;
- focused compatibility, package, adapter, and legacy regression tests.

No evaluator, benchmark data, scorer, search executor, or analysis metric definition changes.

## Non-Goals

- proving that an evidence-backed route is optimal;
- checking whether an agent's public-data diagnosis is scientifically true;
- arbitrary rule languages or task code in the generic checker;
- runtime blocking after the agent exits;
- endpoint-based policy repair;
- automatic retries or selective reruns;
- adding more agents;
- launching development or evaluation runs during implementation.

## References

1. Yao, S. et al. "ReAct: Synergizing Reasoning and Acting in Language Models." arXiv:2210.03629 (2022). https://arxiv.org/abs/2210.03629
2. Shinn, N. et al. "Reflexion: Language Agents with Verbal Reinforcement Learning." arXiv:2303.11366 (2023). https://arxiv.org/abs/2303.11366
3. Lightman, H. et al. "Let's Verify Step by Step." arXiv:2305.20050 (2023). https://arxiv.org/abs/2305.20050
4. Beurer-Kellner, L., Fischer, M., and Vechev, M. "Prompting Is Programming: A Query Language for Large Language Models." PACMPL 7, PLDI (2023). https://doi.org/10.1145/3591300
5. Wang, H., Poskitt, C. M., and Sun, J. "AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM Agents." arXiv:2503.18666 (2025). https://arxiv.org/abs/2503.18666
6. Li, Y. et al. "VIGIL: Runtime Enforcement of Behavioral Specifications in AI Agent Skills." arXiv:2606.26524 (2026). https://arxiv.org/abs/2606.26524
7. Sharma, R. K. "ContextCov: Deriving and Enforcing Executable Constraints from Agent Instruction Files." arXiv:2603.00822 (2026). https://arxiv.org/abs/2603.00822
8. Chen, M. et al. "AutoManual: Constructing Instruction Manuals by LLM Agents via Interactive Environmental Learning." arXiv:2405.16247 (2024). https://arxiv.org/abs/2405.16247
9. Lu, C. et al. "The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery." arXiv:2408.06292 (2024). https://arxiv.org/abs/2408.06292
10. Schmidgall, S. et al. "Agent Laboratory: Using LLM Agents as Research Assistants." arXiv:2501.04227 (2025). https://arxiv.org/abs/2501.04227
