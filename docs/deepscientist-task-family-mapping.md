# DeepScientist Task-Family Mapping Lock

This document is the Day 3 no-GPU deliverable. It locks the paper-facing DeepScientist task names, current asset status, proxy labels, and table/caption wording.

## Rule

Paper tables and claims must use the real DeepScientist task-family names:

- Agent Failure Attribution
- LLM Inference Acceleration
- AI Text Detection

Local labels such as `B4`, `B6`, `B8`, `T1`, and `T3` are allowed only as `asset_id`, `catalog_id`, or `proxy_track` fields in manifests. They must not replace the paper-facing task-family names.

## Current Mapping

| Paper-facing task family | Current direct status | Runnable proxy status | Paper result status | Allowed paper wording |
|---|---|---|---|---|
| Agent Failure Attribution | Direct DeepScientist task package not installed in the current public-main package. | `T1 AI/CS Reasoning & Engineering` initializes, evaluates, and validates in the public-main AISB/NLPCC package. It is a partial reasoning/engineering proxy only. | `proxy_available` | "Agent Failure Attribution is planned as a direct DeepScientist task-family validation. In the current public-main package, we report `T1` only as a partial public-main reasoning/engineering proxy." |
| LLM Inference Acceleration | Direct DeepScientist task package not installed in the current public-main package. | No runnable public-main endpoint proxy is confirmed. | `unavailable_without_direct_asset` | "LLM Inference Acceleration requires the corresponding DeepScientist task package or an explicitly justified acceleration proxy; no direct result is reported from the current public-main package." |
| AI Text Detection | Direct DeepScientist task package not installed in the current public-main package. | No runnable public-main endpoint proxy is confirmed. | `unavailable_without_direct_asset` | "AI Text Detection requires the corresponding DeepScientist task package or an explicitly justified detector-design proxy; no direct result is reported from the current public-main package." |
| AISB/NLPCC scientific-discovery proxy | Not a DeepScientist paper task family. | `T3 Scientific Discovery` initializes, evaluates, and validates in the public-main package. | `process_proxy_only` | "`T3 Scientific Discovery` is reported only as AISB/NLPCC public-main proxy evidence for artifact isolation and warm-start mechanics, not as a DeepScientist paper-task result." |

## Caption Templates

Use these captions when reporting current public-main proxy evidence.

| Use case | Caption wording |
|---|---|
| T1 proxy row | "Public-main `T1` proxy. This row is a partial reasoning/engineering proxy for Agent Failure Attribution and is not the original DeepScientist Agent Failure Attribution benchmark." |
| T3 proxy row | "AISB/NLPCC public-main `T3` proxy. This row supports artifact-isolation and warm-start-mechanics analysis only; it is not Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection." |
| Empty direct field | "No direct result is reported because the corresponding DeepScientist task-family package or official evaluator was not installed in the current environment." |
| Public-dev score | "Score is computed with public-dev/package evaluator only; it is not an official hidden-replay or leaderboard score." |

## Table Label Rules

Paper-facing tables should separate three fields:

| Field | Example | Meaning |
|---|---|---|
| `task_family` | `Agent Failure Attribution` | Real paper-facing task family. |
| `asset_label` | `public-main-proxy` | Whether the row is direct, proxy, internal pilot, or unavailable. |
| `proxy_track` | `T1` | Public-main or catalog label, when used. |

Recommended table header:

| Task family | Asset label | Proxy track | Arm | Target rule | Warm-start metric | Endpoint/proxy metric | Claim scope |
|---|---|---|---|---|---|---|---|

Do not use a table whose first column is `B4`, `B6`, `B8`, `T1`, or `T3` when the table is describing DeepScientist task-family evidence.

## Decision Rules

1. If a direct DeepScientist task-family package is installed later, update this document and mark the corresponding row as `direct_available`.
2. If only the current public-main AISB/NLPCC package is available, report `T1` and `T3` only as public-main proxies.
3. Leave direct endpoint fields blank rather than substituting unrelated tracks.
4. Do not average direct, proxy, and internal-pilot rows into one headline score.
5. Do not select positive or negative tasks before running the matched warm-start protocol.

## No-GPU Action Items

| Item | Status | Next action |
|---|---|---|
| Agent Failure Attribution direct package | Missing from current public-main package | Search/install direct package when GPU or official assets become available. |
| T1 proxy | Runnable public-main proxy | Use only for partial reasoning/engineering proxy setup or artifact smoke checks. |
| LLM Inference Acceleration direct package | Missing from current public-main package | Keep direct result field blank until asset exists. |
| AI Text Detection direct package | Missing from current public-main package | Keep direct result field blank until asset exists. |
| T3 scientific-discovery proxy | Runnable public-main proxy | Use only for artifact isolation and warm-start mechanics; never rename as a DeepScientist paper task. |

## Link To Existing Evidence

The detailed preflight is in [deepscientist-aisb-preflight.md](deepscientist-aisb-preflight.md). The executable run matrix is in [deepscientist-aisb-run-matrix.md](deepscientist-aisb-run-matrix.md).

The current local asset status and smoke-fill order are in [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md).
