#!/usr/bin/env python3
"""Freeze a warm-start target from control-arm calibration runs."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median
from typing import Any

try:
    from scripts.aggregate_target_metrics import display_path, fmt, read_csv, resolve_run_dir, results_curve
except ModuleNotFoundError:
    from aggregate_target_metrics import display_path, fmt, read_csv, resolve_run_dir, results_curve


CONTRACT_VERSION = "egab.target_lock.v1"


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be positive")
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--valid-run-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--control-arm", default="NO_BRIEF")
    parser.add_argument("--score-direction", choices=["min", "max"], required=True)
    parser.add_argument("--k-rounds", type=positive_int, required=True)
    parser.add_argument("--summary-stat", choices=["median", "mean", "best", "worst"], default="median")
    parser.add_argument("--min-control-runs", type=positive_int, default=2)
    parser.add_argument("--metric-name", default="score")
    parser.add_argument("--task-id", default="")
    parser.add_argument("--target-rule", default="")
    return parser.parse_args()


def best_value(values: list[float], score_direction: str) -> float:
    return max(values) if score_direction == "max" else min(values)


def threshold_from_values(values: list[float], score_direction: str, summary_stat: str) -> float:
    if summary_stat == "median":
        return float(median(values))
    if summary_stat == "mean":
        return float(mean(values))
    if summary_stat == "best":
        return max(values) if score_direction == "max" else min(values)
    if summary_stat == "worst":
        return min(values) if score_direction == "max" else max(values)
    raise ValueError(f"unknown summary stat: {summary_stat}")


def calibration_row(row: dict[str, str], valid_run_csv: Path, score_direction: str, k_rounds: int) -> dict[str, Any]:
    run_dir = resolve_run_dir(row, valid_run_csv)
    curve = results_curve(run_dir, score_direction)
    values = [float(point["best_so_far"]) for point in curve if int(point["round"]) <= k_rounds]
    if not values:
        return {
            "included": False,
            "exclude_reason": f"no parseable score at or before round {k_rounds}",
            "arm": row.get("arm", ""),
            "seed_base": str(row.get("seed_base", "")),
            "run_id": str(row.get("run_id") or ""),
            "run_dir": display_path(run_dir),
            "rounds_observed": len(curve),
            "best_at_k": "",
        }
    return {
        "included": True,
        "exclude_reason": "",
        "arm": row.get("arm", ""),
        "seed_base": str(row.get("seed_base", "")),
        "run_id": str(row.get("run_id") or ""),
        "run_dir": display_path(run_dir),
        "rounds_observed": len(curve),
        "best_at_k": round(best_value(values, score_direction), 6),
    }


def build_payload(
    rows: list[dict[str, str]],
    *,
    valid_run_csv: Path,
    output_dir: Path,
    control_arm: str,
    score_direction: str,
    k_rounds: int,
    summary_stat: str,
    min_control_runs: int,
    metric_name: str,
    task_id: str,
    target_rule: str,
) -> dict[str, Any]:
    control_rows = [row for row in rows if str(row.get("arm", "")) == control_arm]
    calibration_rows = [calibration_row(row, valid_run_csv, score_direction, k_rounds) for row in control_rows]
    included = [row for row in calibration_rows if row["included"] is True]
    values = [float(row["best_at_k"]) for row in included]
    status = "ok" if len(values) >= min_control_runs else "failed"
    threshold = round(threshold_from_values(values, score_direction, summary_stat), 6) if status == "ok" else ""
    resolved_rule = target_rule or f"{control_arm} {summary_stat} best@{k_rounds}"
    return {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "task_id": task_id,
        "metric_name": metric_name,
        "score_direction": score_direction,
        "control_arm": control_arm,
        "k_rounds": k_rounds,
        "summary_stat": summary_stat,
        "target_rule": resolved_rule,
        "target_threshold": threshold,
        "source_valid_run_csv": display_path(valid_run_csv),
        "output_dir": display_path(output_dir),
        "min_control_runs": min_control_runs,
        "included_control_run_count": len(included),
        "excluded_control_run_count": len(calibration_rows) - len(included),
        "ignored_non_control_run_count": len(rows) - len(control_rows),
        "treatment_blind": True,
        "calibration_values": values,
        "calibration_runs": calibration_rows,
        "failure_reasons": [] if status == "ok" else [f"only {len(values)} included control runs; require at least {min_control_runs}"],
        "target_metrics_args": {
            "target_threshold": threshold,
            "score_direction": score_direction,
            "target_rule": resolved_rule,
        },
        "invariants": [
            "Target threshold is computed only from the declared control arm.",
            "Treatment arms are ignored even if present in the valid-run CSV.",
            "Do not recompute or replace this target after treatment aggregation.",
        ],
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = ["included", "exclude_reason", "arm", "seed_base", "run_id", "run_dir", "rounds_observed", "best_at_k"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Target Lock",
        "",
        f"- Status: `{payload['status']}`",
        f"- Control arm: `{payload['control_arm']}`",
        f"- K rounds: `{payload['k_rounds']}`",
        f"- Summary stat: `{payload['summary_stat']}`",
        f"- Score direction: `{payload['score_direction']}`",
        f"- Target threshold: `{fmt(payload['target_threshold'])}`",
        f"- Target rule: `{payload['target_rule']}`",
        "",
        "| included | seed | run id | best@K | reason |",
        "|---|---|---|---:|---|",
    ]
    for row in payload["calibration_runs"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    "yes" if row["included"] else "no",
                    str(row.get("seed_base", "")),
                    str(row.get("run_id", "")),
                    fmt(row.get("best_at_k", "")),
                    str(row.get("exclude_reason", "")),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Invariants",
            "",
            *[f"- {item}" for item in payload["invariants"]],
        ]
    )
    if payload["failure_reasons"]:
        lines.extend(["", "## Failure Reasons", "", *[f"- {item}" for item in payload["failure_reasons"]]])
    return "\n".join(lines) + "\n"


def write_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "target_lock.json",
        "csv": output_dir / "target_lock_calibration_runs.csv",
        "md": output_dir / "target_lock.md",
    }
    paths["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(paths["csv"], payload["calibration_runs"])
    paths["md"].write_text(markdown(payload), encoding="utf-8")
    return paths


def main() -> int:
    args = parse_args()
    valid_run_csv = args.valid_run_csv.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    rows = read_csv(valid_run_csv)
    payload = build_payload(
        rows,
        valid_run_csv=valid_run_csv,
        output_dir=output_dir,
        control_arm=args.control_arm,
        score_direction=args.score_direction,
        k_rounds=args.k_rounds,
        summary_stat=args.summary_stat,
        min_control_runs=args.min_control_runs,
        metric_name=args.metric_name,
        task_id=args.task_id,
        target_rule=args.target_rule,
    )
    paths = write_outputs(payload, output_dir)
    print(json.dumps({"status": payload["status"], **{key: str(path) for key, path in paths.items()}}, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
