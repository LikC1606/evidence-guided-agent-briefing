# T1/T3 Proxy Smoke Protocol

## Purpose

This protocol produces no-GPU evidence that the EGAB warm-start package can be mounted, checked, and reported on currently runnable proxy surfaces.

It does not create direct DeepScientist endpoint claims.

## Proxy Boundaries

| Proxy | Real local track | Allowed claim |
|---|---|---|
| `T1` | `AI/CS Reasoning & Engineering` | Partial public-main reasoning/engineering proxy for Agent Failure Attribution smoke only. |
| `T3` | `Scientific Discovery` | Process and artifact-isolation proxy only. |

## Local Output Root

All smoke outputs go under ignored `tmp/`:

```text
tmp/no_gpu_proxy_smoke/
  t1/
  t3/
  artifact_contract/
  reports/
```

## Required Checks

| Check | Command | Evidence produced |
|---|---|---|
| T1 skeleton exposure | `python egab.py artifact-contract templates/deepscientist_task_skeletons/agent_failure_attribution` | Arm exposure contract for T1 proxy skeleton. |
| T3 skeleton exposure | `python egab.py artifact-contract templates/deepscientist_task_skeletons/aisb_t3_scientific_discovery_proxy` | Arm exposure contract for process proxy skeleton. |
| Documentation links | `python scripts/check_doc_links.py` | Protocol links are valid. |

## Reporting Table

| Proxy | Arm | Artifact contract | Setup smoke | Evaluator smoke | Valid submission | Claim scope |
|---|---|---|---|---|---|---|
| `T1` | `NO_BRIEF` | passed on skeleton | pending | pending | pending | public-main proxy |
| `T1` | `FREE_TEXT_BRIEF` | passed on skeleton | pending | pending | pending | public-main proxy |
| `T1` | `VERIFIED_POLICY_BRIEF` | passed on skeleton | pending | pending | pending | public-main proxy |
| `T3` | `NO_BRIEF` | passed on skeleton | pending | pending | pending | process proxy |
| `T3` | `FREE_TEXT_BRIEF` | passed on skeleton | pending | pending | pending | process proxy |
| `T3` | `VERIFIED_POLICY_BRIEF` | passed on skeleton | pending | pending | pending | process proxy |

Rows in this table are readiness and compliance evidence until an actual downstream proxy run writes evaluator outputs and valid-run curation.

Current readiness interpretation is recorded in [no-gpu-proxy-readiness-report.md](no-gpu-proxy-readiness-report.md).

## Stop Rules

- Stop if any `NO_BRIEF` arm can see EGAB artifacts.
- Stop if `FREE_TEXT_BRIEF` can see `policy_ir.json`.
- Stop if `T3` is being described as Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection.
- Stop if treatment artifacts include same-comparison baseline trajectories.
