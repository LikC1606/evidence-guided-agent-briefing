#!/usr/bin/env python3
"""Materialize all frozen EGAB V15 arms for one anonymous UCR target."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_v15_arms import (
    V15_ARMS,
    generate_predictive_prior_v15_arms,
    validate_predictive_prior_v15_arm_manifest,
)
from scripts.task_prior_contracts import atomic_write_json


SUITE_CONTRACT = "egab.ucr_predictive_v15_arm_suite.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_target_arm_suite(
    *, target_root: Path, output_root: Path
) -> dict[str, object]:
    target = target_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    seed = target / "agent_seed"
    if not target.is_dir() or not seed.is_dir():
        raise FileNotFoundError("V15 target root and agent_seed are required")
    manifests = generate_predictive_prior_v15_arms(
        package_root=seed,
        reference_cases=_load(target / "reference_class_cases.json"),
        posterior_prior=_load(target / "task_posterior.json"),
        scope_audit=_load(target / "scope_audit.json"),
        posterior_audit=_load(target / "posterior_audit.json"),
        visible_task_observations=_load(target / "visible_task_observations.json"),
        likelihood_calibration=_load(seed / "likelihood_calibration.json"),
        benchmark_admission=_load(target / "benchmark_admission.json"),
        decision_bridge=_load(target / "factor_decision_bridge.json"),
        output_root=output,
        include_permuted=True,
    )
    if tuple(manifests) != V15_ARMS:
        raise ValueError("V15 main suite requires exactly five arms")
    task_id = str(next(iter(manifests.values()))["task_id"])
    rows: list[dict[str, object]] = []
    for arm in V15_ARMS:
        path = output / arm / "arm_manifest.json"
        manifest = _load(path)
        errors = validate_predictive_prior_v15_arm_manifest(manifest)
        if errors:
            raise ValueError("; ".join(errors))
        if manifest.get("task_id") != task_id or manifest.get("arm") != arm:
            raise ValueError("generated V15 arm identity mismatch")
        rows.append(
            {
                "arm": arm,
                "bundle_path": str((output / arm).resolve()),
                "manifest_sha256": _sha256(path),
                "agent_startup_knowledge_bytes": manifest[
                    "agent_startup_knowledge_bytes"
                ],
            }
        )
    report: dict[str, object] = {
        "contract_version": SUITE_CONTRACT,
        "status": "generated_before_agent_calls",
        "task_id": task_id,
        "target_root": str(target),
        "target_build_manifest_sha256": _sha256(target / "BUILD_MANIFEST.json"),
        "agent_seed_path": str(seed),
        "arm_count": len(rows),
        "arms": rows,
        "target_agent_calls_seen": False,
        "hidden_metrics_computed": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(output / "ARM_SUITE.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = generate_target_arm_suite(
        target_root=args.target_root, output_root=args.output_root
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "task_id": report["task_id"],
                "arm_count": report["arm_count"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
