#!/usr/bin/env python3
"""Evaluate the frozen PMLB GAMETES V13 hidden plan without model calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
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


def run(
    *, plan_path: Path, output_root: Path, timeout: int = 240, cooldown: float = 3.0
) -> dict[str, Any]:
    plan = _load(plan_path.expanduser().resolve())
    root = output_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if (
        plan.get("contract_version")
        != "egab.pmlb_gametes_v13_hidden_freeze.v1"
        or plan.get("status") != "frozen"
        or plan.get("model_calls_allowed") is not False
        or plan.get("treatment_outcomes_seen_before_freeze") is not False
    ):
        raise ValueError("hidden plan is not a clean frozen V13 plan")
    rows = plan.get("rows")
    if not isinstance(rows, list) or len(rows) != plan.get("row_count"):
        raise ValueError("hidden plan rows are incomplete")
    evaluator_map = plan.get("evaluator_sha256")
    if not isinstance(evaluator_map, dict):
        raise ValueError("hidden evaluator hashes are missing")
    remote_root = str(plan.get("remote_experiment_root") or "")
    completed: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("hidden plan row must be an object")
        workspace = Path(str(row["local_workspace"])).expanduser().resolve()
        method = workspace / "method.py"
        train = workspace / "public" / "train.csv"
        if _sha256(method) != row.get("method_sha256"):
            raise ValueError(f"frozen method hash mismatch: {row.get('hidden_job_id')}")
        if _sha256(train) != row.get("train_sha256"):
            raise ValueError(f"frozen train hash mismatch: {row.get('hidden_job_id')}")
        task_id = str(row["task_id"])
        results = root / task_id / str(row["hidden_job_id"])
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
            timeout=timeout,
            reuse_workspace=False,
        )
        if report.get("status") != "ok":
            raise RuntimeError(
                f"hidden evaluation failed: {row.get('hidden_job_id')}: {report.get('status')}"
            )
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("hidden metrics are missing")
        if metrics.get("evaluator_sha256") != evaluator_map.get(task_id):
            raise ValueError("hidden evaluator hash mismatch")
        completed.append(
            {
                "order": row["order"],
                "hidden_job_id": row["hidden_job_id"],
                "task_id": task_id,
                "kind": row["kind"],
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "method_role": row["method_role"],
                "method_sha256": row["method_sha256"],
                "metrics_path": str(results / "metrics.json"),
                "status": metrics.get("status"),
            }
        )
        if cooldown > 0 and index + 1 < len(rows):
            time.sleep(cooldown)
    audit = {
        "contract_version": "egab.pmlb_gametes_v13_hidden_execution.v1",
        "status": "complete",
        "source_plan_sha256": _sha256(plan_path.expanduser().resolve()),
        "task_ids": plan["task_ids"],
        "metric_key": "roc_auc",
        "evaluator_sha256": evaluator_map,
        "row_count": len(completed),
        "model_calls": 0,
        "automatic_retry": False,
        "cooldown_seconds": cooldown,
        "rows": completed,
    }
    atomic_write_json(root.parent / "HIDDEN_EXECUTION_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=int, default=240)
    parser.add_argument("--cooldown-seconds", type=float, default=3.0)
    args = parser.parse_args(argv)
    report = run(
        plan_path=args.plan,
        output_root=args.output_root,
        timeout=args.timeout_seconds,
        cooldown=args.cooldown_seconds,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
