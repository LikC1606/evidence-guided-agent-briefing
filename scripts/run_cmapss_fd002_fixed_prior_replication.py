#!/usr/bin/env python3
"""Run one frozen FD002 four-arm replication through local Codex serially."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.build_cmapss_fd002_fixed_prior_replication import ARMS, PROTOCOL_ID
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _cell(row: dict[str, Any], execution: dict[str, Any]) -> FixedPriorCell:
    replicate_id = int(row["replicate_id"])
    arm = str(row["arm"])
    rounds = int(row["rounds"])
    cell_id = (
        f"{PROTOCOL_ID}|development|counted=true|{TASK_ID}|deepscientist|"
        f"{arm}|replicate_id={replicate_id}|rounds={rounds}|attempt=1"
    )
    return FixedPriorCell(
        cell_id=cell_id,
        task_id=TASK_ID,
        framework="deepscientist",
        arm=arm,
        seed=replicate_id,
        rounds=rounds,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="rmse",
        baseline_metric=float(execution["baseline_metric"][TASK_ID]),
        evaluator_sha256=str(execution["evaluator_sha256"][TASK_ID]),
        counted=True,
        model=str(execution["execution_model"]),
        reasoning_effort=str(execution["execution_reasoning_effort"]),
    )


def run_replicate(*, experiment_root: Path, replicate_id: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    protocol = _load(root / "REPLICATION_PROTOCOL.json")
    execution = _load(root / "execution_manifest.json")
    audit = _load(root / "BUILD_AUDIT.json")
    if protocol.get("protocol_id") != PROTOCOL_ID or audit.get("status") != "frozen_before_replicate_2":
        raise ValueError("replication package is not frozen")
    if replicate_id not in (2, 3):
        raise ValueError("replicate_id must be 2 or 3")
    if replicate_id == 3:
        gate = _load(root / "REPLICATE_2_GATE.json")
        if gate.get("decision") != "continue_to_replicate_3":
            raise RuntimeError("replicate 2 continuation gate did not pass")

    rows = [
        row
        for row in protocol["rows"]
        if isinstance(row, dict) and int(row["replicate_id"]) == replicate_id
    ]
    if len(rows) != len(ARMS) or {str(row["arm"]) for row in rows} != set(ARMS):
        raise ValueError("frozen replicate does not contain four matched arms")
    rows.sort(key=lambda row: int(row["order"]))

    resources_base = {
        "campaign_root": root / "campaigns" / "development",
        "workspace_seed": root / "tasks" / TASK_ID / "workspace_seed",
        "codex_binary": Path(execution["codex_binary"]),
        "execution_codex_home": Path(execution["execution_codex_home"]),
        "python": Path(execution["python"]),
        "deepscientist_src": Path(execution["deepscientist_src"]),
        "deepscientist_home_root": Path(execution["deepscientist_home_root"]),
        "deepscientist_home_template": Path(execution["deepscientist_home_template"]),
        "autoresearch_root": Path(execution["autoresearch_root"]),
        "remote_experiment_root": str(execution["remote_experiment_root"]),
        "remote_job_namespace": root.name,
        "agent_timeout_seconds": 900,
        "remote_timeout_seconds": 300,
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
    }
    ledger_rows: list[dict[str, Any]] = []
    ledger_path = root / f"REPLICATE_{replicate_id}_RUN_LEDGER.json"
    for row in rows:
        cell = _cell(row, execution)
        resources = FixedPriorCampaignResources(
            arm_bundle=root / "arms" / TASK_ID / cell.arm,
            **resources_base,
        )
        status = run_fixed_cell(cell, resources)
        ledger_rows.append(
            {
                "order": row["order"],
                "arm": cell.arm,
                "replicate_id": replicate_id,
                "status": status,
            }
        )
        atomic_write_json(
            ledger_path,
            {
                "contract_version": "egab.cmapss_fd002_replication_ledger.v1",
                "status": "running",
                "replicate_id": replicate_id,
                "cells": ledger_rows,
            },
        )
        print(
            json.dumps(
                {
                    "replicate_id": replicate_id,
                    "arm": cell.arm,
                    "status": status.get("status"),
                    "last_metric": status.get("last_metric"),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        if status.get("status") != "complete":
            break
    complete = len(ledger_rows) == len(rows) and all(
        row["status"].get("status") == "complete" for row in ledger_rows
    )
    report = {
        "contract_version": "egab.cmapss_fd002_replication_ledger.v1",
        "status": "complete" if complete else "failed",
        "replicate_id": replicate_id,
        "cells": ledger_rows,
    }
    atomic_write_json(ledger_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--replicate-id", required=True, type=int)
    args = parser.parse_args(argv)
    report = run_replicate(
        experiment_root=args.experiment_root, replicate_id=args.replicate_id
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
