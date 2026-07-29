#!/usr/bin/env python3
"""Run frozen mixed-PMLB structural diagnostics without agent calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_mixed_replication_selection import (
    CONTRACT_VERSION as SELECTION_CONTRACT,
)
from scripts.pmlb_mixed_structural import diagnose_mixed_structure
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_mixed_structural_diagnostics.v1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _source_commit(source: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def validate_frozen_selection(selection: dict[str, Any]) -> None:
    if selection.get("contract_version") != SELECTION_CONTRACT:
        raise ValueError("invalid mixed PMLB selection contract")
    if selection.get("status") != (
        "metadata_only_selection_frozen_before_structural_diagnostics"
    ):
        raise ValueError("mixed PMLB selection is not prospectively frozen")
    required_false = (
        "dataset_tables_opened_for_selection",
        "structural_diagnostics_computed",
        "target_states_seen",
        "agent_calls_seen",
        "treatment_outcomes_seen",
    )
    if any(selection.get(field) is not False for field in required_false):
        raise ValueError("mixed PMLB selection contains post-freeze information")
    tasks = selection.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("mixed PMLB selection has no tasks")
    if len({str(row.get("task_id")) for row in tasks}) != len(tasks):
        raise ValueError("mixed PMLB selection task IDs are not unique")
    if len({str(row.get("dataset")) for row in tasks}) != len(tasks):
        raise ValueError("mixed PMLB selection datasets are not unique")
    families = {str(row.get("source_family")) for row in tasks}
    if selection.get("source_family_count") != len(families):
        raise ValueError("mixed PMLB selection source-family count changed")


def run_diagnostics(
    *,
    source_root: Path,
    selection_path: Path,
    output: Path,
    maximum_tasks: int | None = None,
    resume: bool = False,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    selection_file = selection_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists() and not resume:
        raise FileExistsError(destination)
    selection = _load(selection_file)
    validate_frozen_selection(selection)
    if _source_commit(source) != selection["source_commit"]:
        raise ValueError("PMLB source commit differs from frozen selection")
    selected_tasks = list(selection["tasks"])
    if maximum_tasks is not None:
        if maximum_tasks < 1:
            raise ValueError("maximum tasks must be positive")
        selected_tasks = selected_tasks[:maximum_tasks]

    selection_sha256 = _sha256(selection_file)
    diagnostics: list[dict[str, Any]] = []
    if destination.exists():
        partial_path = destination / "PMLB_MIXED_DIAGNOSTICS.json"
        if not partial_path.is_file():
            raise ValueError("resume directory lacks a diagnostics checkpoint")
        partial = _load(partial_path)
        if partial.get("contract_version") != CONTRACT_VERSION or partial.get(
            "status"
        ) != "running_structural_diagnostics_without_agent_calls":
            raise ValueError("resume checkpoint is not an unfinished diagnostics run")
        if partial.get("selection_sha256") != selection_sha256:
            raise ValueError("resume checkpoint uses a different frozen selection")
        if partial.get("maximum_tasks") != maximum_tasks:
            raise ValueError("resume checkpoint uses a different task bound")
        checkpoint_rows = partial.get("diagnostics")
        if not isinstance(checkpoint_rows, list):
            raise ValueError("resume checkpoint diagnostics must be a list")
        expected_prefix = [str(row["task_id"]) for row in selected_tasks][
            : len(checkpoint_rows)
        ]
        observed_prefix = [str(row.get("task_id")) for row in checkpoint_rows]
        if observed_prefix != expected_prefix:
            raise ValueError("resume checkpoint task prefix differs from selection")
        diagnostics = checkpoint_rows
    else:
        destination.mkdir(parents=True)
    remaining = selected_tasks[len(diagnostics) :]
    for index, row in enumerate(remaining, start=len(diagnostics) + 1):
        dataset = str(row["dataset"])
        data_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        if _sha256(data_path) != row["dataset_file_sha256"]:
            raise ValueError(f"PMLB data hash differs from selection: {dataset}")
        frame = pd.read_csv(data_path, sep="\t")
        feature_types = {
            str(name): str(value) for name, value in row["feature_types"].items()
        }
        task_started = time.monotonic()
        diagnostic = diagnose_mixed_structure(frame, feature_types)
        result = {
            "task_id": str(row["task_id"]),
            "dataset_owner_only": dataset,
            "source_family": str(row["source_family"]),
            "dataset_file_sha256": str(row["dataset_file_sha256"]),
            "feature_type_counts": row["feature_type_counts"],
            "elapsed_seconds": round(time.monotonic() - task_started, 3),
            **diagnostic,
        }
        diagnostics.append(result)
        partial = {
            "contract_version": CONTRACT_VERSION,
            "status": "running_structural_diagnostics_without_agent_calls",
            "selection_sha256": selection_sha256,
            "selection_task_count": int(selection["task_count"]),
            "diagnosed_task_count": len(diagnostics),
            "maximum_tasks": maximum_tasks,
            "diagnostics": diagnostics,
            "agent_calls_seen": False,
            "treatment_outcomes_seen": False,
        }
        atomic_write_json(destination / "PMLB_MIXED_DIAGNOSTICS.json", partial)
        print(
            f"[{index}/{len(selected_tasks)}] {dataset}: "
            f"P001={diagnostic['P001']['state']} "
            f"P002={diagnostic['P002']['state']}",
            flush=True,
        )

    state_counts = {
        factor: {
            state: sum(row[factor]["state"] == state for row in diagnostics)
            for state in ("true", "false")
        }
        for factor in ("P001", "P002")
    }
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": (
            "complete_frozen_selection_structural_diagnostics"
            if maximum_tasks is None or len(selected_tasks) == selection["task_count"]
            else "complete_bounded_structural_canary"
        ),
        "selection_sha256": selection_sha256,
        "selection_task_count": int(selection["task_count"]),
        "diagnosed_task_count": len(diagnostics),
        "source_family_count": len(
            {str(row["source_family"]) for row in diagnostics}
        ),
        "maximum_tasks": maximum_tasks,
        "elapsed_seconds": round(
            sum(float(row["elapsed_seconds"]) for row in diagnostics), 3
        ),
        "factor_state_counts": state_counts,
        "diagnostics": diagnostics,
        "selection_frozen_before_target_states": True,
        "structural_states_are_reference_properties_not_agent_endpoints": True,
        "agent_calls_seen": False,
        "target_agent_metrics_computed": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(destination / "PMLB_MIXED_DIAGNOSTICS.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--maximum-tasks", type=int)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    report = run_diagnostics(
        source_root=args.source_root,
        selection_path=args.selection,
        output=args.output,
        maximum_tasks=args.maximum_tasks,
        resume=args.resume,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
