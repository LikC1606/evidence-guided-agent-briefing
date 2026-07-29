#!/usr/bin/env python3
"""Generate four outcome-blind predictive-state arms for PriorBench v1."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    generate_predictive_prior_v14_arms,
)
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
)
from scripts.task_prior_contracts import atomic_write_json


OWNER_SUITE_CONTRACT = "egab.priorbench_v1_owner_packages.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v1_arm_suite.v1"


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_priorbench_arms(*, package_root: Path) -> dict[str, Any]:
    root = package_root.expanduser().resolve()
    suite_path = root / "OWNER_PACKAGE_SUITE.json"
    output_path = root / "ARM_SUITE.json"
    if output_path.exists():
        raise FileExistsError(output_path)
    suite = _load_json(suite_path)
    if suite.get("contract_version") != OWNER_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench owner package suite")
    if suite.get("status") != "owner_packages_frozen_before_crn_manifest":
        raise ValueError("PriorBench owner packages are not frozen")
    if suite.get("target_agent_calls_seen") is not False:
        raise ValueError("PriorBench arm generation must precede agent calls")
    if suite.get("target_metrics_computed") is not False:
        raise ValueError("PriorBench arm generation cannot follow target metrics")
    rows: list[dict[str, Any]] = []
    for task_id in suite["task_ids"]:
        task = root / str(task_id)
        build = _load_json(task / "build_manifest.json")
        reference = _load_json(task / "reference_class_cases.json")
        prior = _load_json(task / "predictive_prior.json")
        audit = build_prospective_headroom_audit(
            task_id=str(task_id), evaluator_sha256=str(build["evaluator_sha256"])
        )
        audit_path = task / "prospective_headroom_audit.json"
        atomic_write_json(audit_path, audit)
        manifests = generate_predictive_prior_v14_arms(
            package_root=task / "prior_package",
            reference_cases=reference,
            compiled_prior=prior,
            headroom_audit=audit,
            output_root=task / "arms",
            include_permuted=False,
        )
        if set(manifests) != set(MAIN_ARMS):
            raise ValueError(f"PriorBench task does not have four main arms: {task_id}")
        rows.append(
            {
                "task_id": task_id,
                "family": build["family"],
                "evaluator_sha256": build["evaluator_sha256"],
                "prospective_headroom_audit_sha256": _sha256(audit_path),
                "target_outcomes_used_for_admission": False,
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task / "arms" / arm / "arm_manifest.json"
                        ),
                        "probability_mode": manifest["probability_mode"],
                        "evidence_enabled": manifest["evidence_enabled"],
                        "prior_enabled": manifest["prior_enabled"],
                    }
                    for arm, manifest in sorted(manifests.items())
                },
            }
        )
    report = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "four_arms_frozen_before_crn_manifest",
        "owner_package_suite_sha256": _sha256(suite_path),
        "task_count": len(rows),
        "arm_count_per_task": len(MAIN_ARMS),
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
        "tasks": rows,
        "next_gate": "freeze_192_cell_crn_manifest",
    }
    atomic_write_json(output_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = generate_priorbench_arms(package_root=args.package_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
