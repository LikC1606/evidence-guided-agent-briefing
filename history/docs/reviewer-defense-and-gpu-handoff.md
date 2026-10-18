# Reviewer Defense and GPU Handoff

This document is the reviewer-defense and GPU-handoff work-package deliverable. It turns likely reviewer objections into explicit design checks, and it gives the GPU operator a launch-and-analysis checklist that does not require redesigning the paper once compute is available.

## Purpose

The paper's defensible claim is warm-start efficiency and auditability: EGAB supplies an auditable pre-run prior to a fixed DeepScientist-style downstream system and tests whether that prior reaches the same cold-start target in fewer rounds, less time, or lower cost.

This document protects that claim by fixing:

- reviewer-facing answers to common confounds;
- go/no-go rules for direct, proxy, and unavailable DeepScientist task-family assets;
- GPU launch prerequisites;
- matched repeat and target-lock order;
- valid-run curation and table-filling order.

It does not add experimental results.

Two companion guardrails complete the handoff:

- [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) records the current local direct/proxy/unavailable status and smoke-fill order.
- [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) fixes minimal/preferred/fallback run blocks, launch priority, and stop rules.
- [failure-result-writing-templates.md](failure-result-writing-templates.md) fixes conservative paper wording for mixed, weak, censored, proxy-only, unavailable, or contaminated outcomes.

## Reviewer Defense Matrix

| Reviewer concern | Design response | Required evidence or table | Paper wording rule |
|---|---|---|---|
| "Is EGAB just a longer prompt?" | Include `FREE_TEXT_BRIEF` and, when affordable, `IRRELEVANT_BRIEF`. Keep evidence-pool equality between prose and policy arms, and record approximate token length for diagnostic arms. | Arm manifest, artifact hashes, optional length table, main warm-start table. | If irrelevant context helps as much as EGAB, report that as a boundary; do not claim policy-specific gain. |
| "Is the effect just retrieval?" | Separate `SEARCH_ONLY` from `VERIFIED_POLICY_BRIEF`. The search-only arm may see retrieved evidence summaries but not reviewed memo, agent brief, or policy IR. | Component/mechanism table with search-only rows; evidence fingerprint. | If search-only matches or beats policy, claim retrieval relevance and auditability, not structured-policy superiority. |
| "Did treatment use baseline results?" | Treatment artifacts must be generated before matched execution and must not include same-comparison `NO_BRIEF` trajectories, endpoint scores, debug logs, or failure histories. | `artifact_bundle_manifest.json`, `pre_run_only = true`, artifact hashes, generated timestamp, read-order audit. | Call EGAB a warm-start prior only when artifacts are pre-run-only. Otherwise move the run to diagnostic analysis. |
| "Did the downstream system change?" | Hold downstream agent, model/backend, evaluator, task package, budget, seed/repeat, and allowed edit surface fixed within each matched repeat. | Run manifest, valid-run curation table. | Endpoint differences are prior effects only within matched configurations. |
| "Are proxy tasks being renamed as DeepScientist tasks?" | Use real task-family names only for paper-facing fields: Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection. Keep `T1`, `T3`, `B4`, `B6`, and `B8` only as `proxy_track`, `asset_id`, or `catalog_id`. | DeepScientist task-family mapping; table fields `task_family`, `asset_label`, `proxy_track`. | Never average direct, proxy, and internal-pilot rows into one headline DeepScientist score. |
| "Are public-dev scores official leaderboard results?" | Label public-dev/package evaluator results separately from organizer hidden replay. | Caption, result table `Claim scope`, run manifest. | Say "public-dev" or "proxy" unless official hidden replay was performed. |
| "Is the sample too small for statistical claims?" | Report paired deltas, bootstrap intervals, matched repeat counts, and win/tie/loss counts. Avoid strong significance language for small-N results. | Paired delta table, per-repeat table. | Use effect-size and uncertainty language rather than p-value-driven claims. |
| "What if final endpoint does not improve?" | The primary question is time/round/cost to reach a frozen cold-start target, plus AUC over budget. Final endpoint is secondary. | Target-lock table, warm-start summary, endpoint metrics. | A mixed endpoint result can still support warm-start efficiency if target reach or AUC improves under the predeclared protocol. |
| "Are invalid or failed runs cherry-picked away?" | Keep every attempted run in the curation table. Exclude only by predeclared rules: contamination, unmatched budget, missing artifacts, evaluator mismatch, hidden-reference access, incomplete run, or stale workspace. | Valid-run curation table. | Report exclusion counts and reasons before aggregation. |
| "Is human expertise overstated?" | Distinguish independent human review from proxy/model-assisted review. | Review surface metadata in artifact manifest. | Do not claim independent human validation unless real independent reviewer edits or scores exist. |
| "Does the policy over-constrain exploration?" | Track route adoption, pivot latency, invalid proposal rate, repeated failures, and endpoint changes. | Mechanism table and route audit. | If policy hurts a task, report it as evidence-route mismatch or policy over-constraint, not as a hidden failure. |
| "Why not average the three DeepScientist task families?" | The task families stress different abilities: attribution reasoning, inference optimization, and detector design. | Side-by-side task-family table. | Report Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection side by side. |

## Minimum Reviewer-Ready Evidence Package

Before the paper makes a primary matched claim, the following items should exist for the reported task family or proxy:

| Item | Required source |
|---|---|
| Task identity and direct/proxy status | [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md) |
| Arm exposure contract | [artifact-isolation-contract.md](artifact-isolation-contract.md) |
| Artifact bundle manifest and hashes | [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md) |
| Target-lock and table structure | [warm-start-table-templates.md](warm-start-table-templates.md) |
| Analysis interface | [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md) |
| Frozen target pre-registration | [target-lock-pre-registration.md](target-lock-pre-registration.md) |
| Claim status discipline | [paper-claim-ledger.md](paper-claim-ledger.md) |
| Asset status and smoke plan | [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) |
| GPU run budget and stop rules | [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) |
| Mixed/failure result wording | [failure-result-writing-templates.md](failure-result-writing-templates.md) |
| Per-run inclusion and exclusion decisions | Valid-run curation table from `egab curate` or equivalent |
| Endpoint, target, and paired comparison outputs | `egab endpoint-metrics`, `egab target-metrics`, and `egab compare` outputs |
| Mechanism/process outputs when traces exist | `egab process-metrics` outputs |

## GPU Handoff Preconditions

Do not launch a primary matched run until these checks pass:

| Check | Pass condition | If failed |
|---|---|---|
| Task asset identity | Task package is direct, or the proxy label is explicit before execution. | Do not fill direct-result rows. |
| Fresh workspace | Each task/arm/repeat starts from a clean workspace or immutable baseline snapshot. | Recreate workspace or mark diagnostic. |
| Artifact hashes | Mounted artifacts match `artifact_hashes.csv`. | Regenerate artifacts before execution. |
| Artifact exposure contract | `egab artifact-contract <task_root>` passes. | Fix arm artifacts before execution. |
| Evidence equality | `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` share the same evidence fingerprint. | Regenerate one or both arms from the same retained evidence pool. |
| No-brief isolation | `NO_BRIEF` has no memo, evidence registry, brief, policy, or EGAB mount path. | Exclude or rerun. |
| Policy verification | `policy_ir.json` validates for `VERIFIED_POLICY_BRIEF`. | Fix artifact; do not run treatment. |
| Frozen backend | Model/backend, evaluator, budget, seed, and allowed edit surface are declared. | Freeze config first. |
| Manifest write path | Run manifest location is known before the first autonomous action. | Create path and manifest template first. |

## Task-Family Launch Matrix

| Task family | Direct asset status at launch | Minimum launch action | Reporting rule |
|---|---|---|---|
| Agent Failure Attribution | Direct if installed; otherwise `T1` only as partial public-main proxy. | Run `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` with at least 3 matched repeats. | Direct rows require direct package; `T1` rows must say partial public-main reasoning/engineering proxy. |
| LLM Inference Acceleration | Direct package or explicitly justified acceleration proxy required. | If direct/proxy exists, run the same three-arm matched protocol. | Leave direct endpoint fields blank if no asset exists. |
| AI Text Detection | Direct package or explicitly justified detector-design proxy required. | If direct/proxy exists, run the same three-arm matched protocol. | Leave direct endpoint fields blank if no asset exists. |
| AISB/NLPCC Scientific Discovery proxy | Not a DeepScientist paper task family. | Use only for process, artifact-isolation, and warm-start-mechanics checks. | Never rename this row as any of the three paper task families. |

## Matched Run Order

Use the same repeat IDs across arms. A conservative execution order is:

1. Install or confirm task package identity.
2. Update [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) if direct assets have changed.
3. Fill the launch block in [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) after smoke cost/time is known.
4. Generate or verify task artifact bundle.
5. Run `NO_BRIEF` calibration repeats.
6. Freeze `baseline@K`, metric direction, target threshold, budget, and endpoint table columns.
7. Run `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` on the same repeats.
8. If compute allows, run `SEARCH_ONLY` and `IRRELEVANT_BRIEF` diagnostics.
9. Curate all attempted runs before endpoint aggregation.
10. Compute endpoint metrics, paired deltas, process metrics, and report package.
11. Use [failure-result-writing-templates.md](failure-result-writing-templates.md) before drafting weak or mixed result paragraphs.

Do not choose the target after inspecting treatment results.

## Directory and Manifest Convention

Use one run root per task family or proxy:

```text
<local-workspace>/egab_runs/gpu_matched/
  agent_failure_attribution/
    artifacts/
    repeats/
      r001/
        NO_BRIEF/
        FREE_TEXT_BRIEF/
        VERIFIED_POLICY_BRIEF/
    analysis/
  llm_inference_acceleration/
  ai_text_detection/
  aisb_t3_scientific_discovery_proxy/
```

Each arm/repeat should write:

- `run_manifest.json`;
- `artifact_mount_manifest.json`;
- downstream execution logs;
- evaluator output;
- `results.tsv`;
- route or trace summary when available.

## Runner Command Template

The exact DeepScientist runner may differ by installed package. The command should nevertheless expose the same fields:

```bash
<deepscientist_runner> \
  --task <task_package_or_proxy> \
  --workspace <fresh_workspace> \
  --seed <repeat_seed> \
  --budget-rounds <budget_rounds> \
  --arm <NO_BRIEF|FREE_TEXT_BRIEF|VERIFIED_POLICY_BRIEF> \
  --arm-manifest <artifact_mount_manifest.json> \
  --output-dir <run_dir>
```

If the runner cannot accept an `--arm` flag, record the arm in `run_manifest.json` and control the mounted artifact directory externally. The paper claim depends on the actual artifact exposure, not on the flag name.

## Post-Run Analysis Order

After runs finish, fill paper artifacts in this order:

| Step | Output | Why it comes first |
|---|---|---|
| 1 | Integrated run summary | Collects every attempted run before exclusion. |
| 2 | Valid-run curation table | Prevents cherry-picking and contamination. |
| 3 | Target-lock table | Shows the target was frozen from control calibration. |
| 4 | Per-repeat table | Preserves matched repeat structure. |
| 5 | Endpoint metrics by arm | Computes best@K, AUC@K, and task-native metrics. |
| 6 | Paired delta table | Reports matched treatment-control differences. |
| 7 | Mechanism table | Interprets whether the prior was read and used. |
| 8 | Main warm-start summary | Summarizes only curated, matched, labeled evidence. |

Use the existing analysis commands from [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md) whenever possible.

## Paper-Ready Boundary Text

The following paragraph is safe to reuse in the paper or appendix:

> To reduce prompt-length, retrieval-only, and leakage confounds, each matched run uses a predeclared artifact contract. The no-brief arm receives no EGAB artifacts. The free-text and verified-policy arms share the same retained evidence fingerprint, while only the verified-policy arm receives `policy_ir.json`. Treatment artifacts are generated before execution and cannot use same-comparison baseline trajectories or endpoint scores. Runs with artifact contamination, unmatched budgets, evaluator changes, stale workspaces, or hidden-reference access are excluded from primary aggregation and listed in the valid-run curation table. DeepScientist task-family results are reported under their real task names, with proxy and public-dev rows labeled explicitly.

## Completion Criteria

This work package is complete when:

- this reviewer-defense matrix is linked from the paper draft and asset catalog;
- the no-GPU plan's reviewer-defense deliverable points to this document;
- the asset smoke plan is linked from the GPU budget and handoff docs;
- the GPU run budget sheet and failure-result templates are linked from the no-GPU plan, asset catalog, and handoff;
- the GPU launch checklist names direct/proxy/unavailable behavior for all three DeepScientist task families;
- no new endpoint claims are introduced without runs;
- documentation links and whitespace checks pass.
