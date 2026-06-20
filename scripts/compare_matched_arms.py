#!/usr/bin/env python3
"""Compare two experiment arms using matched seeds."""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from statistics import mean
from typing import Any


CONTRACT_VERSION = "egab.matched_arm_comparison.v1"
ROOT = Path(__file__).resolve().parents[1]
LOWER_IS_BETTER_HINTS = [
    "loss",
    "bpb",
    "error",
    "invalid",
    "crash",
    "repeat",
    "latency",
    "rounds_to",
    "round_to",
    "cost_to",
    "time_to",
    "auc_at_",
    "best_at_",
]
HIGHER_IS_BETTER_HINTS = [
    "accuracy",
    "auc_roc",
    "roc_auc",
    "f1",
    "frontier_adoption",
    "keep_rate",
]


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def fmt(value: object) -> str:
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.6f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(value)


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("input must be a JSON object")
    return payload


def metric_direction(metric: str, score_direction: str | None) -> str:
    lowered = metric.lower()
    if score_direction in {"min", "max"} and (lowered.startswith("best_at_") or lowered.startswith("auc_at_")):
        return "lower_is_better" if score_direction == "min" else "higher_is_better"
    if any(hint in lowered for hint in HIGHER_IS_BETTER_HINTS):
        return "higher_is_better"
    if any(hint in lowered for hint in LOWER_IS_BETTER_HINTS):
        return "lower_is_better"
    return "higher_is_better"


def raw_metric_value(row: dict[str, Any], metric: str) -> float | None:
    metrics = row.get("metrics")
    if isinstance(metrics, dict):
        return parse_float(metrics.get(metric))
    return parse_float(row.get(metric))


def metric_value(row: dict[str, Any], metric: str) -> tuple[float | None, str]:
    value = raw_metric_value(row, metric)
    if value is not None:
        return value, "observed"
    if metric == "rounds_to_target" and truthy(row.get("censored")):
        rounds_observed = parse_float(row.get("rounds_observed"))
        if rounds_observed is not None and rounds_observed > 0:
            return rounds_observed + 1, "censored_imputed_rounds_observed_plus_one"
    return None, "missing"


def run_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(payload.get("runs"), list):
        return [row for row in payload["runs"] if isinstance(row, dict)]
    if isinstance(payload.get("runs"), dict):
        rows: list[dict[str, Any]] = []
        for arm, arm_rows in payload["runs"].items():
            if isinstance(arm_rows, list):
                for row in arm_rows:
                    if isinstance(row, dict):
                        rows.append({"arm": arm, **row})
        return rows
    return []


def route_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("runs")
    if isinstance(rows, list):
        return [row for row in rows if isinstance(row, dict)]
    return []


def rows_for_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("contract_version") == "egab.endpoint_metrics_by_arm.v1":
        return run_rows(payload)
    if payload.get("contract_version") == "egab.route_trajectory.v1":
        return route_rows(payload)
    if "runs" in payload:
        return route_rows(payload) or run_rows(payload)
    raise ValueError("unsupported input contract for matched arm comparison")


def paired_values(
    rows: list[dict[str, Any]],
    *,
    control_arm: str,
    treatment_arm: str,
    metric: str,
) -> list[dict[str, Any]]:
    by_seed: dict[str, dict[str, dict[str, Any]]] = {}
    for row in rows:
        seed = str(row.get("seed_base", ""))
        arm = str(row.get("arm", ""))
        value, value_status = metric_value(row, metric)
        if not seed or arm not in {control_arm, treatment_arm} or value is None:
            continue
        by_seed.setdefault(seed, {})[arm] = {"value": value, "value_status": value_status}
    pairs: list[dict[str, Any]] = []
    for seed in sorted(by_seed):
        values = by_seed[seed]
        if control_arm in values and treatment_arm in values:
            control = values[control_arm]
            treatment = values[treatment_arm]
            delta = float(treatment["value"]) - float(control["value"])
            pairs.append(
                {
                    "seed_base": seed,
                    "control": control["value"],
                    "treatment": treatment["value"],
                    "control_value_status": control["value_status"],
                    "treatment_value_status": treatment["value_status"],
                    "delta_treatment_minus_control": round(delta, 6),
                }
            )
    return pairs


def bootstrap_ci(values: list[float], samples: int, seed: int) -> tuple[float | str, float | str]:
    if not values:
        return "", ""
    if samples <= 0:
        return "", ""
    rng = random.Random(seed)
    estimates = []
    for _ in range(samples):
        sample = [values[rng.randrange(len(values))] for _ in values]
        estimates.append(mean(sample))
    estimates.sort()
    low_index = int(0.025 * (samples - 1))
    high_index = int(0.975 * (samples - 1))
    return round(estimates[low_index], 6), round(estimates[high_index], 6)


def compare_metric(
    rows: list[dict[str, Any]],
    *,
    metric: str,
    control_arm: str,
    treatment_arm: str,
    score_direction: str | None,
    bootstrap_samples: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    pairs = paired_values(rows, control_arm=control_arm, treatment_arm=treatment_arm, metric=metric)
    deltas = [pair["delta_treatment_minus_control"] for pair in pairs]
    direction = metric_direction(metric, score_direction)
    mean_delta = round(mean(deltas), 6) if deltas else ""
    improvement_values = [-delta for delta in deltas] if direction == "lower_is_better" else deltas
    mean_improvement = round(mean(improvement_values), 6) if improvement_values else ""
    ci_low, ci_high = bootstrap_ci(improvement_values, bootstrap_samples, bootstrap_seed)
    return {
        "metric": metric,
        "control_arm": control_arm,
        "treatment_arm": treatment_arm,
        "improvement_direction": direction,
        "matched_seed_count": len(pairs),
        "mean_delta_treatment_minus_control": mean_delta,
        "mean_improvement": mean_improvement,
        "bootstrap_ci95_improvement": [ci_low, ci_high],
        "imputed_pair_count": sum(
            1
            for pair in pairs
            if pair.get("control_value_status") != "observed" or pair.get("treatment_value_status") != "observed"
        ),
        "pairs": pairs,
    }


def compare(
    payload: dict[str, Any],
    *,
    input_path: Path,
    control_arm: str,
    treatment_arm: str,
    metrics: list[str],
    bootstrap_samples: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    rows = rows_for_payload(payload)
    score_direction = payload.get("score_direction") if isinstance(payload.get("score_direction"), str) else None
    result = {
        "contract_version": CONTRACT_VERSION,
        "source": display_path(input_path),
        "source_contract_version": payload.get("contract_version", ""),
        "control_arm": control_arm,
        "treatment_arm": treatment_arm,
        "bootstrap_samples": bootstrap_samples,
        "bootstrap_seed": bootstrap_seed,
        "comparison_notes": {
            "paired_design": "Only seeds present in both control and treatment arms contribute to each metric.",
            "delta": "delta = treatment - control.",
            "improvement": "Improvement is sign-normalized so positive values favor treatment.",
            "censoring": "`rounds_to_target` censored rows are conservatively imputed as rounds_observed + 1 when rounds_observed is available.",
        },
        "comparisons": [
            compare_metric(
                rows,
                metric=metric,
                control_arm=control_arm,
                treatment_arm=treatment_arm,
                score_direction=score_direction,
                bootstrap_samples=bootstrap_samples,
                bootstrap_seed=bootstrap_seed,
            )
            for metric in metrics
        ],
    }
    source_valid_run_csv = payload.get("source_valid_run_csv")
    if isinstance(source_valid_run_csv, str) and source_valid_run_csv.strip():
        result["source_valid_run_csv"] = source_valid_run_csv.strip()
    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "metric",
        "control_arm",
        "treatment_arm",
        "improvement_direction",
        "matched_seed_count",
        "mean_delta_treatment_minus_control",
        "mean_improvement",
        "ci95_low",
        "ci95_high",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            ci = row.get("bootstrap_ci95_improvement", ["", ""])
            writer.writerow(
                {
                    "metric": row.get("metric", ""),
                    "control_arm": row.get("control_arm", ""),
                    "treatment_arm": row.get("treatment_arm", ""),
                    "improvement_direction": row.get("improvement_direction", ""),
                    "matched_seed_count": row.get("matched_seed_count", ""),
                    "mean_delta_treatment_minus_control": fmt(row.get("mean_delta_treatment_minus_control")),
                    "mean_improvement": fmt(row.get("mean_improvement")),
                    "ci95_low": fmt(ci[0] if len(ci) > 0 else ""),
                    "ci95_high": fmt(ci[1] if len(ci) > 1 else ""),
                }
            )


def markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Matched Arm Comparison",
        "",
        f"- Control arm: `{payload['control_arm']}`",
        f"- Treatment arm: `{payload['treatment_arm']}`",
        f"- Source contract: `{payload.get('source_contract_version', '')}`",
        "",
        "| metric | matched seeds | direction | delta treatment-control | mean improvement | 95% bootstrap CI |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for row in payload["comparisons"]:
        ci = row.get("bootstrap_ci95_improvement", ["", ""])
        lines.append(
            f"| {row['metric']} | {row['matched_seed_count']} | {row['improvement_direction']} | "
            f"{fmt(row['mean_delta_treatment_minus_control'])} | {fmt(row['mean_improvement'])} | "
            f"[{fmt(ci[0])}, {fmt(ci[1])}] |"
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Positive mean improvement favors the treatment arm after metric-direction normalization.",
            "- Rows with missing metric values in either arm are excluded metric-by-metric.",
            "- Bootstrap intervals are descriptive when the matched-seed count is small.",
        ]
    )
    return "\n".join(lines) + "\n"


def parse_metrics(value: str) -> list[str]:
    metrics = [item.strip() for item in value.split(",") if item.strip()]
    if not metrics:
        raise argparse.ArgumentTypeError("at least one metric is required")
    return metrics


def write_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "matched_arm_comparison.json",
        "csv": output_dir / "matched_arm_comparison.csv",
        "md": output_dir / "matched_arm_comparison.md",
    }
    paths["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(paths["csv"], payload["comparisons"])
    paths["md"].write_text(markdown(payload), encoding="utf-8")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", type=Path)
    parser.add_argument("--control-arm", required=True)
    parser.add_argument("--treatment-arm", required=True)
    parser.add_argument("--metrics", type=parse_metrics, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--bootstrap-samples", type=int, default=1000)
    parser.add_argument("--bootstrap-seed", type=int, default=0)
    args = parser.parse_args()
    input_path = args.input_json.expanduser().resolve()
    payload = compare(
        read_json(input_path),
        input_path=input_path,
        control_arm=args.control_arm,
        treatment_arm=args.treatment_arm,
        metrics=args.metrics,
        bootstrap_samples=args.bootstrap_samples,
        bootstrap_seed=args.bootstrap_seed,
    )
    paths = write_outputs(payload, args.output_dir.expanduser().resolve())
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
