# Evidence-to-Policy Compiler

## Motivation

Research agents often receive literature context as free text. Free text can be useful, but it is difficult to audit, hard to compare across ablation arms, and easy to over-interpret as endpoint evidence.

EGAB reframes evidence-guided briefing as a compiler problem. The input is not only retrieved evidence, but also a researcher- or literature-derived hypothesis about which routes are promising, risky, or invalid. The output is a structured policy that can be verified, isolated by arm, and measured through downstream agent behavior.

This formulation separates prior construction from downstream execution. It allows the same autonomous research agent to be evaluated under different starting-prior conditions while holding the task, budget, seeds, and evaluator fixed.

## Problem Definition

Given:

- task context `T`
- researcher/literature insight prior `H`
- retrieved evidence pool `E`
- reviewed memo `M`
- downstream budget and benchmark contract `B`

produce:

- machine-readable policy `P`
- agent-facing execution brief `A`
- isolated arm artifacts `I`

such that:

- `P` is grounded in retained evidence IDs.
- `A` exposes the policy in concise execution language.
- `I` prevents control/treatment artifact contamination.
- downstream process and endpoint metrics can be compared under matched seeds and equal budgets.

The central intervention is `H`: a pre-run prior supplied by a researcher, a systematic literature synthesis, or both. EGAB does not assume that `H` is correct. It makes `H` explicit, reviewable, and testable as a factor that may change the trajectory of budgeted autonomous search.

## Compiler Inputs

### Task Context

`task_context.json` or equivalent project context defines:

- objective
- benchmark
- metric
- allowed edits
- forbidden edits
- budget
- resource limits
- success rule

### Evidence Pool

The evidence pool contains retained scholarly and non-paper sources. Each retained item should have:

- stable evidence ID
- source type
- title or source path
- task-linked summary
- support, contradiction, limitation, or implementation relevance

### Reviewed Memo

`reviewed_memo_v2.md` is the review surface. It should contain:

- recommended route candidates
- route evidence
- failure-mode evidence
- metric or baseline evidence
- claim-boundary evidence
- open risks

If a model performs the review, the paper should call it proxy review or model-assisted review, not human validation.

## Compiler Outputs

### `policy_ir.json`

`policy_ir.json` is the machine-readable execution policy. It should contain:

- task and task-context anchors
- evidence cards
- route clusters
- route taxonomy
- review actions
- pivot rules
- avoid list
- known failure modes
- claim boundaries
- abstention decision
- generated-artifact pointers

Field-level semantics are defined in `docs/policy-ir-semantics.md`.

The historical `egab.policy_ir.v1` contract remains readable and is the default compiler output. Explicit `--policy-version v2` adds a required domain-neutral decision protocol: candidate rule, ordered guards, selection rule, incumbent rule, pivot rule, and uncertainty rule. Every rule has a stable ID and accepted evidence IDs; compilation fails rather than inventing an ungrounded rule.

### `decision_trace.json`

Every counted v2 arm writes `egab.decision_trace.v1` for the same task-declared decision units. The trace records candidates, guard outcomes, selected route, select/retain/pivot/abstain action, public observations, evidence IDs, and explicit exceptions. Verified-policy IDs resolve against policy IR; prose and no-brief arms use local public reasoning structure.

Trace compliance is audit-only. Invalid or noncompliant traces remain mechanism failures, while a separately valid task submission retains its endpoint metrics. The system does not repair prompts, synthesize missing traces, retry cells, or use compliance as endpoint evidence.

Opt-in action-bound packages use `egab.decision_trace.v2`. Each decision retains its policy route ID and adds `selected_action_id`, a canonical SHA-256 identity for the concrete action submitted for that unit. A public task helper computes the same identity for the agent, while the outer runner independently recomputes it from the frozen submission through a task adapter. The domain-neutral checker receives only `unit_id -> action_id`; it does not import task semantics.

Policy route adoption and action binding are separate mechanism measurements. Binding establishes consistency between the trace and final output, not scientific agreement between an action and the prose meaning of a policy route. Missing, invalid, or mismatched bindings remain audit failures and cannot rewrite endpoint status or metrics.

### `agent_brief.md`

`agent_brief.md` is the downstream-agent surface. It translates `policy_ir.json` into compact execution guidance:

- task objective
- preferred route
- evidence-to-context fit
- allowed alternatives
- metric and baseline contract
- risk controls
- claim restrictions
- round policy

### Arm Artifacts

EGAB uses isolated arm artifacts:

- `NO_BRIEF`: no EGAB artifact may be mounted.
- `FREE_TEXT_BRIEF`: prose evidence only; no policy IR.
- `VERIFIED_POLICY_BRIEF`: `agent_brief.md` plus `policy_ir.json`.

`artifact_hashes.csv` records expected mounted artifacts and expected artifact hashes.

## Compilation Stages

1. **Context grounding**: read task context, benchmark contract, and project constraints.
2. **Insight-prior grounding**: record researcher hypotheses, literature-derived route priors, prior failures, and task-boundary judgments as reviewable pre-run inputs.
3. **Evidence normalization**: map retained evidence into stable evidence IDs and task-linked summaries.
4. **Route extraction**: extract candidate research routes from reviewed memo sections.
5. **Evidence attachment**: link each route to supporting evidence IDs and known failure modes.
6. **Policy construction**: emit route clusters, pivot rules, avoid list, claim boundaries, and abstention.
7. **Brief rendering**: render a compact agent-facing execution brief from the policy.
8. **Verification**: check schema, evidence references, route taxonomy, claim boundary, and artifact manifest invariants.
9. **Arm isolation**: emit arm-specific mount artifacts and deterministic artifact hashes.

## Invariants

The compiler should preserve these invariants:

- No route may be treated as endpoint proof.
- Every route priority should be linked to evidence or explicitly marked as weak.
- Claim boundaries must survive from memo to policy and brief.
- `NO_BRIEF` must not contain EGAB artifacts.
- `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` should share the same evidence fingerprint.
- `VERIFIED_POLICY_BRIEF` must mount both `agent_brief.md` and `policy_ir.json`.
- Any abstention must be explicit when no strong route is available.
- All counted v2 arms must receive the same decision-trace output contract.
- Every arm in an action-bound comparison must receive the same adapter, binding version, source artifact, and decision-trace schema identities.
- A compliance gain cannot pass promotion when endpoint performance is worse.

## Threat Model

The main experimental threats are:

- treatment artifacts leaking into control runs
- free-text brief and policy brief using different evidence pools
- model-generated memo overclaiming endpoint effects
- route priors being mistaken for benchmark evidence
- invalid downstream runs entering endpoint aggregation
- history contamination across seeds or arms

EGAB addresses these with arm manifests, evidence fingerprints, artifact hashes, verifier audits, and valid-run curation.

## Evaluation Hypotheses

### H1: Policy improves controllability

`VERIFIED_POLICY_BRIEF` should improve route adoption and reduce invalid proposals relative to `FREE_TEXT_BRIEF`.

### H2: Policy improves auditability

Policy artifacts should reduce unsupported claims, missing evidence IDs, and claim-boundary violations.

### H3: Artifact isolation improves experimental validity

Hash-checked arm artifacts should detect or prevent control/treatment contamination before endpoint aggregation.

### H4: Mechanism metrics may improve before endpoint metrics

Process metrics may show clearer signal than endpoint scores, especially in short-horizon or noisy downstream tasks.

### H5: Endpoint gains require matched downstream evidence

Any endpoint superiority claim must be based on matched-seed, equal-budget comparisons.

## Recommended Ablations

Minimum paper-facing ablation:

- `NO_BRIEF`
- `FREE_TEXT_BRIEF`
- `VERIFIED_POLICY_BRIEF`

Stronger ablation:

- `NO_BRIEF`
- `FREE_TEXT_BRIEF`
- `VERIFIED_POLICY_BRIEF`
- `IRRELEVANT_BRIEF`
- `SEARCH_ONLY`

The two diagnostic arms are generated explicitly with:

```bash
egab arm-artifacts <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

`IRRELEVANT_BRIEF` tests generic-verbosity effects. `SEARCH_ONLY` tests retrieval-only value without memo review or policy compilation.

Primary mechanism metrics:

- route adoption rate
- invalid proposal rate
- repeat failure rate
- evidence-grounding fidelity
- claim-boundary violation rate
- artifact contamination rate
- time-to-valid-candidate

Secondary endpoint metrics:

- best score at fixed budget
- AUC-over-rounds
- time-to-threshold
- cost-to-best

## Paper-Facing Contribution Statement

EGAB contributes an Evidence-to-Policy Compiler that turns reviewed insight and evidence into verified execution policy for research agents. The compiler enables controlled ablations between no brief, free-text brief, and verified-policy brief conditions, while providing artifact isolation and valid-run curation to prevent contaminated endpoint comparisons.

More precisely, EGAB operationalizes human/literature insight as an auditable starting prior for autonomous research search. The primary evidence should therefore include route adoption, invalid-proposal reduction, pivot behavior, artifact isolation, and claim-boundary compliance. Endpoint metrics should be reported as downstream consequences under matched experimental conditions.

## Executable Route Compilation

The opt-in Policy IR v3 compiler builds on v2 and classifies complete route text that appears in the decision protocol as a control statement. Controls are not selectable routes. The task adapter compiles only supported action-bearing routes into the four generic set constraints and emits only tags from its public vocabulary.

The agent can inspect the same public helper used by the runner, but it must author its own strategy and trace. The frozen runner and independent audit recompute route-action compatibility without retries, prompt repair, strategy rewriting, or endpoint suppression. Compatibility is therefore process evidence only; a high compatibility rate with no positive AUC effect falsifies the mechanism.

[AgentSpec](https://arxiv.org/abs/2503.18666), [VIGIL](https://arxiv.org/abs/2606.26524), and [ContextCov](https://arxiv.org/abs/2603.00822) are direct executable-rule precedents. EGAB's narrower contribution is evidence-provenanced scientific route control and matched-arm evaluation of its downstream effect.
