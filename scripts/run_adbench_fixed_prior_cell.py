#!/usr/bin/env python3
"""Run one strictly ordered cell from a frozen ADBench prior experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)


DS_ROOT = Path(r"D:\My work\DeepScientist-current")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _task_id(manifest: dict[str, Any]) -> str:
    values = manifest.get("task_ids")
    if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], str):
        raise ValueError("one frozen task ID is required")
    return values[0]


def _cell(
    row: dict[str, Any], manifest: dict[str, Any], *, task_id: str
) -> FixedPriorCell:
    framework = str(row["framework"])
    arm = str(row["arm"])
    replicate_id = int(str(row["replicate_id"]))
    cell_id = (
        f"{manifest['protocol_id']}|development|counted=true|{task_id}|"
        f"{framework}|{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
    )
    return FixedPriorCell(
        cell_id=cell_id,
        task_id=task_id,
        framework=framework,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="average_precision",
        baseline_metric=float(manifest["baseline_metric"][task_id]),
        evaluator_sha256=str(manifest["evaluator_sha256"][task_id]),
        counted=True,
    )


def _cell_root(experiment: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return experiment / "campaigns" / "development" / f"cell-{digest}"


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    experiment = experiment_root.expanduser().resolve()
    plan = _load(experiment / "PUBLIC_DEVELOPMENT_PLAN.json")
    manifest = _load(experiment / "execution_manifest.json")
    task_id = _task_id(manifest)
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("frozen ADBench plan has no rows")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown frozen order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        previous = _cell(row, manifest, task_id=task_id)
        status_path = _cell_root(experiment, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior frozen cell is incomplete: order {row['order']}")

    cell = _cell(selected, manifest, task_id=task_id)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    resources = FixedPriorCampaignResources(
        campaign_root=experiment / "campaigns" / "development",
        workspace_seed=experiment / "tasks" / task_id / "workspace_seed",
        arm_bundle=experiment / "arms" / task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=Path(r"D:\My work\ds_runtime_codex_home_v10"),
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_adbench_v11"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=str(manifest["remote_experiment_root"]),
        remote_job_namespace=experiment.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    return run_fixed_cell(cell, resources)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
