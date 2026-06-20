#!/usr/bin/env python3
"""Aggregate warm-start target metrics by arm from curated valid runs."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median
from typing import Any


CONTRACT_VERSION = "egab.target_metrics_by_arm.v1"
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


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "valid", "passed", "pass"}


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


def target_reached(value: float, threshold: float, score_direction: str) -> bool:
    return value >= threshold if score_direction == "max" else value <= threshold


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


def results_curve(run_dir: Path, score_direction: str) -> list[dict[str, Any]]:
    results_path = run_dir / "results.tsv"
    if not results_path.is_file():
        return []
    rows = read_csv(results_path, delimiter="\t")
    curve: list[dict[str, Any]] = []
    best_so_far: float | None = None
    for row in rows:
        round_index = parse_int(row.get("round"))
        score = score_from_result(row)
        if round_index is None or round_index <= 0 or score is None:
            continue
        best_so_far = score if best_so_far is None else best_value([best_so_far, score], score_direction)
        curve.append(
            {
                "round": round_index,
                "best_so_far": best_so_far,
                "cumulative_cost": parse_float(row.get("cumulative_cost") or row.get("cost") or row.get("token_cost")),
                "elapsed_seconds": parse_float(row.get("elapsed_seconds") or row.get("wall_clock_seconds") or row.get("time_seconds")),
                "valid_submission": truthy(row.get("valid_submission") or row.get("evaluator_pass") or row.get("valid")),
            }
        )
    return sorted(curve, key=lambda item: item["round"])


def first_valid_submission_time(curve: list[dict[str, Any]]) -> float | str:
    for point in curve:
        if point["valid_submission"]:
            return point["elapsed_seconds"] if point["elapsed_seconds"] is not None else point["round"]
    return ""


def run_metrics(
    row: dict[str, str],
    threshold: float,
    score_direction: str,
    valid_run_csv: Path,
) -> dict[str, Any]:
    run_dir = resolve_run_dir(row, valid_run_csv)
    curve = results_curve(run_dir, score_direction)
    reached_point = next(
        (point for point in curve if target_reached(float(point["best_so_far"]), threshold, score_direction)),
        None,
    )
    final_best = curve[-1]["best_so_far"] if curve else ""
    return {
        "arm": row.get("arm", ""),
        "seed_base": str(row.get("seed_base", "")),
        "run_dir": display_path(run_dir),
        "rounds_observed": len(curve),
        "target_threshold": threshold,
        "reached_target": reached_point is not None,
        "censored": reached_point is None,
        "rounds_to_target": reached_point["round"] if reached_point else "",
        "cost_to_target": reached_point["cumulative_cost"] if reached_point and reached_point["cumulative_cost"] is not None else "",
        "time_to_valid_submission": first_valid_submission_time(curve),
        "final_best": round(float(final_best), 6) if final_best != "" else "",
    }


def summarize_values(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": "", "median": "", "min": "", "max": ""}
    return {
        "n": len(values),
        "mean": round(mean(values), 6),
        "median": round(median(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
    }


def summarize_arm(rows: list[dict[str, Any]]) -> dict[str, Any]:
    reached = [row for row in rows if row["reached_target"]]
    target_count = len(reached)
    total = len(rows)
    return {
        "target_reached": {
            "count": target_count,
            "total": total,
            "rate": round(target_count / total, 6) if total else "",
        },
        "rounds_to_target": summarize_values(
            [float(value) for row in reached if (value := parse_float(row.get("rounds_to_target"))) is not None]
        ),
        "cost_to_target": summarize_values(
            [float(value) for row in reached if (value := parse_float(row.get("cost_to_target"))) is not None]
        ),
        "time_to_valid_submission": summarize_values(
            [float(value) for row in rows if (value := parse_float(row.get("time_to_valid_submission"))) is not None]
        ),
    }


def aggregate(
    rows: list[dict[str, str]],
    threshold: float,
    score_direction: str,
    target_rule: str,
    source_path: Path,
) -> dict[str, Any]:
    per_run = [run_metrics(row, threshold, score_direction, source_path) for row in rows]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in per_run:
        grouped.setdefault(str(row.get("arm") or "UNKNOWN"), []).append(row)
    arms = []
    for arm in sorted(grouped):
        arm_rows = grouped[arm]
        summary = summarize_arm(arm_rows)
        arms.append(
            {
                "arm": arm,
                "n_runs": len(arm_rows),
                "seed_bases": sorted(row["seed_base"] for row in arm_rows if row["seed_base"]),
                **summary,
            }
        )
    return {
        "contract_version": CONTRACT_VERSION,
        "source_valid_run_csv": display_path(source_path),
        "score_direction": score_direction,
        "target_threshold": threshold,
        "target_rule": target_rule,
        "metric_notes": {
            "rounds_to_target": "First round where best-so-far reaches the frozen target; blank means censored.",
            "cost_to_target": "Cumulative cost recorded at the first target-reaching round, when available.",
            "time_to_valid_submission": "First valid-submission time or round, when available.",
            "valid_runs_only": "Rows are read from a curated valid-run CSV, not from raw experiment directories.",
        },
        "arms": arms,
        "runs": per_run,
    }


def flatten_arm(row: dict[str, Any]) -> dict[str, Any]:
    output: dict[str, Any] = {
        "arm": row["arm"],
        "n_runs": row["n_runs"],
        "seed_bases": ",".join(row["seed_bases"]),
        "target_reached_count": row["target_reached"]["count"],
        "target_reached_total": row["target_reached"]["total"],
        "target_reached_rate": fmt(row["target_reached"]["rate"]),
    }
    for metric in ("rounds_to_target", "cost_to_target", "time_to_valid_submission"):
        summary = row[metric]
        for field in ("n", "mean", "median", "min", "max"):
            output[f"{metric}_{field}"] = fmt(summary[field])
    return output


def markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Target Metrics by Arm",
        "",
        "| arm | n | reached | reached rate | mean rounds_to_target | mean cost_to_target | mean time_to_valid_submission |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in payload["arms"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    arm["arm"],
                    str(arm["n_runs"]),
                    str(arm["target_reached"]["count"]),
                    fmt(arm["target_reached"]["rate"]),
                    fmt(arm["rounds_to_target"]["mean"]),
                    fmt(arm["cost_to_target"]["mean"]),
                    fmt(arm["time_to_valid_submission"]["mean"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            f"- Target rule: `{payload['target_rule']}`.",
            f"- Target threshold: `{fmt(payload['target_threshold'])}`.",
            f"- Score direction: `{payload['score_direction']}`.",
            "- Censored runs did not reach the target within the observed budget and are excluded from rounds/cost-to-target means.",
            "- Inputs are curated valid runs only; exclusions belong in valid-run curation artifacts.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(
    valid_run_csv: Path,
    output_dir: Path,
    threshold: float,
    score_direction: str,
    target_rule: str,
    target_lock: dict[str, Any] | None = None,
) -> dict[str, Path]:
    rows = read_csv(valid_run_csv)
    payload = aggregate(rows, threshold, score_direction, target_rule, valid_run_csv)
    if target_lock:
        payload["target_lock"] = target_lock
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "target_metrics_by_arm.json",
        "csv": output_dir / "target_metrics_by_arm.csv",
        "md": output_dir / "target_metrics_by_arm.md",
    }
    paths["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fields = [
        "arm",
        "n_runs",
        "seed_bases",
        "target_reached_count",
        "target_reached_total",
        "target_reached_rate",
        *[
            f"{metric}_{field}"
            for metric in ("rounds_to_target", "cost_to_target", "time_to_valid_submission")
            for field in ("n", "mean", "median", "min", "max")
        ],
    ]
    write_csv(paths["csv"], [flatten_arm(row) for row in payload["arms"]], fields)
    paths["md"].write_text(markdown(payload), encoding="utf-8")
    return paths


def load_target_lock(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("target_lock must be a JSON object")
    if payload.get("contract_version") != "egab.target_lock.v1":
        raise ValueError("target_lock contract_version must be egab.target_lock.v1")
    if payload.get("status") != "ok":
        raise ValueError("target_lock status must be ok")
    threshold = parse_float(payload.get("target_threshold"))
    if threshold is None:
        raise ValueError("target_lock target_threshold must be numeric")
    direction = str(payload.get("score_direction") or "")
    if direction not in {"min", "max"}:
        raise ValueError("target_lock score_direction must be min or max")
    return payload


def resolve_target_inputs(args: argparse.Namespace) -> tuple[float, str, str, dict[str, Any] | None]:
    target_lock = None
    threshold = args.target_threshold
    score_direction = args.score_direction or "min"
    target_rule = args.target_rule
    if args.target_lock:
        target_lock_path = args.target_lock.expanduser().resolve()
        target_lock_payload = load_target_lock(target_lock_path)
        lock_threshold = float(target_lock_payload["target_threshold"])
        lock_direction = str(target_lock_payload["score_direction"])
        lock_rule = str(target_lock_payload.get("target_rule") or "frozen_target")
        if threshold is not None and abs(float(threshold) - lock_threshold) > 1e-12:
            raise ValueError("explicit --target-threshold conflicts with target_lock")
        if args.score_direction is not None and args.score_direction != lock_direction:
            raise ValueError("explicit --score-direction conflicts with target_lock")
        if target_rule and target_rule != lock_rule:
            raise ValueError("explicit --target-rule conflicts with target_lock")
        threshold = lock_threshold
        score_direction = lock_direction
        target_rule = lock_rule
        target_lock = {
            "path": display_path(target_lock_path),
            "target_threshold": lock_threshold,
            "score_direction": lock_direction,
            "target_rule": lock_rule,
            "k_rounds": target_lock_payload.get("k_rounds"),
            "control_arm": target_lock_payload.get("control_arm"),
            "included_control_run_count": target_lock_payload.get("included_control_run_count"),
        }
    if threshold is None:
        raise ValueError("provide --target-threshold or --target-lock")
    return float(threshold), score_direction, target_rule or "frozen_target", target_lock


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--valid-run-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target-threshold", type=float)
    parser.add_argument("--target-lock", type=Path)
    parser.add_argument("--score-direction", choices=["min", "max"])
    parser.add_argument("--target-rule", default="")
    args = parser.parse_args()
    try:
        threshold, score_direction, target_rule, target_lock = resolve_target_inputs(args)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    paths = write_outputs(
        args.valid_run_csv.expanduser().resolve(),
        args.output_dir.expanduser().resolve(),
        threshold,
        score_direction,
        target_rule,
        target_lock,
    )
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
