#!/usr/bin/env python3
"""Run one frozen fresh-GNW DeepScientist replicate through local Codex."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_gnw_fresh_deepscientist_experiment import (
    ARM_ORDERS,
    PROTOCOL_ID,
    REPLICATE_IDS,
)
from scripts.build_gnw_fresh_prior import TASK_ID
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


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
        metric_key="auprc",
        baseline_metric=float(execution["baseline_metric"][TASK_ID]),
        evaluator_sha256=str(execution["evaluator_sha256"][TASK_ID]),
        counted=True,
        model=str(execution["execution_model"]),
        reasoning_effort=str(execution["execution_reasoning_effort"]),
    )


def run_replicate(*, experiment_root: Path, replicate_id: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    protocol = _load(root / "FORMAL_PROTOCOL.json")
    execution = _load(root / "execution_manifest.json")
    audit = _load(root / "BUILD_AUDIT.json")
    if (
        protocol.get("status") != "frozen_before_deepscientist_outcomes"
        or audit.get("status") != "frozen_before_deepscientist_outcomes"
    ):
        raise ValueError("fresh GNW experiment is not frozen")
    if replicate_id not in REPLICATE_IDS:
        raise ValueError(f"replicate_id must be one of {REPLICATE_IDS}")
    for name in ("DS_JUMP_PASSWORD", "DS_TARGET_PASSWORD"):
        if not os.environ.get(name):
            raise RuntimeError(f"required remote credential is absent: {name}")
    rows = [
        row
        for row in protocol["rows"]
        if int(row["replicate_id"]) == replicate_id
    ]
    rows.sort(key=lambda row: int(row["latin_position"]))
    if tuple(str(row["arm"]) for row in rows) != ARM_ORDERS[replicate_id]:
        raise ValueError("frozen GNW arm order mismatch")
    base = {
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
            **base,
        )
        status = run_fixed_cell(cell, resources)
        ledger_rows.append({"arm": cell.arm, "status": status})
        atomic_write_json(
            ledger_path,
            {
                "contract_version": "egab.gnw_fresh_replicate_ledger.v1",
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
    complete = len(ledger_rows) == 4 and all(
        row["status"].get("status") == "complete" for row in ledger_rows
    )
    report = {
        "contract_version": "egab.gnw_fresh_replicate_ledger.v1",
        "status": "complete" if complete else "failed",
        "replicate_id": replicate_id,
        "cells": ledger_rows,
    }
    atomic_write_json(ledger_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--replicate-id", type=int, required=True)
    args = parser.parse_args(argv)
    report = run_replicate(
        experiment_root=args.experiment_root, replicate_id=args.replicate_id
    )
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
