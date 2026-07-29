#!/usr/bin/env python3
"""Finalize an ordered V15 queue screening before any treatment run."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_ucr_predictive_v15_target import (
    BUILD_CONTRACT,
    QUEUE_SELECTION_CONTRACT,
)
from scripts.egab_v15 import validate_benchmark_admission
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_queue_screening.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finalize_queue(
    *, queue_path: Path, tasks_root: Path, output: Path
) -> dict[str, Any]:
    queue_file = queue_path.expanduser().resolve()
    queue = _load(queue_file)
    if (
        queue.get("contract_version") != QUEUE_SELECTION_CONTRACT
        or queue.get("status")
        != "frozen_before_any_queue_target_profile_or_agent_call"
        or queue.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("invalid frozen V15 target queue")
    root = tasks_root.expanduser().resolve()
    rows: list[dict[str, Any]] = []
    admitted: list[str] = []
    rejected: list[str] = []
    unprocessed: list[str] = []
    required = int(queue["required_admitted_targets"])
    selected_targets = queue["selected_targets"]
    for index, selected in enumerate(selected_targets):
        if len(admitted) >= required:
            unprocessed = [
                str(row["task_id"]) for row in selected_targets[index:]
            ]
            break
        task_id = str(selected["task_id"])
        task_root = root / task_id
        build_path = task_root / "BUILD_MANIFEST.json"
        admission_path = task_root / "benchmark_admission.json"
        admission_audit_path = task_root / "ADMISSION_AUDIT.json"
        build = _load(build_path)
        admission = _load(admission_path)
        admission_audit = _load(admission_audit_path)
        if (
            build.get("contract_version") != BUILD_CONTRACT
            or build.get("task_id") != task_id
            or build.get("selection_key") != selected.get("selection_key")
            or build.get("target_agent_calls_seen") is not False
            or build.get("hidden_metrics_computed") is not False
        ):
            raise ValueError(f"V15 queue target build mismatch: {task_id}")
        errors = validate_benchmark_admission(
            admission, task_root=task_root / "agent_seed"
        )
        if errors:
            raise ValueError("; ".join(errors))
        if (
            admission.get("task_id") != task_id
            or admission_audit.get("task_id") != task_id
            or admission_audit.get("target_agent_calls_seen") is not False
            or admission_audit.get("hidden_metrics_computed") is not False
        ):
            raise ValueError(f"V15 queue admission mismatch: {task_id}")
        status = str(admission["status"])
        (admitted if status == "admitted" else rejected).append(task_id)
        rows.append(
            {
                "task_id": task_id,
                "selection_key": selected["selection_key"],
                "status": status,
                "reason_codes": admission["reason_codes"],
                "native_headroom": admission["native_headroom"],
                "build_manifest_sha256": _sha256(build_path),
                "benchmark_admission_sha256": _sha256(admission_path),
                "admission_audit_sha256": _sha256(admission_audit_path),
                "posterior_sha256": build["prior_binding"]["posterior_sha256"],
            }
        )
    ready = len(admitted) >= required
    report = {
        "contract_version": CONTRACT,
        "status": (
            "ready_for_treatment"
            if ready
            else "queue_exhausted_before_treatment"
        ),
        "queue_path": str(queue_file),
        "queue_sha256": _sha256(queue_file),
        "screened_target_count": len(rows),
        "required_admitted_targets": required,
        "admitted_target_count": len(admitted),
        "admitted_task_ids": admitted,
        "rejected_task_ids": rejected,
        "unprocessed_task_ids": unprocessed,
        "targets": rows,
        "target_profiles_computed": True,
        "public_starter_outcomes_seen": True,
        "hidden_metrics_computed": False,
        "target_agent_calls_seen": False,
        "treatment_outcomes_seen": False,
        "next_gate": (
            "generate_all_frozen_arms"
            if ready
            else "prospective_metadata_only_extension_or_stop"
        ),
    }
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--tasks-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = finalize_queue(
        queue_path=args.queue, tasks_root=args.tasks_root, output=args.output
    )
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "ready_for_treatment" else 2


if __name__ == "__main__":
    raise SystemExit(main())
