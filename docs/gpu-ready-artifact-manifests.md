# GPU-Ready Artifact Manifests

This document is the Day 5 no-GPU deliverable. It specifies the artifact bundles that should exist before GPU or large API runs begin.

The repository ignores `artifacts/`, so this file records the paper-facing manifest contract and intended local paths rather than committing generated run artifacts.

## Purpose

GPU time should be spent on matched execution, not deciding what each arm can see. Before runs begin, each task family should have:

- `task_context.json` or `task_context.md`;
- `evidence_registry.json`;
- `agent_brief.md`;
- `policy_ir.json`;
- per-arm mount artifacts under `arm_artifacts/`;
- `artifact_hashes.csv`;
- a task-level manifest declaring direct/proxy status and pre-run-only provenance.

## Local Path Convention

Use one local task root per task family or proxy:

```text
<local-workspace>/egab_runs/no_gpu_artifact_prep/
  agent_failure_attribution/
  llm_inference_acceleration/
  ai_text_detection/
  aisb_t3_scientific_discovery_proxy/
```

Generated outputs should stay in local run roots or ignored `artifacts/` directories. Commit only paper-facing specs, templates, and summaries.

Committed no-GPU skeleton templates are available in `templates/deepscientist_task_skeletons/`. Copy them into a local run root before replacing placeholders with task-specific evidence.

## Task Bundle Plan

| Task family or proxy | Slug | Asset label | Proxy track | Artifact readiness | Next no-GPU action |
|---|---|---|---|---|---|
| Agent Failure Attribution | `agent_failure_attribution` | `public-main-proxy` until direct asset is installed | `T1` partial proxy | Manifest can be prepared now; direct task context waits for official asset. | Create a T1 proxy task context and keep direct fields blank. |
| LLM Inference Acceleration | `llm_inference_acceleration` | `unavailable_without_direct_asset` | none | Placeholder manifest only; no endpoint artifact bundle should claim direct evidence. | Prepare task-family placeholder with abstention if direct asset remains unavailable. |
| AI Text Detection | `ai_text_detection` | `unavailable_without_direct_asset` | none | Placeholder manifest only; no endpoint artifact bundle should claim direct evidence. | Prepare task-family placeholder with abstention if direct asset remains unavailable. |
| AISB/NLPCC Scientific Discovery proxy | `aisb_t3_scientific_discovery_proxy` | `process_proxy_only` | `T3` | Proxy artifact bundle can be regenerated for isolation/process checks. | Use only for artifact isolation and warm-start mechanics. |

## Required Files Per Task Root

| File | Required for | Purpose | Paper-facing rule |
|---|---|---|---|
| `task_context.json` | all task roots | Records benchmark, metric, budget, allowed edits, forbidden edits, baseline rule, and resource limits. | Must not contain hidden labels or same-comparison baseline trajectories. |
| `evidence_registry.json` | non-empty EGAB arms | Stable evidence cards with IDs and source summaries. | Evidence supports route consideration, not endpoint proof. |
| `reviewed_memo_v2.md` | prose and policy arms | Human/proxy-reviewed route synthesis. | Proxy review must not be called independent human validation. |
| `agent_brief.md` | `VERIFIED_POLICY_BRIEF` | Operational brief for downstream agent. | Must be generated before execution. |
| `policy_ir.json` | `VERIFIED_POLICY_BRIEF` | Machine-checkable route policy. | Must validate against schema and link evidence IDs. |
| `arm_artifacts/NO_BRIEF/empty_artifact_declaration.json` | `NO_BRIEF` | Declares empty EGAB exposure. | Control must not see EGAB artifacts. |
| `arm_artifacts/FREE_TEXT_BRIEF/free_text_brief.md` | `FREE_TEXT_BRIEF` | Prose-only brief from same evidence pool. | Must not include `policy_ir.json`. |
| `arm_artifacts/VERIFIED_POLICY_BRIEF/agent_brief.md` | `VERIFIED_POLICY_BRIEF` | Mounted verified brief. | Must match root `agent_brief.md`. |
| `arm_artifacts/VERIFIED_POLICY_BRIEF/policy_ir.json` | `VERIFIED_POLICY_BRIEF` | Mounted policy. | Must match root `policy_ir.json`. |
| `arm_artifacts/SEARCH_ONLY/search_only_brief.md` | diagnostic | Evidence summary without reviewed memo or policy. | Diagnostic only. |
| `arm_artifacts/IRRELEVANT_BRIEF/irrelevant_brief.md` | diagnostic | Similar-length irrelevant brief. | Must not contain task evidence. |
| `arm_artifacts/artifact_hashes.csv` | all arms | Canonical hash and mount summary. | Required for valid-run curation. |
| `artifact_bundle_manifest.json` | all task roots | Task-level bundle manifest. | Required before GPU handoff. |

## Artifact Bundle Manifest Schema

Each task root should include a manifest with these fields:

```json
{
  "task_family": "Agent Failure Attribution",
  "task_slug": "agent_failure_attribution",
  "asset_label": "public-main-proxy",
  "proxy_track": "T1",
  "direct_asset_status": "not_installed",
  "claim_scope": "public-main proxy",
  "task_context": "task_context.json",
  "evidence_registry": "evidence_registry.json",
  "agent_brief": "agent_brief.md",
  "policy_ir": "policy_ir.json",
  "arm_artifacts": "arm_artifacts/",
  "artifact_hashes": "arm_artifacts/artifact_hashes.csv",
  "evidence_fingerprint": "<filled after generation>",
  "artifact_bundle_hash": "<filled after generation>",
  "pre_run_only": true,
  "uses_same_comparison_baseline_trajectory": false,
  "hidden_reference_access": false,
  "status": "planned"
}
```

## Generation Commands

When a task root exists and contains reviewed evidence, regenerate the core artifacts with:

```bash
python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

If only isolated arm artifacts need refresh:

```bash
python egab.py arm-artifacts <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

Before GPU execution, verify:

```bash
python egab.py artifact-contract <task_root>
python egab.py verify <task_root>
python egab.py brief-quality <task_root>
```

After these checks pass, fill the launch block in [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) before scaling beyond smoke runs.

## Per-Task No-GPU Status

| Task root | Status | Allowed next step |
|---|---|---|
| `agent_failure_attribution/` | Prepare proxy context only until direct package is installed. | Generate T1 proxy artifacts if the public-main proxy is used for smoke/process checks. |
| `llm_inference_acceleration/` | Placeholder only. | Do not generate direct-result artifacts without direct task package or justified proxy. |
| `ai_text_detection/` | Placeholder only. | Do not generate direct-result artifacts without direct task package or justified proxy. |
| `aisb_t3_scientific_discovery_proxy/` | Proxy bundle eligible. | Generate/reuse only for artifact isolation and warm-start mechanics. |

## Handoff Criteria

A task is GPU-ready only if:

- task identity matches [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md);
- arm exposure matches [artifact-isolation-contract.md](artifact-isolation-contract.md);
- `egab artifact-contract <task_root>` passes;
- result tables can be filled using [warm-start-table-templates.md](warm-start-table-templates.md);
- `artifact_hashes.csv` exists;
- `policy_ir.json` validates for `VERIFIED_POLICY_BRIEF`;
- `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` share an evidence fingerprint;
- `NO_BRIEF` declares empty EGAB exposure;
- `artifact_bundle_manifest.json` sets `pre_run_only = true`;
- no artifact uses same-comparison baseline trajectories or hidden references.

## Reviewer Boundary

Prepared artifacts do not prove endpoint improvement. They prove that the experiment is ready to run under controlled artifact exposure. Endpoint, warm-start, and process claims require valid matched runs and the curation rules in [warm-start-table-templates.md](warm-start-table-templates.md).

If a prepared task later produces weak, mixed, proxy-only, unavailable, or contaminated results, use [failure-result-writing-templates.md](failure-result-writing-templates.md) before drafting the paper paragraph.
