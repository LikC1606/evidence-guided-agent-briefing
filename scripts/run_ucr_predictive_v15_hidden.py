#!/usr/bin/env python3
"""Run owner-only hidden evaluation for a frozen V15 UCR plan without agents."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_ucr_predictive_v15_main import HIDDEN_PLAN_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_CONTRACT = "egab.ucr_predictive_v15_hidden_execution.v1"
ANALYSIS_CONTRACT = "egab.ucr_predictive_v15_hidden_analysis.v1"
COMPARISONS = (
    ("primary", "LITERATURE_PRIOR", "NATIVE"),
    ("mechanism", "LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    ("mechanism", "LITERATURE_PRIOR", "EVIDENCE_ONLY"),
    ("mechanism", "LITERATURE_PRIOR", "PERMUTED_PRIOR"),
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    for key in (
        "DS_JUMP_PASSWORD",
        "DS_TARGET_PASSWORD",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        environment.pop(key, None)
    environment.update(
        {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return environment


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _comparison(
    rows: list[dict[str, Any]],
    *,
    role: str,
    treatment: str,
    control: str,
    seed: int,
    samples: int,
) -> dict[str, Any]:
    indexed = {
        (row["task_id"], row["framework"], row["replicate_id"], row["arm"]): row
        for row in rows
    }
    units = sorted({key[:3] for key in indexed if key[3] == treatment})
    tasks = sorted({unit[0] for unit in units})
    metrics: dict[str, Any] = {}
    for metric in ("roc_auc", "normalized_utility"):
        task_deltas = {
            task: statistics.fmean(
                float(indexed[(*unit, treatment)][metric])
                - float(indexed[(*unit, control)][metric])
                for unit in units
                if unit[0] == task
            )
            for task in tasks
        }
        estimate = statistics.fmean(task_deltas.values())
        rng = random.Random(f"{seed}|{treatment}|{control}|{metric}")
        draws = [
            statistics.fmean(task_deltas[rng.choice(tasks)] for _ in tasks)
            for _ in range(samples)
        ]
        metrics[metric] = {
            "paired_unit_count": len(units),
            "task_count": len(tasks),
            "mean_delta_treatment_minus_control": estimate,
            "bootstrap_95_ci_delta": [
                _percentile(draws, 0.025),
                _percentile(draws, 0.975),
            ],
            "task_mean_deltas": task_deltas,
        }
    return {
        "role": role,
        "treatment": treatment,
        "control": control,
        "estimator": "equal_weight_task_mean_of_paired_framework_differences",
        "metrics": metrics,
    }


def run(*, plan_path: Path, output_root: Path) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    plan = _load(plan_file)
    rows = plan.get("rows")
    if (
        plan.get("contract_version") != HIDDEN_PLAN_CONTRACT
        or plan.get("status") != "frozen_after_all_public_trajectories"
        or plan.get("model_calls_allowed") is not False
        or plan.get("automatic_retry") is not False
        or plan.get("hidden_evaluation_authorized") is not True
        or plan.get("hidden_metrics_computed") is not False
        or not isinstance(rows, list)
        or len(rows) != int(plan.get("trajectory_count", 0))
    ):
        raise ValueError("V15 hidden plan is not executable")
    if len({str(row.get("cell_id")) for row in rows}) != len(rows):
        raise ValueError("V15 hidden plan contains duplicate cells")
    campaign = Path(str(plan["source_campaign_root"]))
    contract_path = campaign / "CAMPAIGN_CONTRACT.json"
    if _sha256(contract_path) != plan["source_campaign_contract_sha256"]:
        raise ValueError("V15 source campaign contract changed after freeze")
    contract = _load(contract_path)
    cells = {str(row["cell_id"]): row for row in contract["cells"]}
    for row in rows:
        workspace = Path(str(row["local_workspace"]))
        if (
            _sha256(workspace / "method.py") != row["method_sha256"]
            or _sha256(workspace / "public" / "train.csv") != row["train_sha256"]
            or row["cell_id"] not in cells
        ):
            raise ValueError(f"V15 frozen workspace changed: {row['cell_id']}")

    output.mkdir(parents=True)
    completed: list[dict[str, Any]] = []
    for row in sorted(rows, key=lambda value: int(value["execution_order"])):
        result_root = output / "results" / f"order-{int(row['execution_order']):02d}"
        command = [
            sys.executable,
            str(Path(str(row["owner_eval_path"])) / "launcher.py"),
            "--task-id",
            str(row["task_id"]),
            "--phase",
            "confirmatory",
            "--experiment-root",
            "ucr-predictive-v15-main-v5-hidden-20260727",
            "--owner-evaluator-root",
            str(row["owner_eval_path"]),
            "--workspace",
            str(row["local_workspace"]),
            "--output-dir",
            str(result_root),
        ]
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            env=_environment(),
        )
        if process.returncode != 0:
            raise RuntimeError(
                f"V15 hidden evaluator failed without retry: {row['cell_id']}: "
                f"{process.stderr[-1000:]}"
            )
        metrics_path = result_root / "metrics.json"
        metrics = _load(metrics_path)
        if (
            metrics.get("status") != "ok"
            or metrics.get("split") != "hidden"
            or metrics.get("task_id") != row["task_id"]
            or metrics.get("evaluator_sha256") != row["evaluator_sha256"]
            or metrics.get("submission_valid") is not True
        ):
            raise ValueError(f"invalid V15 hidden metrics: {row['cell_id']}")
        if _sha256(Path(str(row["local_workspace"])) / "method.py") != row[
            "method_sha256"
        ]:
            raise ValueError(f"V15 hidden evaluator mutated method: {row['cell_id']}")
        cell = cells[str(row["cell_id"])]
        baseline = float(cell["baseline_metric"])
        auc = float(metrics["roc_auc"])
        completed.append(
            {
                "execution_order": int(row["execution_order"]),
                "cell_id": str(row["cell_id"]),
                "task_id": str(row["task_id"]),
                "framework": str(row["framework"]),
                "arm": str(row["arm"]),
                "replicate_id": int(row["replicate_id"]),
                "method_sha256": str(row["method_sha256"]),
                "metrics_path": str(metrics_path),
                "metrics_sha256": _sha256(metrics_path),
                "roc_auc": auc,
                "average_precision": float(metrics["average_precision"]),
                "normalized_utility": (auc - baseline) / (1.0 - baseline),
            }
        )
        atomic_write_json(
            output / "HIDDEN_PROGRESS.json",
            {
                "status": "running_no_automatic_retry",
                "plan_sha256": _sha256(plan_file),
                "completed_count": len(completed),
                "rows": completed,
            },
        )
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in completed:
        grouped[str(row["arm"])].append(row)
    analysis = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "primary_endpoint": "owner_held_hidden_roc_auc",
        "bootstrap_seed": 150027,
        "bootstrap_samples": 10000,
        "arms": {
            arm: {
                "trajectory_count": len(selected),
                "mean_roc_auc": statistics.fmean(
                    float(row["roc_auc"]) for row in selected
                ),
                "mean_normalized_utility": statistics.fmean(
                    float(row["normalized_utility"]) for row in selected
                ),
            }
            for arm, selected in sorted(grouped.items())
        },
        "comparisons": [
            _comparison(
                completed,
                role=role,
                treatment=treatment,
                control=control,
                seed=150027,
                samples=10000,
            )
            for role, treatment, control in COMPARISONS
        ],
        "rows": completed,
    }
    atomic_write_json(output / "HIDDEN_ANALYSIS.json", analysis)
    audit = {
        "contract_version": EXECUTION_CONTRACT,
        "status": "complete",
        "plan_path": str(plan_file),
        "plan_sha256": _sha256(plan_file),
        "row_count": len(completed),
        "model_calls": 0,
        "automatic_retry": False,
        "hidden_analysis_sha256": _sha256(output / "HIDDEN_ANALYSIS.json"),
        "rows": completed,
    }
    atomic_write_json(output / "HIDDEN_EXECUTION_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run(plan_path=args.plan, output_root=args.output_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
