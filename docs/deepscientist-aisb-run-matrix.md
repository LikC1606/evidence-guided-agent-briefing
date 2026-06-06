# DeepScientist Task-Family Run Matrix

This matrix turns the redesigned EGAB warm-start protocol into executable DeepScientist-style runs.

Paper-facing task names are:

- Agent Failure Attribution
- LLM Inference Acceleration
- AI Text Detection

Local labels such as `B4`, `B6`, `B8`, `T1`, and `T3` are catalog, BenchStore, or AISB/NLPCC track identifiers. They are allowed in run manifests as `asset_id` or `proxy_track`, but they must not be used as the main benchmark names in paper tables.

The current direct/proxy/unavailable mapping and caption wording are maintained in [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md).

## 1. Scope

| Task family | Paper role | Primary warm-start metric | Repeats | Arms | Primary use |
|---|---|---|---:|---|---|
| Agent Failure Attribution | Reasoning / attribution warm-start | rounds-to-baseline@K attribution quality; valid attribution output rate | 3-5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Tests whether EGAB reaches cold-start attribution quality in fewer rounds. |
| LLM Inference Acceleration | Optimization warm-start | cost-to-target throughput or latency-performance score | 3-5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Tests whether EGAB improves early search over acceleration routes. |
| AI Text Detection | Detector-design warm-start | AUC-over-budget; rounds-to-baseline@K detector score | 3-5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Tests whether EGAB improves early detector-route selection. |

Primary matrix size: 27-45 runs. Begin with 3 repeats per task family, then promote the most stable task family to 5 repeats.

## 2. Fixed Paths

| Field | Value |
|---|---|
| DeepScientist repo | `<local-workspace>/DeepScientist-latest` |
| EGAB repo | `<local-workspace>/egab-github` |
| Run root | `<local-workspace>/egab_runs/deepscientist_egab_warmstart` |
| Benchmark package root | `<installed DeepScientist task package or explicitly labeled proxy package>` |
| Per-run workspace | `{run_root}/{task_slug}/{arm}/r{repeat}` |
| EGAB artifacts | `{workspace}/egab_artifacts/` |
| Public-dev output | `{workspace}/public_dev_eval/` |
| Trace audit | `{workspace}/trace_audit.json` |
| Run manifest | `{workspace}/run_manifest.json` |

Preflight status is recorded in `docs/deepscientist-aisb-preflight.md`. As of 2026-06-01, the downloaded public main-branch package supports only `T1`, `T2`, and `T3` in `scripts/agent_tools.py`; those are proxy tracks, not paper-task names.

## 3. Arm Contracts

| Arm | Mounted artifact | Allowed information | Forbidden exposure |
|---|---|---|---|
| `NO_BRIEF` | none | Public task files and default DeepScientist-style instructions only. | No EGAB memo, evidence summary, source list, policy, or prior generated for another arm. |
| `FREE_TEXT_BRIEF` | `free_text_brief.md` | Reviewed/proxy-reviewed natural-language insight brief. | No structured policy fields, route checklist, avoid-list schema, or policy IR. |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`, `policy_ir.json`, evidence manifest | Final EGAB agent brief with provenance, route priorities, constraints, and avoid-list. | Hidden references, private labels, official hidden evaluator details, or current ablation endpoint outcomes. |

All arms must use the same downstream model/backend, task package, evaluator, public-dev split, and round budget within each task/repeat block.

## 4. Task Package Mapping

| Paper-facing task family | Direct package status | Proxy package status | Reporting rule |
|---|---|---|---|
| Agent Failure Attribution | Pending real DeepScientist asset check | `T1 AI/CS Reasoning & Engineering` can be a partial reasoning/engineering proxy | Use true task name only for direct assets; otherwise label as public-main proxy. |
| LLM Inference Acceleration | Pending real DeepScientist asset check | No current public-main endpoint proxy confirmed | Leave direct endpoint fields blank unless a valid package is installed. |
| AI Text Detection | Pending real DeepScientist asset check | No current public-main endpoint proxy confirmed | Leave direct endpoint fields blank unless a valid package is installed. |
| AISB/NLPCC scientific-discovery proxy | Not a DeepScientist paper task | `T3 Scientific Discovery` is runnable | Report only as proxy evidence for artifact isolation / warm-start mechanics. |

Do not silently rename proxy results as Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection results.

## 5. Run ID Template

Use task-family slugs rather than `b4`, `b6`, or `b8` in paper-facing run IDs.

| Field | Example |
|---|---|
| `task_family` | `Agent Failure Attribution` |
| `task_slug` | `agent_failure_attribution` |
| `asset_id` | `direct_deepscientist_package` or `catalog_B4` |
| `proxy_track` | `T1` or empty |
| `run_id` | `agent_failure_attribution_r01_verified_policy` |
| `workspace` | `<run_root>/agent_failure_attribution/verified_policy_brief/r01` |

## 6. Required Run Manifest Fields

Each run must save `run_manifest.json` with at least:

```json
{
  "run_id": "",
  "task_family": "",
  "task_slug": "",
  "asset_id": "",
  "proxy_track": "",
  "repeat": 1,
  "arm": "",
  "workspace": "",
  "deepscientist_repo": "<local-workspace>/DeepScientist-latest",
  "egab_repo": "<local-workspace>/egab-github",
  "benchmark_package_root": "",
  "downstream_model": "",
  "backend_base_url_hash": "",
  "budget_rounds": 0,
  "warm_start_target": {
    "source": "NO_BRIEF baseline@K",
    "k_rounds": 20,
    "threshold": ""
  },
  "artifact_hashes": {},
  "public_dev_only": true,
  "hidden_reference_accessed": false,
  "started_at": "",
  "completed_at": "",
  "status": ""
}
```

Do not store API keys, tokens, auth files, or raw base URLs in manifests.

## 7. Result Extraction Table

After each run, collect:

| Field | Meaning |
|---|---|
| `run_id` | Matrix run id. |
| `task_family` | One of the three paper-facing DeepScientist task families, or an explicitly labeled proxy. |
| `asset_id` | Direct asset/package ID or catalog ID. |
| `proxy_track` | Public proxy track such as `T1` or `T3`, if used. |
| `arm` | One of the three primary arms. |
| `repeat` | Matched repeat index. |
| `target_threshold` | Pre-declared baseline@K or benchmark-defined target. |
| `rounds_to_target` | First round where the run reaches the target; mark censored if not reached. |
| `cost_to_target` | Token/API/GPU cost until target, when available. |
| `auc_over_budget` | Budgeted best-so-far area under curve. |
| `public_dev_score` | Benchmark-native public-dev score. |
| `score_direction` | `higher_is_better` or `lower_is_better`. |
| `workspace_init_success` | Whether setup initialized cleanly. |
| `evaluator_pass` | Whether public-dev evaluator accepted the submission. |
| `submission_valid` | Whether validation/package/replay completed. |
| `brief_read` | Whether the agent read the mounted brief before substantive actions. |
| `policy_read` | Whether verified-policy runs read `policy_ir.json`. |
| `evidence_used` | Whether proposal/action operationalized EGAB evidence. |
| `strategy_adopted` | Whether the proposal followed a suggested route family. |
| `hidden_reference_accessed` | Must be false. |
| `crash` | Whether run crashed before a valid result. |
| `notes` | Short failure or caveat note. |

## 8. Interpretation Rules

- Agent Failure Attribution improvement supports warm-start transfer to reasoning and attribution tasks.
- LLM Inference Acceleration improvement supports warm-start transfer to optimization tasks.
- AI Text Detection improvement supports warm-start transfer to detector-route tasks.
- Public-dev scores are not official hidden-replay scores.
- Proxy tracks are not direct DeepScientist paper-task results.
- If process metrics do not show brief/evidence use, endpoint changes are weak evidence for EGAB.
- If `IRRELEVANT_BRIEF` improves similarly, the design is confounded by generic context.
