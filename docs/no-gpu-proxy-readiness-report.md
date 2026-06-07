# No-GPU Proxy Readiness Report

This report records the current no-GPU readiness state for the two locally runnable proxy surfaces: `T1` and `T3`.

It is readiness evidence only. It is not endpoint evidence and must not be reported as a direct DeepScientist task-family result.

## Summary

| Surface | Claim scope | Artifact exposure | Brief quality | Interpretation |
|---|---|---|---|---|
| `T1` Agent Failure Attribution proxy | partial public-main reasoning/engineering proxy | passed | failed | Arm isolation is ready, but the committed skeleton still contains placeholder brief content. |
| `T3` Scientific Discovery proxy | process/artifact-isolation proxy only | passed | failed | Arm isolation is ready, but the committed skeleton still contains placeholder brief content. |

## Artifact-Contract Evidence

Both proxy skeletons pass the no-GPU arm exposure checker:

| Proxy surface | Task root | Checked arms | Status |
|---|---|---|---|
| `T1` proxy | `templates/deepscientist_task_skeletons/agent_failure_attribution` | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | `ok` |
| `T3` process proxy | `templates/deepscientist_task_skeletons/aisb_t3_scientific_discovery_proxy` | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | `ok` |

This means the committed skeletons obey the arm exposure boundary: no-brief is empty, free-text does not expose policy IR, and verified-policy exposes the expected brief/policy files.

## Brief-Quality Gate Evidence

Both proxy skeletons currently fail `egab brief-quality`, as expected for placeholder templates:

| Proxy surface | Score | Threshold | Status | First-route contract |
|---|---:|---:|---|---|
| `T1` proxy | 0.35 | 0.85 | failed | incomplete |
| `T3` process proxy | 0.35 | 0.85 | failed | incomplete |

Shared mandatory missing checks:

| Missing check | Meaning |
|---|---|
| `brief_present` | The task root has no finalized root-level `agent_brief.md` ready for downstream execution. |
| `policy_reference` | The brief does not point to `policy_ir.json`. |
| `first_route_item_present` | There is no concrete first route item. |
| `actionable_route_step` | The first route does not name an executable action. |
| `route_evidence_link` | The first route is not tied to retained evidence IDs. |
| `route_scope_guard` | The route does not enforce a single reversible mechanism. |
| `route_claim_boundary` | The route does not state endpoint/claim limits. |
| `evidence_traceability` | Evidence IDs are not retained in the brief. |
| `claim_boundary` | The global brief lacks a claim boundary. |

## Interpretation

This is a useful no-GPU progress result:

- The proxy smoke container is structurally ready because artifact exposure passes.
- The actual task-specific EGAB prior is not ready because the current committed files are skeleton placeholders.
- The next no-GPU work should generate or review task-specific evidence, then compile real `agent_brief.md` and `policy_ir.json` for the T1 proxy and T3 process proxy.

## Next Actions

| Action | Output | Claim scope |
|---|---|---|
| Generate task-specific T1 proxy evidence and brief | `agent_failure_attribution` task root with non-placeholder brief/policy | partial proxy readiness |
| Generate task-specific T3 process evidence and brief | `aisb_t3_scientific_discovery_proxy` task root with non-placeholder brief/policy | process readiness |
| Re-run `egab brief-quality` | score above 0.85 or explicit missing-check repair list | artifact quality only |
| Run setup/evaluator smoke if the public package is available | setup/evaluator/valid-submission table | proxy smoke only |

## Group-Meeting Wording

Safe wording:

> We now have a no-GPU readiness split: T1/T3 proxy arm isolation passes, but the brief-quality gate correctly rejects placeholder artifacts. This gives us a concrete next step before GPU access: replace skeletons with task-specific evidence and rerun the same gates.

Unsafe wording:

- Do not say T1 or T3 is a direct DeepScientist paper-task result.
- Do not say EGAB improves endpoint performance from this report.
- Do not average T1 and T3 into a DeepScientist score.
