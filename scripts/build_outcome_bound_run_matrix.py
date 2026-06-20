#!/usr/bin/env python3
"""Build benchmark run workspaces from a validated outcome task-binding table."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path
from typing import Any

try:
    from scripts.generate_benchmark_run_matrix import ARM_CONTRACTS, slugify
    from scripts.validate_outcome_task_bindings import read_bindings, validate_bindings
except ModuleNotFoundError:
    from generate_benchmark_run_matrix import ARM_CONTRACTS, slugify
    from validate_outcome_task_bindings import read_bindings, validate_bindings


CONTRACT_VERSION = "egab.outcome_bound_benchmark_run_matrix.v1"
ROOT = Path(__file__).resolve().parents[1]
CSV_FIELDS = [
    "run_id",
    "profile_bucket",
    "outcome_slot",
    "benchmark",
    "task",
    "seed",
    "arm",
    "budget",
    "model_backend",
    "workspace",
    "task_root",
    "must_mount",
    "must_not_mount",
    "status",
]


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def parse_int(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def parse_arms(value: str) -> list[str]:
    arms = [arm.strip().upper() for arm in value.split(",") if arm.strip()]
    unknown = sorted(set(arms) - set(ARM_CONTRACTS))
    if unknown:
        raise ValueError(f"unknown arms in binding: {', '.join(unknown)}")
    return arms


def workspace_path(output_dir: Path, row: dict[str, str], arm: str, seed: int) -> Path:
    return (
        output_dir
        / "runs"
        / slugify(row["profile_slug"])
        / slugify(row["outcome_slot"])
        / slugify(row["benchmark"])
        / slugify(row["task"])
        / f"{arm.lower()}_seed{seed}"
    )


def build_runs(
    rows: list[dict[str, str]],
    *,
    output_dir: Path,
    budget: str,
    model_backend: str,
    agent: str,
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for row in rows:
        arms = parse_arms(row["required_arms"])
        seed_count = parse_int(row["required_matched_seeds"])
        for seed in range(1, seed_count + 1):
            for arm in arms:
                contract = ARM_CONTRACTS[arm]
                workspace = workspace_path(output_dir, row, arm, seed)
                run_id = "__".join(
                    [
                        slugify(row["profile_slug"]),
                        slugify(row["outcome_slot"]),
                        slugify(row["benchmark"]),
                        slugify(row["task"]),
                        arm.lower(),
                        f"seed{seed}",
                    ]
                )
                runs.append(
                    {
                        "run_id": run_id,
                        "profile_bucket": row["profile_bucket"],
                        "profile_slug": row["profile_slug"],
                        "outcome_slot": row["outcome_slot"],
                        "benchmark": row["benchmark"],
                        "task": row["task"],
                        "task_root": row["task_root"],
                        "seed": seed,
                        "arm": arm,
                        "budget": budget,
                        "model_backend": model_backend,
                        "agent": agent,
                        "workspace": str(workspace),
                        "must_mount": contract["must_mount"],
                        "must_not_mount": contract["must_not_mount"],
                        "purpose": contract["purpose"],
                        "status": "planned",
                    }
                )
    return runs


def write_workspaces(runs: list[dict[str, Any]], overwrite: bool) -> None:
    for run in runs:
        workspace = Path(run["workspace"])
        if workspace.exists() and overwrite:
            shutil.rmtree(workspace)
        workspace.mkdir(parents=True, exist_ok=not overwrite)
        write_json(workspace / "run_manifest.json", run)


def write_csv(path: Path, runs: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for run in runs:
            writer.writerow(
                {
                    field: json.dumps(run[field], ensure_ascii=False) if isinstance(run.get(field), list) else run.get(field, "")
                    for field in CSV_FIELDS
                }
            )


def write_markdown(path: Path, matrix: dict[str, Any]) -> None:
    lines = [
        "# Outcome-Bound Benchmark Run Matrix",
        "",
        f"- Run count: `{matrix['run_count']}`",
        f"- Binding slot count: `{matrix['binding_slot_count']}`",
        f"- Arms: `{', '.join(matrix['arms'])}`",
        "",
        "| run_id | profile | outcome | benchmark | task | arm | seed | workspace |",
        "| --- | --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for run in matrix["runs"][:200]:
        lines.append(
            "| {run_id} | {profile_bucket} | {outcome_slot} | {benchmark} | {task} | {arm} | {seed} | {workspace} |".format(
                **run
            )
        )
    if len(matrix["runs"]) > 200:
        lines.append(f"| ... | ... | ... | ... | ... | ... | ... | {len(matrix['runs']) - 200} more rows omitted |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_matrix(
    *,
    plan_json: Path,
    bindings_csv: Path,
    output_dir: Path,
    budget: str,
    model_backend: str,
    agent: str,
    overwrite: bool,
) -> dict[str, Any]:
    validation = validate_bindings(plan_json, bindings_csv)
    if validation["status"] != "ok":
        return {
            "status": "failed",
            "reason": "task bindings validation failed",
            "validation": validation,
        }
    rows = read_bindings(bindings_csv)
    runs = build_runs(rows, output_dir=output_dir, budget=budget, model_backend=model_backend, agent=agent)
    write_workspaces(runs, overwrite=overwrite)
    arms = sorted({run["arm"] for run in runs})
    matrix = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "source_plan_json": display_path(plan_json),
        "source_bindings_csv": display_path(bindings_csv),
        "binding_slot_count": len(rows),
        "run_count": len(runs),
        "arms": arms,
        "matched_factors": {
            "budget": budget,
            "model_backend": model_backend,
            "agent": agent,
            "matched_seed_slots_per_outcome": sorted({run["seed"] for run in runs}),
        },
        "validity_controls": [
            "task bindings validation must pass before matrix generation",
            "each outcome slot expands to the same bound benchmark task across all arms and matched seed slots",
            "NO_BRIEF workspaces must not mount EGAB artifacts",
        ],
        "runs": runs,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    matrix_json = output_dir / "outcome_bound_benchmark_run_matrix.json"
    matrix_csv = output_dir / "outcome_bound_benchmark_run_matrix.csv"
    matrix_md = output_dir / "outcome_bound_benchmark_run_matrix.md"
    write_json(matrix_json, matrix)
    write_csv(matrix_csv, runs)
    write_markdown(matrix_md, matrix)
    return {
        "status": "ok",
        "run_matrix_json": str(matrix_json.resolve()),
        "run_matrix_csv": str(matrix_csv.resolve()),
        "run_matrix_md": str(matrix_md.resolve()),
        "run_count": len(runs),
        "binding_slot_count": len(rows),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--bindings-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--budget", required=True)
    parser.add_argument("--model-backend", default="same model/backend")
    parser.add_argument("--agent", default="same downstream agent")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = build_matrix(
        plan_json=args.plan_json.expanduser().resolve(),
        bindings_csv=args.bindings_csv.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        budget=args.budget,
        model_backend=args.model_backend,
        agent=args.agent,
        overwrite=args.overwrite,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
