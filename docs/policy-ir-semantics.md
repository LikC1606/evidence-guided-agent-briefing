# Policy IR Semantics

`policy_ir.json` is the machine-readable policy emitted by the Evidence-to-Policy Compiler. It is not a benchmark result and must not be interpreted as endpoint evidence.

## Field Semantics

| Field | Meaning | Required discipline |
|---|---|---|
| `contract_version` | Version of the policy IR contract. | Must match the verifier-supported version. |
| `source` | Origin of the policy, usually `reviewed_memo`. | Should identify whether the policy came from reviewed memo, proxy review, or fallback. |
| `task` | One-sentence task objective. | Must match task context and benchmark contract. |
| `task_context` | Benchmark, metric, budget, allowed edits, forbidden edits, and resource limits. | Must not silently change downstream evaluation conditions. |
| `evidence_cards` | Evidence snippets used by the policy. | Each card needs a stable evidence ID and task-linked summary. |
| `route_clusters` | Candidate route families or specific route priors. | Each non-abstaining route should link to supporting evidence IDs. |
| `route_taxonomy` | Metadata describing route-family vocabulary. | LM-specific taxonomy should not be used for explicit non-LM tasks. |
| `review_actions` | How review changed or accepted memo content. | Must not be described as human validation unless a real human reviewer acted. |
| `pivot_rules` | Conditions for changing routes during downstream optimization. | Must preserve benchmark budget and metric comparability. |
| `avoid_list` | Explicit forbidden actions for the downstream agent. | Should include evaluator, data, seed, and budget integrity constraints when relevant. |
| `known_failure_modes` | Expected implementation or scientific risks. | Should come from reviewed memo or evidence, not endpoint hindsight. |
| `claim_boundaries` | Limits on what can be claimed from the evidence. | Must include endpoint-evidence limitations unless endpoint evidence exists. |
| `abstention` | Whether no strong route is available. | If abstaining, route clusters should be empty or clearly non-prescriptive. |
| `generated_artifacts` | Pointers to emitted files such as `agent_brief.md`. | Must point to expected artifact names, not arbitrary local paths. |
| `local_feedback` | Optional local feedback metadata. | Must be leakage-safe and must not include current ablation endpoint results in treatment artifacts. |

## Route Cluster Semantics

A route cluster is a policy-level route prior. It should not be read as proof that the route will improve endpoint score.

Recommended route-cluster fields:

- `rank`: route priority order.
- `family`: route family name.
- `label`: human-readable label.
- `route`: route description.
- `score`: compiler confidence or priority score, not endpoint score.
- `supporting_evidence_ids`: evidence IDs supporting the route.
- `evidence_count`: count of supporting evidence IDs.

## Evidence Semantics

Evidence IDs are used for traceability. A valid evidence reference means:

- the evidence was present in retained evidence or reviewed memo;
- the route or claim can be traced to an evidence card;
- the evidence supports route consideration, not endpoint superiority by default.

Evidence IDs do not mean:

- the evidence is correct without source verification;
- the downstream implementation will work;
- the endpoint metric will improve.

## Abstention Semantics

The compiler should abstain when the reviewed memo does not support a concrete route prior.

An abstention is useful when:

- evidence is too thin;
- evidence is contradictory;
- task context conflicts with the proposed route;
- route evidence is unrelated to the benchmark or metric;
- no retained evidence survives verification.

Abstention should trigger memo repair, retrieval repair, or exploratory execution rather than forced route selection.

## Verifier Responsibilities

The verifier should check:

- required fields and contract version;
- evidence IDs referenced by routes;
- route taxonomy compatibility with task context;
- claim-boundary presence;
- no-brief isolation;
- evidence-pool fingerprint equality;
- arm manifest schema;
- artifact hash presence.

The verifier does not prove:

- evidence truth;
- route optimality;
- endpoint superiority;
- human validation;
- absence of all hidden contamination outside recorded artifacts.

## Paper-Facing Interpretation

In a paper, describe `policy_ir.json` as a verified execution-policy artifact. It supports controlled downstream ablation by making route priors, evidence links, risk controls, and claim boundaries inspectable.

Do not describe it as a ground-truth plan or as proof that the selected route is better than alternatives.

## Policy IR v3 Executable Routes

Policy IR v3 preserves the evidence, protocol, and claim-boundary semantics above while separating controls from selectable routes. Candidate, guard, selection, incumbent, pivot, and uncertainty rules remain in `decision_protocol`; controls are not selectable routes. A route is selectable only when it carries a valid `action_constraints` object.

The four constraint operations (`require_any`, `require_all`, `forbid`, and `exception_required_for_any`) operate on adapter-owned opaque strings. Core policy validation must not interpret task terms such as symbolic families or strategy fields. The selected adapter owns tag vocabulary, action description, and route compilation.

Compatibility is a process metric. It establishes whether a frozen public action satisfies the selected evidence-linked route, but it cannot replace endpoint evidence. In particular, a high compatibility rate with no positive AUC effect falsifies the route-control mechanism.
