# Evidence-to-Policy Compiler

## Motivation

Research agents often receive literature context as free text. Free text can be useful, but it is difficult to audit, hard to compare across ablation arms, and easy to over-interpret as endpoint evidence.

EGAB reframes evidence-guided briefing as a compiler problem. The input is not only retrieved evidence, but also a researcher- or literature-derived hypothesis about which routes are promising, risky, or invalid. The output is a structured policy that can be verified, isolated by arm, and measured through downstream agent behavior.

This formulation separates prior construction from downstream execution. It allows the same autonomous research agent to be evaluated under different starting-prior conditions while holding the task, budget, seeds, and evaluator fixed.

## Current Mainline: Task-Local Advisory Prior

For every first-time task, EGAB validates a task contract, generates six task-specific queries, searches scholarly and implementation providers, and downloads retained papers, repositories, and documentation into a local package. Downloaded content is untrusted data and is never executed by the compiler.

An independently configured local Codex Prior Compiler proposes query, source-selection, evidence, and route structures. Deterministic code owns source URLs, exact quotes and locators, hashes, schema checks, leakage checks, rendering, and package freezing. This audit verifies provenance and reproducibility, not scientific truth.

The package is frozen once before downstream execution:

- `evidence.json` and `sources/` contain the full task-local evidence snapshot.
- `prior.json` and `prior.md` contain advisory routes grounded in accepted evidence IDs.
- `.compiler/` records compiler outputs for replay and provenance.
- current-run endpoints, hidden evaluator state, and post-run feedback are forbidden prior inputs.

The primary matched comparison is `EVIDENCE_ONLY` versus `SOFT_PRIOR`. Both arms receive the same `evidence_snapshot_sha256`; only `SOFT_PRIOR` receives the advisory compilation. `NO_PRIOR` is the cold-start secondary control. The same arm bytes are mounted into DeepScientist and AutoResearch through thin adapters. Priors do not enforce routes, repair decisions, trigger retries, or update between rounds.

Missing or malformed prior-use traces limit mechanism analysis but do not invalidate an otherwise completed endpoint.

## Historical Policy Compiler Definition

The following V1-V4 policy path remains supported as a legacy experiment. Its verified-policy artifacts and negative or mixed findings are preserved rather than rewritten into the new advisory-prior claim.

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

## Evaluation Hypotheses (Legacy V1-V4)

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

## Recommended Ablations (Legacy V1-V4)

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

EGAB contributes a task-local evidence and advisory-prior layer that downloads first-task sources, verifies their provenance, and freezes source-grounded route advice before autonomous research begins. Its primary ablation compares identical downloaded evidence with and without compilation, while artifact isolation and valid-run curation prevent contaminated endpoint comparisons.

More precisely, `EVIDENCE_ONLY` measures the value of task-local information and `SOFT_PRIOR` measures the incremental value of compiling that information into an advisory initialization. Endpoint and warm-start metrics remain primary; prior-use traces are mechanism evidence only. The V1-V4 verified-policy path remains historical evidence about stronger route-control interventions.

## Executable Route Compilation

The opt-in Policy IR v3 compiler builds on v2 and classifies complete route text that appears in the decision protocol as a control statement. Controls are not selectable routes. The task adapter compiles only supported action-bearing routes into the four generic set constraints and emits only tags from its public vocabulary.

The agent can inspect the same public helper used by the runner, but it must author its own strategy and trace. The frozen runner and independent audit recompute route-action compatibility without retries, prompt repair, strategy rewriting, or endpoint suppression. Compatibility is therefore process evidence only; a high compatibility rate with no positive AUC effect falsifies the mechanism.

[AgentSpec](https://arxiv.org/abs/2503.18666), [VIGIL](https://arxiv.org/abs/2606.26524), and [ContextCov](https://arxiv.org/abs/2603.00822) are direct executable-rule precedents. EGAB's narrower contribution is evidence-provenanced scientific route control and matched-arm evaluation of its downstream effect.
