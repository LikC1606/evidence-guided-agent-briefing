# Artifact Isolation Contract

This document is the Day 2 no-GPU method deliverable. It turns the EGAB ablation design into a checkable contract for paper-facing experiments.

## Purpose

EGAB studies the pre-execution prior supplied to a fixed downstream research agent. The causal unit is the information visible before the first autonomous action. Therefore each arm must expose only the artifacts declared by its contract.

This contract protects three claims:

- `NO_BRIEF` is a true cold-start control.
- `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` differ by policy structure, not by evidence pool.
- EGAB treatment artifacts are pre-run priors, not post-run feedback from baseline trajectories.

## Global Invariants

| Invariant | Rule | Violation |
|---|---|---|
| Fixed downstream agent | Same downstream agent, model/backend, task package, evaluator, budget, seed, and allowed edit surface within a matched repeat. | Arm cannot be used for causal prior comparison. |
| Pre-execution boundary | Treatment artifacts are generated before the run and cannot use `NO_BRIEF` trajectories, endpoint scores, debug logs, or failed-route histories from the same matched comparison. | Result becomes post-run feedback, not warm start. |
| Fresh workspace | Each arm/repeat starts from a clean task workspace or a declared immutable baseline snapshot. | Exclude or report as contaminated. |
| Evidence-pool equality | `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` share the same retained evidence fingerprint unless the difference is explicitly studied. | Confounds evidence amount with policy structure. |
| No hidden references | No arm may access hidden labels, organizer-only rubrics, private replay results, or non-public benchmark answers. | Exclude from paper-facing result. |
| Stable artifact hash | Every mounted artifact bundle has a recorded hash before execution. | Exclude from primary table if hash cannot be reconstructed. |

## Arm Mount Matrix

| Arm | Required mounted artifacts | Forbidden artifacts | Expected first-read behavior | Paper role |
|---|---|---|---|---|
| `NO_BRIEF` | Empty arm declaration only; public task package and default downstream instructions | EGAB memo, evidence registry, evidence summaries, `free_text_brief.md`, `agent_brief.md`, `policy_ir.json`, treatment mount manifests | No read of EGAB artifact path | Cold-start baseline |
| `SEARCH_ONLY` | Retrieved evidence summary and source list only | Reviewed memo, `agent_brief.md`, `policy_ir.json`, policy-derived checklist | Reads search/evidence summary if it uses prior context | Retrieval-only diagnostic |
| `FREE_TEXT_BRIEF` | `free_text_brief.md` generated from the retained evidence pool | `policy_ir.json`, structured policy checklist, verified-policy mount manifest | Reads `free_text_brief.md` before substantive task action | Prose-prior control |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`, `policy_ir.json`, verified-policy mount manifest | Baseline trajectory, post-run debug log, hidden answer material | Reads `agent_brief.md` and `policy_ir.json` before substantive task action | Main EGAB treatment |
| `IRRELEVANT_BRIEF` | Task-irrelevant brief of similar length | Task-specific evidence, reviewed memo, `policy_ir.json`, hidden answer material | Reads irrelevant brief if it uses prior context | Prompt-length/context negative control |

## Required Manifest Fields

Each run should record an arm manifest before execution.

| Field | Meaning |
|---|---|
| `run_id` | Unique run identifier. |
| `task_family` | Paper-facing task family or explicitly labeled proxy. |
| `asset_label` | `direct`, `public-main-proxy`, `internal-pilot`, or `unavailable`. |
| `arm` | One of the declared arms. |
| `repeat` | Matched repeat ID. |
| `seed` | Downstream seed or deterministic run identifier, if available. |
| `budget` | Round, time, token, API, or GPU budget. |
| `mounted_artifacts` | Exact files visible to the downstream agent. |
| `forbidden_artifacts` | Files that must not be visible to this arm. |
| `artifact_bundle_hash` | Hash over mounted artifacts and manifest. |
| `evidence_fingerprint` | Hash or stable ID for the retained evidence pool. |
| `read_order_expectation` | Expected first relevant artifact reads. |
| `generated_at` | Timestamp for artifact generation. |
| `pre_run_only` | Boolean declaration that treatment artifacts do not use same-comparison baseline trajectories. |

## Pre-Run Checks

| Check | Required for | Pass condition |
|---|---|---|
| Arm manifest exists | All arms | Manifest names arm, mounted artifacts, forbidden artifacts, hashes, and budget. |
| No-brief negative isolation | `NO_BRIEF` | Workspace contains no EGAB memo, evidence summary, brief, policy, or treatment mount. |
| Evidence fingerprint match | `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Both arms share the same evidence fingerprint. |
| Policy schema verification | `VERIFIED_POLICY_BRIEF` | `policy_ir.json` validates and links to existing evidence IDs. |
| Brief-policy consistency | `VERIFIED_POLICY_BRIEF` | `agent_brief.md` recommendations are represented in `policy_ir.json`. |
| Diagnostic leakage check | `SEARCH_ONLY`, `IRRELEVANT_BRIEF` | Search-only has no policy; irrelevant brief has no task-specific evidence. |
| Hidden-reference scan | All arms | Mounted artifacts contain no hidden labels, private replay outputs, or organizer-only materials. |

## Post-Run Audit

| Audit | Required for | Interpretation |
|---|---|---|
| Artifact read trace | All non-empty arms | Confirms whether the downstream agent actually read the intended prior artifact. |
| No-brief contamination scan | `NO_BRIEF` | Any read or quotation of EGAB artifacts contaminates the control. |
| Verified-policy read order | `VERIFIED_POLICY_BRIEF` | Preferred order is `agent_brief.md` then `policy_ir.json` before substantive task actions. |
| Route adoption audit | `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Measures whether proposed routes match brief or policy route families. |
| Invalid-action audit | All arms | Records task, evaluator, format, budget, or edit-surface violations. |
| Valid-submission audit | Benchmark tasks | Records whether the evaluator accepts the generated artifact or submission. |
| Exclusion table | All arms | Every excluded run has an explicit reason. |

## Exclusion Rules

Exclude from the primary paper table if any of the following occurs:

- `NO_BRIEF` sees EGAB artifacts.
- `FREE_TEXT_BRIEF` sees `policy_ir.json` or structured policy checklists.
- `VERIFIED_POLICY_BRIEF` lacks either `agent_brief.md` or `policy_ir.json`.
- `SEARCH_ONLY` sees reviewed memo, `agent_brief.md`, or `policy_ir.json`.
- `IRRELEVANT_BRIEF` contains task-specific evidence or hidden benchmark information.
- A treatment artifact was regenerated using baseline trajectories from the same matched comparison.
- The run uses unmatched budget, seed, evaluator, task package, or downstream agent.
- The artifact bundle hash cannot be matched to the pre-run manifest.

Excluded runs may be reported as diagnostic evidence if the reason is explicit and the paper does not use them for causal endpoint claims.

## Paper Method Text

The following wording can be used in the Method section:

> EGAB treats the pre-execution information state as the manipulated variable. Before each run, an arm manifest declares exactly which artifacts are mounted and which artifacts are forbidden. The no-brief control receives no EGAB memo, evidence summary, brief, policy, or mount artifact. The prose and structured-policy arms share the same retained evidence fingerprint, while only the structured arm receives `policy_ir.json`. Treatment artifacts are generated before execution and cannot use baseline trajectories, endpoint scores, or same-comparison debug logs. Runs that violate the artifact contract are excluded from primary aggregation and listed in a valid-run curation table.

## GPU Handoff Checklist

Before launching matched runs:

- generate arm artifacts from a fixed evidence pool;
- record `artifact_bundle_hash` and `evidence_fingerprint`;
- create fresh workspace per task/arm/repeat;
- verify `NO_BRIEF` negative isolation;
- verify `policy_ir.json` and brief-policy consistency;
- freeze seed, evaluator, budget, and backend;
- write manifest before the first autonomous action;
- save trace logs for read-order and contamination audit.
