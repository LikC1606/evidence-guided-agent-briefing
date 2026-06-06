# DeepScientist Asset Status and Smoke Plan

This document records the current local asset status for the DeepScientist-facing EGAB evaluation and defines the smoke checks that should be completed before GPU or large API execution.

It is a no-GPU planning artifact. It does not report new endpoint effects and does not use old experiment outcomes to decide whether a task is good or bad.

## Scope

Status is based on the current EGAB repository, committed task skeletons, and the existing AISB/NLPCC preflight notes. The direct package status is a local execution status, not a claim about what may exist elsewhere.

If official or compatible DeepScientist task packages are installed later, update this document before launching matched runs.

## Evidence Sources

| Source | What it establishes | Boundary |
|---|---|---|
| [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md) | Paper-facing task names and direct/proxy/unavailable wording. | Mapping guardrail only. |
| [deepscientist-aisb-preflight.md](deepscientist-aisb-preflight.md) | Public-main package preflight: `T1` and `T3` initialized, evaluated, and validated; `B4/B6/B8` were not runnable from that package. | Preflight and proxy status only. |
| [deepscientist-aisb-run-matrix.md](deepscientist-aisb-run-matrix.md) | Run manifest fields, arm contracts, and result extraction fields. | Protocol, not result evidence. |
| [templates/deepscientist_task_skeletons/README.md](../templates/deepscientist_task_skeletons/README.md) | No-GPU skeletons exist for the three task families and the T3 process proxy. | Templates do not establish asset availability. |
| Local workspace scan | No direct task-family package is committed inside this EGAB repo as a runnable benchmark root. Archived external DeepScientist outputs exist elsewhere in the workspace but are not used for the new protocol. | Do not use old outputs to judge new tasks. |

## Current Asset Status

| Paper-facing task family or proxy | Current local status | Runnable smoke surface | Smoke status already recorded | Immediate launch status | Claim scope |
|---|---|---|---|---|---|
| Agent Failure Attribution | Direct package not installed in the current public-main package. | `T1 AI/CS Reasoning & Engineering` as partial public-main reasoning/engineering proxy. | Init/evaluate/validate passed in [deepscientist-aisb-preflight.md](deepscientist-aisb-preflight.md). | Proxy smoke eligible; direct run blocked until official/compatible package exists. | `public-main proxy` only unless direct package is installed. |
| LLM Inference Acceleration | Direct package not installed; no public-main endpoint proxy confirmed. | None confirmed. | No runnable endpoint smoke recorded. | Blocked on direct package or explicitly justified acceleration proxy. | `unavailable_without_direct_asset`. |
| AI Text Detection | Direct package not installed; no public-main endpoint proxy confirmed. | None confirmed. | No runnable endpoint smoke recorded. | Blocked on direct package or explicitly justified detector-design proxy. | `unavailable_without_direct_asset`. |
| AISB/NLPCC Scientific Discovery proxy | Not a DeepScientist paper task family. | `T3 Scientific Discovery` as process/auditability proxy. | Init/evaluate/validate passed in [deepscientist-aisb-preflight.md](deepscientist-aisb-preflight.md). | Process smoke eligible. | `process_proxy_only`; never rename as a paper task family. |

## Smoke Check Order

Run these checks before any matched run block:

1. Confirm the benchmark package root for the task family or proxy.
2. Create a fresh local task root from `templates/deepscientist_task_skeletons/<task_slug>/`.
3. Replace placeholder fields with task-specific public context only.
4. Run `egab artifact-contract <task_root>`.
5. Run `egab verify <task_root>` when real artifacts exist.
6. Run one downstream setup/evaluator smoke without EGAB treatment aggregation.
7. Fill the corresponding row in [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md).
8. Only then start `NO_BRIEF` calibration repeats.

Smoke runs should not inspect treatment outcomes to choose the target. Their purpose is setup, evaluator, artifact exposure, and rough cost/time estimation.

The concrete proxy-smoke protocol for `T1` and `T3` is maintained in [t1-t3-proxy-smoke-protocol.md](t1-t3-proxy-smoke-protocol.md).

## Smoke Budget Fill Table

Use this table while filling [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md).

| Task family | Asset label | Proxy track | Smoke command status | Est. GPU h/run | Est. API cost/run | Next budget action |
|---|---|---|---|---:|---:|---|
| Agent Failure Attribution | `public-main proxy` until direct package exists | `T1` | Preflight package smoke already recorded; EGAB artifact smoke still needed for matched protocol. | fill after downstream smoke | fill after downstream smoke | Copy skeleton, regenerate artifacts, run artifact-contract, then run one proxy setup/evaluator smoke. |
| LLM Inference Acceleration | `unavailable_without_direct_asset` | | no endpoint smoke | n/a | n/a | Install direct package or name a justified acceleration proxy before any budget block. |
| AI Text Detection | `unavailable_without_direct_asset` | | no endpoint smoke | n/a | n/a | Install direct package or name a justified detector-design proxy before any budget block. |
| AISB/NLPCC Scientific Discovery proxy | `process_proxy_only` | `T3` | Preflight package smoke already recorded; EGAB artifact smoke is optional for mechanism checks. | fill after downstream smoke | fill after downstream smoke | Use only for artifact-isolation and process metrics, not direct DeepScientist endpoint claims. |

## Go/No-Go Rules

| Situation | Decision |
|---|---|
| Direct task package exists and passes setup/evaluator smoke. | Mark `direct_available`, generate task-specific artifacts, then run matched `NO_BRIEF` calibration. |
| Only `T1` is available for Agent Failure Attribution. | Permit proxy smoke or proxy matched run, but table row must say `public-main proxy`. |
| Only `T3` is available. | Permit process and artifact-isolation checks only; do not map it to any of the three paper task families. |
| No endpoint proxy exists for LLM Inference Acceleration or AI Text Detection. | Keep direct endpoint fields blank and mark blocked on asset. |
| Smoke run requires changing evaluator/backend between arms. | Do not launch matched block until the backend/evaluator is frozen. |
| Smoke reveals artifact contamination. | Fix the artifact root; do not run calibration. |

## Paper Boundary

This document can be cited to justify why some task-family rows are direct, proxy, or unavailable. It cannot be cited as evidence that EGAB improves a task. Endpoint claims still require matched runs, frozen targets, valid-run curation, and the writing rules in [failure-result-writing-templates.md](failure-result-writing-templates.md).
