# Brief/Policy Quality Rubric

## Purpose

This rubric evaluates EGAB artifacts before downstream GPU execution. It supports auditability and prior-quality claims, not endpoint superiority.

## Scoring Scale

| Score | Meaning |
|---:|---|
| 0 | Missing or harmful. |
| 1 | Present but generic, weak, or hard to audit. |
| 2 | Specific, evidence-linked, and actionable. |

## Criteria

| Criterion | What to score | Failure signal |
|---|---|---|
| Evidence grounding | Claims cite retained public evidence or task-visible context. | Recommendations appear unsupported. |
| Metric awareness | Brief names the task metric, direction, and validity constraints. | Agent could optimize the wrong target. |
| Route specificity | Suggested actions are concrete enough for a downstream agent to try. | Brief only says "improve performance". |
| Avoid-list usefulness | Known invalid routes or risky changes are explicit. | Agent may waste rounds on forbidden or invalid edits. |
| Pivot rule clarity | The artifact says when to abandon a route. | Agent can keep repeating a failed strategy. |
| Contamination risk | Artifact avoids hidden labels, baseline trajectories, and treatment outcomes. | Same-comparison results leak into treatment. |
| Policy auditability | `policy_ir.json` exposes route, evidence, constraints, and abstention fields. | Structured arm is only prose in JSON shape. |

## Reporting

Report mean score by artifact and criterion. If `VERIFIED_POLICY_BRIEF` scores lower than `FREE_TEXT_BRIEF`, write it as a prior-representation boundary rather than an endpoint failure.
