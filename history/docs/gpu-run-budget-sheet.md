# GPU Run Budget Sheet

This sheet fixes the GPU/API execution budget before matched DeepScientist-style runs begin. It is a planning artifact, not a result artifact. It should be filled after task assets and smoke runs are confirmed, and before any treatment aggregation is inspected.

## Purpose

The paper claim is warm-start efficiency and auditability. GPU time should therefore be allocated to matched comparisons that can answer:

- Does an arm reach the same frozen cold-start target in fewer rounds?
- Does it reduce time, cost, or invalid submissions?
- Does it preserve artifact isolation and direct/proxy labeling?

This sheet prevents ad hoc run selection after early scores are visible.

## Budget Tiers

| Tier | When to use | Primary runs | Diagnostic runs | Claim enabled |
|---|---|---:|---:|---|
| Minimal paper-unlock | Compute is tight but all three task families have direct or justified proxy assets. | 3 task families x 3 arms x 3 repeats = 27 | 1 cheapest task x 2 diagnostic arms x 3 repeats = 6 | Side-by-side warm-start feasibility with limited uncertainty. |
| Preferred matched package | Compute allows more stable paired deltas. | 3 task families x 3 arms x 5 repeats = 45 | 1 cheapest task x 2 diagnostic arms x 5 repeats = 10 | Main warm-start table plus stronger prompt-length/retrieval defense. |
| Asset-scarce fallback | Only one direct task family is runnable. | 1 direct task x 3 arms x 5 repeats = 15 | Proxy/process task diagnostics as available. | Direct result for one task; other rows remain proxy/unavailable. |

Diagnostic arms are `SEARCH_ONLY` and `IRRELEVANT_BRIEF`. They should not replace the three core arms.

## Run Unit Fields

Before launching a task family, fill one row per task:

| Field | Meaning | Required before launch? |
|---|---|---|
| `task_family` | Paper-facing name: Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection. | yes |
| `asset_label` | `direct`, `public-main proxy`, `detector-design proxy`, `acceleration proxy`, `process proxy`, or `unavailable`. | yes |
| `proxy_track` | Only if applicable, e.g. `T1`; never use as the paper-facing task name. | if proxy |
| `max_rounds` | Matched downstream budget per run. | yes |
| `repeat_ids` | Shared repeat IDs across arms. | yes |
| `seed_rule` | Deterministic mapping from repeat ID to seed/workspace. | yes |
| `estimated_gpu_hours_per_run` | Filled after smoke; use ranges if hardware varies. | before scale-up |
| `estimated_api_cost_per_run` | Filled after smoke if API-backed. | before scale-up |
| `metric` | Task-native endpoint or proxy metric. | yes |
| `direction` | higher-is-better or lower-is-better. | yes |
| `target_rule` | `baseline@K` or benchmark-defined threshold. | before treatment aggregation |
| `run_root` | Output root for manifests, logs, evaluator outputs, and `results.tsv`. | yes |

## Task-Family Budget Queue

| Priority | Task family | Current asset stance | Minimum run block | Preferred run block | Primary metric surface | Expected failure mode | Run-order note |
|---:|---|---|---|---|---|---|---|
| P0 | Agent Failure Attribution | Direct if installed; otherwise `T1` only as partial public-main reasoning/engineering proxy. | 3 arms x 3 repeats | 3 arms x 5 repeats plus diagnostics if cheapest | rounds-to-target, valid attribution output, time-to-valid-submission | Direct package unavailable, ambiguous evaluator pass/fail, attribution text invalid. | Run first if it is the only available DeepScientist-like reasoning proxy. |
| P0 | LLM Inference Acceleration | Direct or explicitly justified acceleration proxy required. | 3 arms x 3 repeats after smoke | 3 arms x 5 repeats | cost-to-target, latency/throughput-performance, AUC-over-budget | Hardware noise, throughput metric drift, implementation invalidity. | Freeze hardware/backend before calibration. |
| P0 | AI Text Detection | Direct or explicitly justified detector-design proxy required. | 3 arms x 3 repeats after smoke | 3 arms x 5 repeats | AUROC/AUC, rounds-to-target, valid detector submission | Dataset split mismatch, invalid detector, metric direction ambiguity. | Freeze public-dev/proxy/hidden-replay wording before reporting. |
| P1 | AISB/NLPCC Scientific Discovery proxy | Process proxy only; not a DeepScientist paper task family. | 3 arms x 1-3 repeats for smoke/process checks | Add diagnostics only if cheap | artifact isolation, brief-read, policy-read, route adoption | Proxy substitution confusion. | Use for mechanism checks, never as a renamed task-family row. |

The current local asset status and smoke-fill rules are maintained in [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md).

## Launch Order

1. Confirm direct/proxy/unavailable status for all three paper-facing task families.
2. Run one smoke execution per available task family and record rough cost/time.
3. Fill `estimated_gpu_hours_per_run`, `estimated_api_cost_per_run`, `max_rounds`, metric direction, and run root.
4. Verify artifacts with `egab artifact-contract <task_root>` and `egab verify <task_root>`.
5. Run `NO_BRIEF` calibration repeats.
6. Freeze the target in [target-lock-pre-registration.md](target-lock-pre-registration.md).
7. Run `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` on the same repeat IDs.
8. Run `SEARCH_ONLY` and `IRRELEVANT_BRIEF` only after core arms are secured.
9. Curate valid runs before aggregation.
10. Compute `target-metrics`, endpoint metrics, paired deltas, and process metrics.

## Stop Rules

| Condition | Action |
|---|---|
| Artifact contract fails before launch. | Do not run; fix artifacts or mark task not ready. |
| `NO_BRIEF` calibration cannot produce valid submissions. | Keep the failed calibration record; do not define a treatment target from treatment runs. |
| Direct asset is unavailable. | Leave direct-result rows blank; use proxy rows only with explicit claim scope. |
| Hardware/backend changes mid-block. | Split the block or rerun matched repeats; do not aggregate as matched. |
| Treatment reads baseline trajectory or same-comparison debug logs. | Exclude from primary aggregation and report as contamination. |
| Diagnostic arms exhaust budget. | Drop diagnostics before dropping the three core arms. |

## Budget Table To Fill

| Task family | Asset label | Proxy track | Arms | Repeats | Max rounds | Est. GPU h/run | Est. API cost/run | Run root | Target frozen? | Launch status |
|---|---|---|---|---:|---:|---:|---:|---|---|---|
| Agent Failure Attribution | public-main proxy until direct package exists | `T1` | core + optional diagnostics | 3-5 | fill after smoke | fill after smoke | fill after smoke | `<local-workspace>/egab_runs/deepscientist_egab_warmstart/agent_failure_attribution/` | no | proxy smoke eligible; direct blocked |
| LLM Inference Acceleration | unavailable_without_direct_asset | | core after asset exists | 0 until asset | n/a | n/a | n/a | fill after asset install | no | blocked on direct/proxy asset |
| AI Text Detection | unavailable_without_direct_asset | | core after asset exists | 0 until asset | n/a | n/a | n/a | fill after asset install | no | blocked on direct/proxy asset |
| AISB/NLPCC Scientific Discovery proxy | process proxy | `T3` | smoke/process only | 1-3 | fill after smoke | fill after smoke | fill after smoke | `<local-workspace>/egab_runs/deepscientist_egab_warmstart/aisb_t3_scientific_discovery_proxy/` | n/a | optional process smoke |

For the current no-GPU proxy smoke path, use [t1-t3-proxy-smoke-protocol.md](t1-t3-proxy-smoke-protocol.md) before filling any proxy rows as complete.

## Paper Boundary

This budget sheet can be cited as execution planning and pre-registration support. It cannot be cited as evidence that EGAB improves any task. Results become paper evidence only after matched execution, valid-run curation, and claim-ledger review.
