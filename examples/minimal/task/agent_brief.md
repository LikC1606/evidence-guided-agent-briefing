# Agent Brief

This brief is compiled from the reviewed memo and task context. It is an execution guide, not a literature survey.
Machine-readable route policy: `policy_ir.json`.

## Task objective

- Not specified in task_context.json; follow the reviewed memo objective.

## Task context

- `benchmark`: Not specified; preserve the local benchmark contract.
- `metric`: Not specified; use the reviewed memo metric evidence.
- `budget`: Not specified; preserve the downstream budget contract.
- `task_regime`: Not specified; infer only from reviewed task context.
- `allowed_edits`: Not specified; modify only explicitly allowed downstream surfaces.
- `forbidden_edits`: Not specified; do not change evaluator, data, seeds, or budget unless explicitly allowed.
- `resource_limits`: Not specified; use small reversible probes for resource-sensitive changes.
- `success_rule`: Not specified; endpoint claims require comparable downstream runs.

## Preferred route

- Start with the synthetic optimization-schedule route.
  - Mechanism anchor: optimizer_or_schedule
  - Supporting evidence IDs: E_SYN_1
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_SYN_1 indicates that the route should pivot after one crash or no improvement.
  - Claim boundary: Synthetic evidence supports engineering validation only, not endpoint superiority.

## Evidence-to-context fit

- Evidence IDs: E_SYN_1
- E_SYN_1 supports the synthetic route under the example engineering contract.

## Evidence mechanism cards

- Use these cards to translate evidence into candidate mechanisms; they are route-fit priors, not endpoint claims.
- E_SYN_1: mechanisms=task_specific_mechanism; route_families=reviewed_memo_route.
  - Metric hypothesis: Test whether task_specific_mechanism changes the declared benchmark metric under the reviewed task contract.
  - Failure condition: Only task-specific reviewed-memo overlap was found; require stronger evidence or manual review before route promotion.

## Route-evidence mechanism bindings

- Use these bindings to audit why a route is prioritized; they explain route-fit priors, not endpoint superiority.
- reviewed_memo_route_0: rank=1, Reviewed route candidate 1; status=ok; supporting_evidence_ids=E_SYN_1; route_mechanisms=optimizer_or_schedule; linked_mechanisms=task_specific_mechanism.
  - E_SYN_1: status=linked; matched_mechanisms=none. First failure condition: Only task-specific reviewed-memo overlap was found; require stronger evidence or manual review before route promotion.

## Execution contract

- Required execution mode: `artifact_backed_experiment`.
- Required artifacts: implementation_trace.md, validation_report.json, result_summary.json.
- Downgrade rule: do not substitute a weaker proxy as the same route; new route label required=True; allowed_without_review=False.
- Forbidden shortcut: Do not claim the route was executed unless the required artifacts exist.

## Allowed alternatives

- No reviewed alternatives supplied.

## Metric and baseline contract

- Use task-context metric and baseline; do not change comparability contract.

## Known failure modes and risk controls

- E_SYN_1 indicates that the route should pivot after one crash or no improvement.

## Claim restrictions

- Evidence IDs: E_SYN_1
- Synthetic evidence supports engineering validation only, not endpoint superiority.

## Round policy

- Start with the preferred route only if its assumptions match the task context and resource limits.
- Use the smallest reversible patch that tests one mechanism.
- If a candidate fails, diagnose whether to refine, repair, pivot, or abandon the route.
- Do not treat searched evidence or reviewed memo text as endpoint proof; endpoint claims require comparable downstream runs.
