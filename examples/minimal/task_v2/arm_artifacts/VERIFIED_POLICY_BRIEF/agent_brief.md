# Agent Brief

This brief is compiled from reviewed evidence and task context.
Machine-readable route policy: `policy_ir.json`.

## Decision Protocol

- **Candidate `candidate-001`:** Candidate rule grounded in reviewed evidence: E_SYN_1: Compare the bounded schedule route with the incumbent under equal budget.
  - Evidence IDs: E_SYN_1
- **Guard `guard-001`:** Guard check grounded in reviewed evidence: E_SYN_1: Reject a route when its declared prerequisite is absent.
  - Evidence IDs: E_SYN_1
  - On fail: `reject_candidate`
- **Guard `guard-002`:** Guard check grounded in reviewed evidence: E_SYN_1: Do not expand scope after an invalid candidate.
  - Evidence IDs: E_SYN_1
  - On fail: `reject_candidate`
- **Selection `select-001`:** Selection rule grounded in reviewed evidence: E_SYN_1: Select only on lower public validation loss under equal budget.
  - Evidence IDs: E_SYN_1
- **Incumbent `retain-001`:** Incumbent rule grounded in reviewed evidence: E_SYN_1: Retain the incumbent when the alternative lacks decisive public evidence.
  - Evidence IDs: E_SYN_1
- **Pivot `pivot-001`:** Pivot rule grounded in reviewed evidence: E_SYN_1: Pivot only after a declared public validation trigger.
  - Evidence IDs: E_SYN_1
- **Uncertainty `uncertain-001`:** Uncertainty rule grounded in reviewed evidence: E_SYN_1: Public evidence may remain unresolved after the bounded check.
  - Evidence IDs: E_SYN_1

## Task objective

- Choose a bounded optimization route under an equal evaluation budget.

## Task context

- `benchmark`: synthetic public development benchmark
- `metric`: public validation loss, lower is better
- `budget`: two bounded rounds
- `task_regime`: small reversible engineering experiment
- `allowed_edits`: ["candidate.json"]
- `forbidden_edits`: ["evaluator", "private data", "run budget"]
- `resource_limits`: Not specified; use small reversible probes for resource-sensitive changes.
- `success_rule`: lower public validation loss under an unchanged budget

## Preferred route

- `route-001`: E_SYN_1: Compare the bounded schedule route with the incumbent under equal budget.
  - Supporting evidence IDs: E_SYN_1
  - Allowed edit surface: candidate.json
  - Do not edit: evaluator, private data, run budget

## Evidence-to-context fit

- Evidence IDs: E_SYN_1
- E_SYN_1: Synthetic evidence supports a bounded reversible route comparison.

## Allowed alternatives

- `route-002`: E_SYN_1: Retain the incumbent when the alternative lacks decisive public evidence.
  - Supporting evidence IDs: E_SYN_1
  - Allowed edit surface: candidate.json
  - Do not edit: evaluator, private data, run budget
- `route-003`: E_SYN_1: Pivot only after a declared public validation trigger.
  - Supporting evidence IDs: E_SYN_1
  - Allowed edit surface: candidate.json
  - Do not edit: evaluator, private data, run budget

## Metric and baseline contract

- Apply the selection rule declared in the Decision Protocol.
- E_SYN_1: Preserve the incumbent as the equal-budget baseline.

## Known failure modes and risk controls

- Apply the ordered guards declared in the Decision Protocol.

## Claim restrictions

- E_SYN_1: Synthetic evidence supports engineering validation only, not endpoint superiority.
