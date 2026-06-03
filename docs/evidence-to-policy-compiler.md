# Evidence-to-Policy Compiler

## Motivation

Research agents often receive literature context as free text. Free text can be useful, but it is difficult to audit, hard to compare across ablation arms, and easy to over-interpret as endpoint evidence.

EGAB reframes evidence-guided briefing as a compiler problem: convert task-grounded evidence into a structured policy that can be verified, isolated by arm, and measured through downstream agent behavior.

## Problem Definition

Given:

- task context `T`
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
2. **Evidence normalization**: map retained evidence into stable evidence IDs and task-linked summaries.
3. **Route extraction**: extract candidate research routes from reviewed memo sections.
4. **Evidence attachment**: link each route to supporting evidence IDs and known failure modes.
5. **Policy construction**: emit route clusters, pivot rules, avoid list, claim boundaries, and abstention.
6. **Brief rendering**: render a compact agent-facing execution brief from the policy.
7. **Verification**: check schema, evidence references, route taxonomy, claim boundary, and artifact manifest invariants.
8. **Arm isolation**: emit arm-specific mount artifacts and deterministic artifact hashes.

## Invariants

The compiler should preserve these invariants:

- No route may be treated as endpoint proof.
- Every route priority should be linked to evidence or explicitly marked as weak.
- Claim boundaries must survive from memo to policy and brief.
- `NO_BRIEF` must not contain EGAB artifacts.
- `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` should share the same evidence fingerprint.
- `VERIFIED_POLICY_BRIEF` must mount both `agent_brief.md` and `policy_ir.json`.
- Any abstention must be explicit when no strong route is available.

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

EGAB contributes an Evidence-to-Policy Compiler that turns reviewed evidence into verified execution policy for research agents. The compiler enables controlled ablations between no brief, free-text brief, and verified-policy brief conditions, while providing artifact isolation and valid-run curation to prevent contaminated endpoint comparisons.

This contribution should be evaluated primarily through behavior and auditability metrics, with endpoint metrics reported as downstream consequences.
