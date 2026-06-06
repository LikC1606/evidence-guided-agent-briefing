# Target-Lock Pre-Registration

This document fixes the target-lock checklist for no-GPU preparation. It does not report results. It records what must be frozen before treatment aggregation so warm-start claims cannot be selected after inspecting EGAB arms.

## Rule

For each task family or proxy, the target must be defined from `NO_BRIEF` calibration or a benchmark-defined threshold before aggregating `FREE_TEXT_BRIEF` or `VERIFIED_POLICY_BRIEF`.

Do not choose `K`, target threshold, metric direction, or target rule after reading treatment endpoint results.

## Pre-Registration Table

| Task family | Asset label | Proxy track | Metric | Direction | Calibration source | K | Target threshold | Target rule | Freeze status | Claim scope |
|---|---|---|---|---|---|---:|---:|---|---|---|
| Agent Failure Attribution | direct or public-main proxy | `T1` if proxy | attribution quality or proxy score | fill before execution | `NO_BRIEF` calibration | | | `baseline@K` | pending | direct only if direct package is installed; otherwise partial public-main proxy |
| LLM Inference Acceleration | direct or unavailable | | throughput, latency-performance, or acceleration score | fill before execution | `NO_BRIEF` calibration | | | `baseline@K` | pending | direct/proxy only after asset exists |
| AI Text Detection | direct or unavailable | | AUROC/AUC or detector score | max unless task states otherwise | `NO_BRIEF` calibration | | | `baseline@K` | pending | direct/proxy only after asset exists |
| AISB/NLPCC Scientific Discovery proxy | process proxy only | `T3` | public-main proxy or process metric | fill before execution | diagnostic control | | | diagnostic or `baseline@K` | pending | process and artifact-isolation support only |

## Freeze Checklist

Before treatment aggregation, record:

- task package identity and direct/proxy status;
- metric name and direction;
- control calibration run IDs;
- value of `K`;
- target threshold;
- budget rounds, wall-clock, and cost cap;
- model/backend/evaluator identity;
- repeat/seed mapping;
- artifact bundle hash for each arm;
- statement that treatment artifacts did not use same-comparison baseline trajectories.

## Target Metrics Command

After valid-run curation, compute warm-start target metrics with:

```bash
python egab.py target-metrics \
  --valid-run-csv <analysis_dir>/main_valid_runs.csv \
  --output-dir <analysis_dir>/target_metrics \
  --target-threshold <frozen_threshold> \
  --score-direction <min|max> \
  --target-rule <baseline@K-or-benchmark-threshold>
```

Expected outputs:

| Output | Purpose |
|---|---|
| `target_metrics_by_arm.json` | Contracted machine-readable target-reach summary. |
| `target_metrics_by_arm.csv` | Table input for warm-start summary. |
| `target_metrics_by_arm.md` | Human-readable audit table. |

## Censoring Rule

If a run does not reach the target within the observed budget:

- set `reached_target = false`;
- set `censored = true`;
- leave `rounds_to_target` and `cost_to_target` blank for mean target-reach aggregation;
- keep the run in the per-repeat table and valid-run curation table.

Do not delete censored runs.

## Paper Wording

Safe wording:

> The target threshold was frozen from the no-brief calibration or benchmark rule before treatment aggregation. We report whether each arm reaches the same target, the rounds and cost required to do so, and censored runs that did not reach the target under the fixed budget.

Unsafe wording:

> EGAB was tuned to the best target threshold after seeing treatment results.

