#!/usr/bin/env python3
"""Aggregate valid-run endpoint metrics by arm."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean
from typing import Any


CONTRACT_VERSION = "egab.endpoint_metrics_by_arm.v1"
ROOT = Path(__file__).resolve().parents[1]


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_int(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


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


def read_csv(path: Path, *, delimiter: str = ",") -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def score_from_result(row: dict[str, str]) -> float | None:
    for key in ("best_score_so_far", "best_val_bpb_so_far", "score", "val_bpb", "best_score"):
        value = parse_float(row.get(key))
        if value is not None:
            return value
    return None


def best_value(values: list[float], score_direction: str) -> float:
    return max(values) if score_direction == "max" else min(values)


def score_curve(run_dir: Path, score_direction: str) -> list[tuple[int, float]]:
    results_path = run_dir / "results.tsv"
    if not results_path.is_file():
        return []
    rows = read_csv(results_path, delimiter="\t")
    curve: list[tuple[int, float]] = []
    best_so_far: float | None = None
    for row in rows:
        round_index = parse_int(row.get("round"))
        score = score_from_result(row)
        if round_index is None or round_index <= 0 or score is None:
            continue
        best_so_far = score if best_so_far is None else best_value([best_so_far, score], score_direction)
        curve.append((round_index, best_so_far))
    return sorted(curve, key=lambda item: item[0])


def values_to_horizon(curve: list[tuple[int, float]], horizon: int) -> list[float]:
    return [value for round_index, value in curve if round_index <= horizon]


def resolve_run_dir(row: dict[str, str], valid_run_csv: Path) -> Path:
    raw = Path(str(row.get("run_dir", ""))).expanduser()
    if raw.is_absolute():
        return raw
    candidates = [valid_run_csv.parent / raw, valid_run_csv.parent.parent / raw]
    root_value = str(row.get("run_root", ""))
    if root_value:
        candidates.append(Path(root_value).expanduser() / raw)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def run_metrics(row: dict[str, str], horizons: list[int], score_direction: str, valid_run_csv: Path) -> dict[str, Any]:
    run_dir = resolve_run_dir(row, valid_run_csv)
    curve = score_curve(run_dir, score_direction)
    metrics: dict[str, Any] = {}
    for horizon in horizons:
        values = values_to_horizon(curve, horizon)
        if values:
            metrics[f"best_at_{horizon}"] = round(best_value(values, score_direction), 6)
            metrics[f"auc_at_{horizon}"] = round(mean(values), 6)
        else:
            metrics[f"best_at_{horizon}"] = ""
            metrics[f"auc_at_{horizon}"] = ""
    return {
        "arm": row.get("arm", ""),
        "seed_base": str(row.get("seed_base", "")),
        "run_dir": display_path(run_dir) if run_dir else "",
        "rounds_observed": len(curve),
        "metrics": metrics,
    }


def summarize_metric(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    values = [value for row in rows if (value := parse_float(row["metrics"].get(metric))) is not None]
    if not values:
        return {"n": 0, "mean": "", "min": "", "max": ""}
    return {
        "n": len(values),
        "mean": round(mean(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
    }


def aggregate(rows: list[dict[str, str]], horizons: list[int], score_direction: str, source_path: Path) -> dict[str, Any]:
    per_run = [run_metrics(row, horizons, score_direction, source_path) for row in rows]
    metric_names = [f"{kind}_at_{horizon}" for horizon in horizons for kind in ("best", "auc")]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in per_run:
        grouped.setdefault(str(row.get("arm") or "UNKNOWN"), []).append(row)
    arms: list[dict[str, Any]] = []
    for arm in sorted(grouped):
        arm_rows = grouped[arm]
        arms.append(
            {
                "arm": arm,
                "n_runs": len(arm_rows),
                "seed_bases": sorted(row["seed_base"] for row in arm_rows if row["seed_base"]),
                "metrics": {metric: summarize_metric(arm_rows, metric) for metric in metric_names},
            }
        )
    return {
        "contract_version": CONTRACT_VERSION,
        "source_valid_run_csv": display_path(source_path),
        "score_direction": score_direction,
        "horizons": horizons,
        "metric_notes": {
            "best_at_k": "Best observed endpoint value up to round k for each valid run.",
            "auc_at_k": "Mean best-so-far endpoint value across observed rounds up to k; lower is better when score_direction=min.",
            "valid_runs_only": "Rows are read from a curated valid-run CSV, not from raw experiment directories.",
        },
        "arms": arms,
        "runs": per_run,
    }


def flatten_arm(row: dict[str, Any], metric_names: list[str]) -> dict[str, Any]:
    output: dict[str, Any] = {
        "arm": row["arm"],
        "n_runs": row["n_runs"],
        "seed_bases": ",".join(row["seed_bases"]),
    }
    for metric in metric_names:
        summary = row["metrics"][metric]
        output[f"{metric}_n"] = summary["n"]
        output[f"{metric}_mean"] = fmt(summary["mean"])
        output[f"{metric}_min"] = fmt(summary["min"])
        output[f"{metric}_max"] = fmt(summary["max"])
    return output


def markdown(payload: dict[str, Any]) -> str:
    horizons = payload["horizons"]
    headers = " | ".join([item for horizon in horizons for item in (f"best@{horizon}", f"AUC@{horizon}")])
    align = " | ".join(["---:"] * (2 * len(horizons)))
    lines = [
        "# Endpoint Metrics by Arm",
        "",
        f"| arm | n | {headers} |",
        f"|---|---:|{align}|",
    ]
    for arm in payload["arms"]:
        values = []
        for horizon in horizons:
            values.extend(
                [
                    fmt(arm["metrics"][f"best_at_{horizon}"]["mean"]),
                    fmt(arm["metrics"][f"auc_at_{horizon}"]["mean"]),
                ]
            )
        lines.append(f"| {arm['arm']} | {arm['n_runs']} | {' | '.join(values)} |")
    lines.extend(
        [
            "",
            "## Notes",
            "",
            f"- Score direction: `{payload['score_direction']}`.",
            "- Inputs are curated valid runs only; exclusions belong in valid-run curation artifacts.",
            "- Endpoint tables support performance claims only when seeds, budget, evaluator, and edit surface are matched.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(valid_run_csv: Path, output_dir: Path, horizons: list[int], score_direction: str) -> dict[str, Path]:
    rows = read_csv(valid_run_csv)
    payload = aggregate(rows, horizons, score_direction, valid_run_csv)
    metric_names = [f"{kind}_at_{horizon}" for horizon in horizons for kind in ("best", "auc")]
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "endpoint_metrics_by_arm.json",
        "csv": output_dir / "endpoint_metrics_by_arm.csv",
        "md": output_dir / "endpoint_metrics_by_arm.md",
    }
    paths["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(paths["csv"], [flatten_arm(row, metric_names) for row in payload["arms"]], ["arm", "n_runs", "seed_bases", *[field for metric in metric_names for field in (f"{metric}_n", f"{metric}_mean", f"{metric}_min", f"{metric}_max")]])
    paths["md"].write_text(markdown(payload), encoding="utf-8")
    return paths


def parse_horizons(value: str) -> list[int]:
    horizons = sorted({int(item.strip()) for item in value.split(",") if item.strip()})
    if not horizons or any(horizon <= 0 for horizon in horizons):
        raise argparse.ArgumentTypeError("horizons must be a comma-separated list of positive integers")
    return horizons


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--valid-run-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--horizons", type=parse_horizons, default=parse_horizons("10,20,50,100"))
    parser.add_argument("--score-direction", choices=["min", "max"], default="min")
    args = parser.parse_args()
    paths = write_outputs(
        args.valid_run_csv.expanduser().resolve(),
        args.output_dir.expanduser().resolve(),
        args.horizons,
        args.score_direction,
    )
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
