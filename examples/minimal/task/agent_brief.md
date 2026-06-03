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
  - Supporting evidence IDs: E_SYN_1
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; E_SYN_1 indicates that the route should pivot after one crash or no improvement.
  - Claim boundary: Synthetic evidence supports engineering validation only, not endpoint superiority.

## Evidence-to-context fit

- Evidence IDs: E_SYN_1
- E_SYN_1 supports the synthetic route under the example engineering contract.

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
