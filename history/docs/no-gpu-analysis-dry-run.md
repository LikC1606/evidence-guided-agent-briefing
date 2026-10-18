# No-GPU Analysis Dry Run

This document is the Day 6 no-GPU deliverable. It defines the analysis interface that should work before any GPU-heavy experiment finishes.

## Purpose

The analysis pipeline should be tested with mock or minimal runs before real DeepScientist runs arrive. This catches table, metric-direction, curation, and matched-seed issues while they are still cheap to fix.

No-GPU dry run does not provide endpoint evidence. It verifies that the analysis path can accept curated runs and produce paper-facing artifacts.

## Existing CLI Chain

Use the existing EGAB tools whenever possible:

```bash
python egab.py curate <integrated_run_summary.csv> \
  --table-name warm_start_main \
  --allowed-root <run_root_name> \
  --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF \
  --policy-required-arms VERIFIED_POLICY_BRIEF \
  --claim-tier primary_matched \
  --require-arm-artifact-contract \
  --output-json <analysis_dir>/valid_run_summary.json \
  --output-csv <analysis_dir>/main_valid_runs.csv

python egab.py endpoint-metrics \
  --valid-run-csv <analysis_dir>/main_valid_runs.csv \
  --output-dir <analysis_dir>/endpoint_metrics \
  --horizons 1,3,5 \
  --score-direction max

python egab.py target-metrics \
  --valid-run-csv <analysis_dir>/main_valid_runs.csv \
  --output-dir <analysis_dir>/target_metrics \
  --target-threshold <frozen_threshold> \
  --score-direction max \
  --target-rule baseline@K

python egab.py compare \
  <analysis_dir>/endpoint_metrics/endpoint_metrics_by_arm.json \
  --control-arm NO_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics best_at_1,auc_at_1,best_at_3,auc_at_3,best_at_5,auc_at_5 \
  --output-dir <analysis_dir>/endpoint_comparison
```

If process traces are available:

```bash
python egab.py process-metrics <route_trajectory_summary.json> \
  --output-dir <analysis_dir>/process_metrics
```

Generate a report only after curation, process metrics, endpoint metrics, and comparisons exist.

## Minimal Mock File Tree

For no-GPU dry run, create a temporary ignored directory such as `tmp/no_gpu_analysis_dry_run/`:

```text
tmp/no_gpu_analysis_dry_run/
  integrated_run_summary.csv
  runs/
    no_brief_s1/results.tsv
    free_text_s1/results.tsv
    verified_policy_s1/results.tsv
  analysis/
```

`tmp/` is ignored by git, so these files should not be committed.

## Minimal `results.tsv`

`endpoint-metrics` reads each valid run's `results.tsv`. It accepts score columns such as `score`, `best_score`, `best_score_so_far`, `val_bpb`, or `best_val_bpb_so_far`.

Example for a higher-is-better proxy metric:

```tsv
round	score
1	0.40
2	0.48
3	0.52
```

Example for a lower-is-better proxy metric:

```tsv
round	val_bpb
1	4.20
2	4.10
3	4.05
```

## Minimal Curated Valid-Run CSV

`endpoint-metrics` requires the curated CSV to include at least:

| Column | Meaning |
|---|---|
| `arm` | `NO_BRIEF`, `FREE_TEXT_BRIEF`, or `VERIFIED_POLICY_BRIEF`. |
| `seed_base` | Matched seed or repeat identifier. |
| `run_dir` | Directory containing `results.tsv`. |
| `run_root` | Optional root used to resolve relative `run_dir`. |

The curation step can produce this CSV from a richer `integrated_run_summary.csv`. For dry-run-only endpoint aggregation, a hand-written `main_valid_runs.csv` with those columns is enough.

## Integrated Run Summary Columns

For full curation, include these columns in `integrated_run_summary.csv`:

| Column | Required? | Notes |
|---|---|---|
| `run_root` | yes | Must match `--allowed-root`. |
| `run_dir` | yes | Contains `results.tsv`. |
| `arm` | yes | One of the declared arms. |
| `seed_base` | yes | Matched repeat ID. |
| `status` | yes | Must be `complete` for inclusion. |
| `candidate_runs` | yes | Should equal `max_runs`. |
| `max_runs` | yes | Declared budget. |
| `route_rounds` | recommended | Should equal `candidate_runs` when route logs exist. |
| `context_contract_ok` | yes | `true` for paper-facing inclusion. |
| `policy_ir_verified` | required for policy arms | `true` for `VERIFIED_POLICY_BRIEF`. |
| `mounted_artifacts` | required when artifact contract is checked | Copied from `artifact_hashes.csv`. |
| `expected_artifact_hash` | required when artifact contract is checked | Copied from `artifact_hashes.csv`. |
| `mounted_artifact_hash` | required when artifact contract is checked | Actual mounted hash observed by the run. |

## Warm-Start Derived Metrics

The existing endpoint tool reports `best@K` and `AUC@K`. The `target-metrics` tool reports warm-start target metrics:

| Metric | Dry-run computation |
|---|---|
| `rounds_to_target` | First round where best-so-far reaches the frozen target; censored if never reached. |
| `cost_to_target` | First cumulative cost at target reach; blank if no cost log exists. |
| `time_to_valid_submission` | First timestamp or round with evaluator-valid output. |
| `AUC_over_budget` | Existing `auc_at_K` or task-specific best-so-far area. |
| `valid_run_rate` | Included runs divided by all attempted runs after curation. |

Use [target-lock-pre-registration.md](target-lock-pre-registration.md) to freeze the threshold before treatment aggregation.

## Expected Outputs

| Output | Source command | Required for paper |
|---|---|---|
| `valid_run_summary.json` | `egab curate` | Valid-run curation and exclusion accounting. |
| `main_valid_runs.csv` | `egab curate` | Input to endpoint metrics. |
| `endpoint_metrics_by_arm.json` | `egab endpoint-metrics` | best@K and AUC@K summaries. |
| `target_metrics_by_arm.json` | `egab target-metrics` | target reach, `rounds_to_target`, `cost_to_target`, and `time_to_valid_submission`. |
| `matched_arm_comparison.json` | `egab compare` | Paired deltas and matched-seed counts. |
| `process_metrics_by_arm.json` | `egab process-metrics` | Mechanism/process claims. |
| `experiment_report.json` | `egab report` | Integrated paper-facing evidence package. |

## Dry-Run Success Criteria

A no-GPU analysis dry run passes if:

- endpoint metrics can read `main_valid_runs.csv`;
- target metrics can read `main_valid_runs.csv` and the frozen threshold;
- each run has a readable `results.tsv`;
- `endpoint_metrics_by_arm.json` has contract version `egab.endpoint_metrics_by_arm.v1`;
- `target_metrics_by_arm.json` has contract version `egab.target_metrics_by_arm.v1`;
- `compare` produces matched pairs only for shared `seed_base` values;
- metric direction is explicitly set to `min` or `max`;
- excluded rows remain documented instead of being deleted;
- proxy rows retain `asset_label` or equivalent metadata in the paper table.

## 2026-06-07 Smoke Result

The repository minimal example was used to verify the no-GPU analysis interface without committing generated outputs.

Commands run:

```bash
python egab.py validate \
  --policy-ir examples/minimal/task/policy_ir.json \
  --route-summary examples/minimal/expected/route_trajectory_summary.json \
  --valid-run-summary examples/minimal/expected/valid_run_summary.json \
  --valid-run-csv examples/minimal/expected/main_valid_runs.csv \
  --failure-diagnosis examples/minimal/expected/failure_diagnosis.json

python egab.py endpoint-metrics \
  --valid-run-csv examples/minimal/expected/main_valid_runs.csv \
  --output-dir tmp/no_gpu_analysis_dry_run/endpoint_metrics \
  --horizons 1,2 \
  --score-direction min

python egab.py target-metrics \
  --valid-run-csv examples/minimal/expected/main_valid_runs.csv \
  --output-dir tmp/no_gpu_analysis_dry_run/target_metrics \
  --target-threshold 0.60 \
  --score-direction min \
  --target-rule baseline@2-smoke

python egab.py compare \
  tmp/no_gpu_analysis_dry_run/endpoint_metrics/endpoint_metrics_by_arm.json \
  --control-arm NO_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics best_at_1,auc_at_1,best_at_2,auc_at_2 \
  --output-dir tmp/no_gpu_analysis_dry_run/endpoint_comparison

python egab.py validate \
  --matched-arm-comparison tmp/no_gpu_analysis_dry_run/endpoint_comparison/matched_arm_comparison.json \
  --endpoint-metrics-by-arm tmp/no_gpu_analysis_dry_run/endpoint_metrics/endpoint_metrics_by_arm.json
```

Observed status:

| Check | Result |
|---|---|
| Existing minimal artifact validation | passed; validated policy IR, route trajectory, valid-run curation, valid-run CSV, and failure diagnosis contracts |
| Endpoint metrics regeneration | passed; wrote endpoint metrics JSON/CSV/Markdown to ignored `tmp/` |
| Target metrics regeneration | passed; wrote `egab.target_metrics_by_arm.v1` JSON/CSV/Markdown to ignored `tmp/`; smoke threshold only, not paper evidence |
| Matched comparison generation | passed; wrote matched comparison JSON/CSV/Markdown to ignored `tmp/` |
| Generated analysis validation | passed; validated `egab.endpoint_metrics_by_arm.v1` and `egab.matched_arm_comparison.v1` |

This smoke result is an interface check only. It is not paper evidence.

## Paper Boundary

No-GPU dry-run outputs are interface tests only. They should not be reported as experimental results, endpoint evidence, or DeepScientist task-family validation.
