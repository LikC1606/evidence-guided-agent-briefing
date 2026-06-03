#!/usr/bin/env python3
"""Aggregate EGAB route/process metrics by experiment arm."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean
from typing import Any


CONTRACT_VERSION = "egab.process_metrics_by_arm.v1"
PROCESS_METRICS = [
    "frontier_adoption_rate",
    "invalid_proposal_rate",
    "repeat_failure_rate",
    "pivot_latency_mean",
    "route_entropy",
    "route_family_count",
    "time_to_best_round",
    "keep_rate",
    "crash_rate",
    "rounds",
]
ROOT = Path(__file__).resolve().parents[1]


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fmt(value: object) -> str:
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.3f}"
    except (TypeError, ValueError):
        return str(value)


def read_route_summary(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    runs = payload.get("runs", [])
    if not isinstance(runs, list):
        raise ValueError("route trajectory summary must contain a list-valued `runs` field")
    return [run for run in runs if isinstance(run, dict)]


def metric_summary(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    values = [value for row in rows if (value := parse_float(row.get(metric))) is not None]
    if not values:
        return {"n": 0, "mean": "", "min": "", "max": ""}
    return {
        "n": len(values),
        "mean": round(mean(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
    }


def aggregate_by_arm(runs: list[dict[str, Any]], source_path: Path) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        arm = str(run.get("arm") or "UNKNOWN")
        grouped.setdefault(arm, []).append(run)
    arms = []
    for arm in sorted(grouped):
        rows = grouped[arm]
        arms.append(
            {
                "arm": arm,
                "n_runs": len(rows),
                "seed_bases": sorted(str(row.get("seed_base", "")) for row in rows if row.get("seed_base", "") != ""),
                "metrics": {metric: metric_summary(rows, metric) for metric in PROCESS_METRICS},
            }
        )
    return {
        "contract_version": CONTRACT_VERSION,
        "source_route_summary": display_path(source_path),
        "metric_notes": {
            "mean": "Arithmetic mean over runs with a numeric value for the metric.",
            "blank_values": "Missing or blank per-run metrics are excluded from each metric-specific denominator.",
            "frontier_adoption_rate": "Only defined when the analyzed run has a verified policy route frontier.",
        },
        "arms": arms,
    }


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def flatten_arm(row: dict[str, Any]) -> dict[str, Any]:
    flattened: dict[str, Any] = {
        "arm": row["arm"],
        "n_runs": row["n_runs"],
        "seed_bases": ",".join(row["seed_bases"]),
    }
    for metric in PROCESS_METRICS:
        summary = row["metrics"][metric]
        flattened[f"{metric}_n"] = summary["n"]
        flattened[f"{metric}_mean"] = fmt(summary["mean"])
        flattened[f"{metric}_min"] = fmt(summary["min"])
        flattened[f"{metric}_max"] = fmt(summary["max"])
    return flattened


def write_csv(path: Path, arms: list[dict[str, Any]]) -> None:
    fields = ["arm", "n_runs", "seed_bases"]
    for metric in PROCESS_METRICS:
        fields.extend([f"{metric}_n", f"{metric}_mean", f"{metric}_min", f"{metric}_max"])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for arm in arms:
            writer.writerow(flatten_arm(arm))


def markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Process Metrics by Arm",
        "",
        "| arm | n | frontier adoption | invalid proposal | repeat failed route | pivot latency | route entropy | time to best | keep rate | crash rate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in payload["arms"]:
        metrics = row["metrics"]
        lines.append(
            f"| {row['arm']} | {row['n_runs']} | "
            f"{fmt(metrics['frontier_adoption_rate']['mean'])} ({metrics['frontier_adoption_rate']['n']}) | "
            f"{fmt(metrics['invalid_proposal_rate']['mean'])} ({metrics['invalid_proposal_rate']['n']}) | "
            f"{fmt(metrics['repeat_failure_rate']['mean'])} ({metrics['repeat_failure_rate']['n']}) | "
            f"{fmt(metrics['pivot_latency_mean']['mean'])} ({metrics['pivot_latency_mean']['n']}) | "
            f"{fmt(metrics['route_entropy']['mean'])} ({metrics['route_entropy']['n']}) | "
            f"{fmt(metrics['time_to_best_round']['mean'])} ({metrics['time_to_best_round']['n']}) | "
            f"{fmt(metrics['keep_rate']['mean'])} ({metrics['keep_rate']['n']}) | "
            f"{fmt(metrics['crash_rate']['mean'])} ({metrics['crash_rate']['n']}) |"
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Parentheses show the per-metric denominator after excluding blank values.",
            "- Use this table for process-control claims; endpoint claims require matched endpoint summaries.",
            "- `frontier_adoption_rate` is expected to be blank for arms without a verified policy frontier.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(route_summary: Path, output_dir: Path) -> dict[str, Path]:
    runs = read_route_summary(route_summary)
    payload = aggregate_by_arm(runs, route_summary)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "process_metrics_by_arm.json",
        "csv": output_dir / "process_metrics_by_arm.csv",
        "md": output_dir / "process_metrics_by_arm.md",
    }
    paths["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(paths["csv"], payload["arms"])
    paths["md"].write_text(markdown(payload), encoding="utf-8")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route_summary", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    route_summary = args.route_summary.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else route_summary.parent / "process_metrics"
    paths = write_outputs(route_summary, output_dir)
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
