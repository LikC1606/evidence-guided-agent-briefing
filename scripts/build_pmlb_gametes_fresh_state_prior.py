#!/usr/bin/env python3
"""Convert the frozen PMLB GAMETES reference prior to sampled-state arms."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_gametes_fresh_state_benchmark import (
    CONTRACT_VERSION as BENCHMARK_CONTRACT,
    EXPECTED_LITERATURE_PROBABILITY,
    FACTOR_ID,
    TASK_ID,
)
from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_STATE_ARM_CONTRACT,
    generate_predictive_prior_v14_arms,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_gametes_fresh_state_prior.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def build(*, benchmark: Path, output: Path) -> dict[str, Any]:
    source = benchmark.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    manifest = _load(source / "build_manifest.json")
    reference = _load(source / "reference_class_cases.json")
    prior = _load(source / "predictive_prior_preview.json")
    headroom = _load(source / "predictive_headroom_audit.json")
    if (
        manifest.get("contract_version") != BENCHMARK_CONTRACT
        or manifest.get("status") != "ready_for_fresh_state_public_development"
        or manifest.get("task_id") != TASK_ID
        or manifest.get("factor_id") != FACTOR_ID
        or manifest.get("treatment_outcomes_seen") is not False
        or manifest.get("hidden_treatment_metrics_seen") is not False
    ):
        raise ValueError("fresh GAMETES benchmark is not treatment-blind and ready")
    probability = float(prior["factors"][0]["probability_true"])
    if not math.isclose(
        probability,
        EXPECTED_LITERATURE_PROBABILITY,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise ValueError("fresh GAMETES literature probability changed")
    manifests = generate_predictive_prior_v14_arms(
        package_root=source / "prior_package",
        reference_cases=reference,
        compiled_prior=prior,
        headroom_audit=headroom,
        output_root=destination / "arms",
        include_permuted=False,
    )
    if set(manifests) != {
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    } or any(
        row.get("contract_version") != PREDICTIVE_STATE_ARM_CONTRACT
        for row in manifests.values()
    ):
        raise ValueError("fresh GAMETES sampled-state arm conversion failed")
    report: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_frozen_public_development",
        "task_id": TASK_ID,
        "factor_id": FACTOR_ID,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "proposal_space": "open",
        "delivery_mode": "controller_private_prior_predictive_state_sample",
        "uniform_probability_true": 0.5,
        "literature_probability_true": probability,
        "probability_visible_to_agent": False,
        "source_target_outcomes_seen": False,
        "hidden_outcomes_seen": False,
        "source_benchmark_manifest_sha256": _sha256(source / "build_manifest.json"),
        "source_reference_sha256": _sha256(source / "reference_class_cases.json"),
        "source_predictive_prior_sha256": _sha256(
            source / "predictive_prior_preview.json"
        ),
        "arm_tree_sha256": _tree_sha256(destination / "arms"),
    }
    atomic_write_json(destination / "build_manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(benchmark=args.benchmark, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
