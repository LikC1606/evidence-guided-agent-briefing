#!/usr/bin/env python3
"""Evaluate a frozen fixed-prior hidden plan without model calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*, plan_path: Path, output_root: Path) -> dict[str, Any]:
    plan = _load(plan_path.expanduser().resolve())
    root = output_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if plan.get("status") != "frozen" or plan.get("model_calls_allowed") is not False:
        raise ValueError("hidden plan is not frozen with model calls disabled")
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("hidden plan rows are missing")
    task_id = str(plan.get("task_id") or "")
    remote_root = str(plan.get("remote_experiment_root") or "")
    evaluator_sha256 = str(plan.get("evaluator_sha256") or "")
    frameworks = plan.get("frameworks")
    multi_framework = isinstance(frameworks, list) and len(frameworks) > 1
    completed: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("hidden plan row must be an object")
        workspace = Path(str(row["local_workspace"])).expanduser().resolve()
        method = workspace / "method.py"
        observed_hash = _sha256(method)
        if observed_hash != row.get("method_sha256"):
            raise ValueError(f"frozen method hash mismatch: {row.get('hidden_job_id')}")
        results = root
        if multi_framework:
            results /= str(row.get("framework") or "")
        results = results / str(row["arm"]) / f"replicate-{row['replicate_id']}"
        report = run_remote_round(
            RemoteRoundPlan(
                experiment_root=remote_root,
                task_id=task_id,
                job_id=str(row["hidden_job_id"]),
                phase="confirmatory",
                round_index=1,
                local_workspace=workspace,
                local_results=results,
                allowed_edit_surface=("method.py",),
            ),
            timeout=240,
            reuse_workspace=False,
        )
        if report.get("status") != "ok":
            raise RuntimeError(
                f"hidden evaluation failed: {row.get('hidden_job_id')}: {report}"
            )
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("hidden metrics are missing")
        if metrics.get("evaluator_sha256") != evaluator_sha256:
            raise ValueError("hidden evaluator hash mismatch")
        completed.append(
            {
                "hidden_job_id": row["hidden_job_id"],
                "framework": row.get("framework"),
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "method_sha256": observed_hash,
                "metrics_path": str(results / "metrics.json"),
                "status": metrics.get("status"),
            }
        )
    audit = {
        "contract_version": "egab.frozen_fixed_prior_hidden_execution.v1",
        "status": "complete",
        "task_id": task_id,
        "metric_key": plan.get("metric_key"),
        "evaluator_sha256": evaluator_sha256,
        "row_count": len(completed),
        "model_calls": 0,
        "automatic_retry": False,
        "rows": completed,
    }
    atomic_write_json(root.parent / "HIDDEN_EXECUTION_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run(plan_path=args.plan, output_root=args.output_root)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
