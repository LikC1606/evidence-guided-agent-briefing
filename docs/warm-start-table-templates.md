# Warm-Start Table Templates

This document is the Day 4 no-GPU deliverable. It freezes the table structure, target rules, and reporting conventions for EGAB warm-start experiments before GPU runs begin.

## Purpose

The paper's primary empirical question is whether EGAB helps a fixed downstream research agent reach the same cold-start target quality in fewer rounds, less time, or lower cost.

Therefore each task needs:

1. a predeclared `NO_BRIEF` calibration target;
2. matched arm comparisons against the same target;
3. process metrics showing whether the prior was actually read and used;
4. valid-run curation before endpoint aggregation.

## Target Lock Protocol

The target is locked before treatment results are inspected.

| Step | Action | Output |
|---|---|---|
| 1 | Run or select `NO_BRIEF` cold-start calibration under the same task, evaluator, model/backend, and budget. | Calibration run IDs and scores by round. |
| 2 | Choose `K` before EGAB treatment aggregation. | `baseline@K` declaration. |
| 3 | Define target quality using `NO_BRIEF` at `K` or a benchmark-defined threshold. | `target_rule`. |
| 4 | Freeze metric direction and target threshold. | Higher-is-better or lower-is-better rule. |
| 5 | Run non-control arms against the frozen target. | `rounds_to_target`, `cost_to_target`, `time_to_valid_submission`. |

Do not choose the target after seeing `FREE_TEXT_BRIEF` or `VERIFIED_POLICY_BRIEF` results.

## Target Lock Table

| Task family | Asset label | Proxy track | Metric | Direction | Calibration source | K | Target threshold | Target rule | Frozen before treatment? |
|---|---|---|---|---|---|---:|---:|---|---|
| Agent Failure Attribution | direct/proxy/unavailable | | attribution score or proxy metric | higher/lower | `NO_BRIEF` calibration run IDs | | | `baseline@K` or benchmark threshold | yes/no |
| LLM Inference Acceleration | direct/proxy/unavailable | | throughput/latency-performance | higher/lower | `NO_BRIEF` calibration run IDs | | | `baseline@K` or benchmark threshold | yes/no |
| AI Text Detection | direct/proxy/unavailable | | AUROC/AUC/proxy metric | higher/lower | `NO_BRIEF` calibration run IDs | | | `baseline@K` or benchmark threshold | yes/no |

## Main Warm-Start Summary Table

This is the main table for the DeepScientist task-family evaluation once runs exist.

| Task family | Asset label | Proxy track | Arm | Repeats | Target rule | Reached target | Median rounds_to_target | Mean cost_to_target | Mean time_to_valid_submission | AUC_over_budget | Valid-run rate | Claim scope |
|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| Agent Failure Attribution | direct/proxy/unavailable | | `NO_BRIEF` | | | | | | | | | calibration/control |
| Agent Failure Attribution | direct/proxy/unavailable | | `FREE_TEXT_BRIEF` | | same target | | | | | | | matched warm-start |
| Agent Failure Attribution | direct/proxy/unavailable | | `VERIFIED_POLICY_BRIEF` | | same target | | | | | | | matched warm-start |
| LLM Inference Acceleration | direct/proxy/unavailable | | `NO_BRIEF` | | | | | | | | | calibration/control |
| LLM Inference Acceleration | direct/proxy/unavailable | | `FREE_TEXT_BRIEF` | | same target | | | | | | | matched warm-start |
| LLM Inference Acceleration | direct/proxy/unavailable | | `VERIFIED_POLICY_BRIEF` | | same target | | | | | | | matched warm-start |
| AI Text Detection | direct/proxy/unavailable | | `NO_BRIEF` | | | | | | | | | calibration/control |
| AI Text Detection | direct/proxy/unavailable | | `FREE_TEXT_BRIEF` | | same target | | | | | | | matched warm-start |
| AI Text Detection | direct/proxy/unavailable | | `VERIFIED_POLICY_BRIEF` | | same target | | | | | | | matched warm-start |

If a row is proxy-only, `Claim scope` must say `public-main proxy`, `process proxy`, or `internal pilot`. Do not leave it ambiguous.

## Per-Repeat Result Table

Use this table before aggregation.

| Run ID | Task family | Asset label | Proxy track | Arm | Repeat | Seed | Budget | Metric | Direction | Final score | Best score | Reached target? | rounds_to_target | cost_to_target | time_to_valid_submission | Status |
|---|---|---|---|---|---:|---|---|---|---|---:|---:|---|---:|---:|---:|---|
| | | | | | | | | | | | | | | | | |

Rules:

- If target is not reached, mark `Reached target? = no` and treat `rounds_to_target` as censored.
- If a run is excluded, keep it in this table but set `Status = excluded` and explain the reason in the curation table.
- Do not aggregate unmatched repeats as if they were matched.

## Mechanism Table

This table supports the claim that EGAB changed search behavior, not merely endpoint score.

| Task family | Asset label | Proxy track | Arm | brief_read_rate | policy_read_rate | evidence_use_rate | route_adoption_rate | invalid_proposal_rate | evaluator_pass_rate | contamination_rate |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Agent Failure Attribution | direct/proxy/unavailable | | `NO_BRIEF` | 0 | 0 | | | | | |
| Agent Failure Attribution | direct/proxy/unavailable | | `FREE_TEXT_BRIEF` | | 0 | | | | | |
| Agent Failure Attribution | direct/proxy/unavailable | | `VERIFIED_POLICY_BRIEF` | | | | | | | |

Add task rows as runs complete. For `NO_BRIEF`, any nonzero EGAB artifact read is contamination.

## Valid-Run Curation Table

Every run must be classified before it enters a main result table.

| Run ID | Task family | Arm | Repeat | Included? | Exclusion reason | Artifact hash match? | Budget matched? | Evaluator matched? | Hidden-reference access? | Notes |
|---|---|---|---:|---|---|---|---|---|---|---|
| | | | | yes/no | | yes/no | yes/no | yes/no | yes/no | |

Primary aggregation includes only rows with:

- `Included? = yes`;
- artifact hash matched;
- budget matched;
- evaluator matched;
- hidden-reference access = no;
- no forbidden artifact exposure.

## Paired Delta Table

Use paired deltas when the same repeat/seed exists across arms.

| Task family | Asset label | Comparison | Metric | Direction | Matched repeats | Mean delta | Bootstrap 95% CI | Wins / Ties / Losses | Interpretation |
|---|---|---|---|---|---:|---:|---|---|---|
| | | `VERIFIED_POLICY_BRIEF` vs `NO_BRIEF` | `rounds_to_target` | lower is better | | | | | |
| | | `VERIFIED_POLICY_BRIEF` vs `FREE_TEXT_BRIEF` | `AUC_over_budget` | higher/lower | | | | | |
| | | `FREE_TEXT_BRIEF` vs `NO_BRIEF` | `rounds_to_target` | lower is better | | | | | |

Use effect sizes, intervals, and win counts. Do not rely on p-values for small-N claims.

## Caption Requirements

Every experimental table caption should state:

- task family and asset label;
- direct/proxy/public-dev/internal-pilot status;
- arms;
- repeat count and budget;
- metric direction;
- target rule;
- whether the result is matched, diagnostic, exploratory, or process-only;
- whether hidden replay or official leaderboard scoring was used.

Template:

> Warm-start summary for `{task_family}` (`{asset_label}`, `{proxy_track}`). The target is frozen from `{target_rule}` before treatment aggregation. Scores are `{public-dev/proxy/direct}` and are not official hidden-replay scores unless stated. Lower/higher values indicate better performance according to `{metric}`. Runs violating the artifact-isolation or valid-run curation contract are excluded from primary aggregation and listed separately.

## Metric Direction Rules

| Metric type | Example | Direction | Reporting rule |
|---|---|---|---|
| Error/loss | `val_bpb`, MAE, latency | lower is better | Lower `rounds_to_target` and lower AUC-loss are better. |
| Score/accuracy | AUROC, accuracy, normalized score | higher is better | Higher AUC-score and earlier target reach are better. |
| Cost/time | token cost, wall-clock, API cost | lower is better | Report only after valid-run curation. |
| Process failure | invalid proposal, contamination, crash | lower is better | Contamination should be zero for paper-facing runs. |
| Process compliance | brief read, policy read, evaluator pass | higher is better | Endpoint interpretation is weak if compliance is absent. |

## No-GPU Dry-Run Check

Before GPU runs, create one mock manifest and one mock table row per task family/arm to verify:

- column names are stable;
- metric direction is explicit;
- censored target failures can be represented;
- proxy rows cannot be mistaken for direct rows;
- valid-run curation can exclude contaminated rows without deleting them.
