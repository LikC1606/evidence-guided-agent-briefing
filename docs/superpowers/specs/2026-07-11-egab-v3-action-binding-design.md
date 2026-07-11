# EGAB V3 Action-Bound Decision Trace Design

Status: accepted development design; not authorization to launch a campaign.

## Problem

EGAB v2 verifies that a trace uses declared route IDs, rules, and evidence, but
an opaque route ID is not bound to the action finally submitted by the agent.
In the frozen symbolic development campaign, `route-003` accompanied product,
ratio, and rational strategies. Structural trace compliance therefore could
not establish trace-to-submission consistency.

V3 must close that measurement gap without adding a supervisor, critic,
controller, retry loop, endpoint-aware rule, or task-specific logic to the
generic EGAB checker.

## Considered approaches

1. **Overload route IDs with action hashes.** This makes route IDs verifiable,
   but collapses a stable evidence-backed policy route and a per-unit concrete
   action into one identity. It also makes policy route resolution unusable.
2. **Keep policy routes and add a separate action binding.** This preserves the
   meaning of the policy while independently proving which action was
   submitted. This is the selected approach.
3. **Classify every final action into a policy route in the task adapter.** This
   can measure semantic route agreement, but requires task-specific,
   potentially ambiguous classification rules. It is out of scope for v3.

## Contract

V3 keeps `policy_route_id` and `action_id` as different concepts:

- `policy_route_id` identifies the evidence-backed route declared in
  `policy_ir.json`. It supports provenance and declared-adoption auditing.
- `action_id` identifies the exact task action selected for one decision unit.
  It is `sha256:<hex>` over canonical JSON supplied by the task adapter.

The decision-trace record adds one required field:

```json
{
  "unit_id": "p000",
  "selected_route_id": "route-003",
  "selected_action_id": "sha256:<64 lowercase hexadecimal characters>"
}
```

The run contract adds one required object when action binding is enabled:

```json
{
  "action_binding_contract": {
    "contract_version": "egab.action_binding.v1",
    "adapter_id": "external_symbolic.strategy-row.v1",
    "source_artifact": "strategy.json",
    "fingerprint_algorithm": "sha256",
    "unit_id_field": "formula_id"
  }
}
```

The binding version, adapter ID, and source artifact are frozen package
identity. A mismatch is an integrity violation, not a mechanism score.

## Adapter boundary

Each task adapter implements one narrow operation:

```python
extract_action_bindings(
    frozen_output: object,
    binding_contract: dict[str, object],
) -> dict[str, str]
```

It validates the task output, extracts exactly one action per required unit,
canonicalizes that action, and returns `unit_id -> action_id`. The generic
checker receives only this map and never imports task code or interprets task
fields.

The task package also exposes a public deterministic fingerprint helper backed
by the same adapter canonicalizer. The agent calls that helper after choosing
its final action and writes the returned ID into the trace. The runner then
recomputes the expected ID independently from the frozen output. The runner
must never add, replace, or repair an action ID in an agent trace.

Canonical JSON v1 uses UTF-8 JSON with object keys sorted, no insignificant
whitespace, JSON-native scalar types, and no NaN or infinity. Task adapters own
normalization of domain-specific unordered collections before hashing.

For the external symbolic task, the action is the complete strategy payload
for one formula excluding its `formula_id`: `family`, `structure`,
`unary_transforms`, `interactions`, `max_terms`, and `fit_constants`.
`unary_transforms` and interactions are normalized by the adapter before the
generic canonical JSON hash is computed.

## Data flow

1. The framework finishes once and writes its allowed outputs.
2. The runner freezes `strategy.json`, `decision_trace.json`, and the ledger.
3. The task adapter extracts expected action IDs from frozen `strategy.json`.
4. The generic checker validates the trace and compares each
   `selected_action_id` with the expected ID for the same `unit_id`.
5. Hidden endpoint scoring runs independently from binding compliance.
6. The audit stores both declared route adoption and action-binding results;
   neither can override endpoint metrics.

No trace is synthesized or repaired. Missing or invalid bindings remain
mechanism failures while a separately valid frozen submission retains its
endpoint result.

## Audit results

The generic report adds:

- `action_binding_status`: `not_required`, `missing`, `invalid`, `mismatch`, or
  `bound`;
- `action_binding_checked_count`;
- `action_binding_match_count`;
- `action_binding_rate`;
- violations `missing_selected_action_id`, `unexpected_action_unit`, and
  `submitted_action_mismatch`.

`policy_adoption_rate` remains a declared-route metric and must be labeled as
such in paper-facing analysis. V3 does not claim that a bound action is
scientifically consistent with the prose meaning of a policy route.

## Compatibility and immutability

- V1 packages and both frozen v1/v2 campaigns remain byte-immutable.
- Existing `egab.decision_trace.v1` packages continue through the legacy audit
  path and report `action_binding_status: not_required`.
- New action-bound packages use a new decision-trace schema/version and include
  all binding identities in package, campaign, and run-contract hashes.
- Evaluation data remains untouched. Any counted v3 campaign requires a new
  explicit freeze decision after uncounted tests pass.

## Acceptance tests

Implementation is complete only when tests prove all of the following:

1. Canonical hashing is deterministic across object key order.
2. The symbolic adapter hashes every required strategy row and rejects missing,
   duplicate, or unexpected formula IDs.
3. A trace whose route IDs are structurally valid but whose action ID differs
   from frozen output is `mismatch`.
4. A matching trace is `bound` for all three arms without changing endpoint
   status or metrics.
5. Missing/invalid trace data never creates a synthetic binding.
6. Package and campaign auditors reject altered adapter IDs, binding versions,
   source artifacts, or schema hashes.
7. Source scans keep symbolic field names out of the generic checker.
8. All legacy v1/v2 fixtures and immutable artifact hashes remain unchanged.

## Explicit non-goals

- No semantic policy-route classifier.
- No task-specific predicates in generic EGAB code.
- No new agents or model calls.
- No retries, prompt repair, selective reruns, or compliance-based scoring.
- No campaign launch as part of this implementation package.
