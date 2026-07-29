#!/usr/bin/env python3
"""Generate DREAM4 V14 arm bundles after CRN freeze."""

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

from scripts.generate_predictive_prior_arms import generate_predictive_prior_v14_arms
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(
    *, suite_root: Path, frozen_crn_protocol: Path, output_root: Path
) -> dict[str, Any]:
    suite = suite_root.expanduser().resolve()
    crn_path = frozen_crn_protocol.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    crn = _load(crn_path)
    if (
        crn.get("contract_version") != "egab.dream4_predictive_v14_crn.v1"
        or crn.get("status") != "frozen_before_treatment"
        or crn.get("treatment_arms_generated") is not False
        or crn.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("DREAM4 CRN protocol is not frozen before arm generation")
    if crn.get("source_suite_manifest_sha256") != _sha256(suite_manifest_path):
        raise ValueError("DREAM4 CRN protocol is not bound to this suite")
    task_ids = [str(value) for value in suite_manifest["task_ids"]]
    if task_ids != [str(value) for value in crn["task_ids"]]:
        raise ValueError("DREAM4 suite and CRN task identities disagree")
    output.mkdir(parents=True)
    task_rows: list[dict[str, Any]] = []
    for task_id in task_ids:
        task_root = suite / task_id
        reference = _load(task_root / "reference_class_cases.json")
        prior = _load(task_root / "predictive_prior_preview.json")
        headroom = _load(task_root / "predictive_headroom_audit.json")
        manifests = generate_predictive_prior_v14_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference,
            compiled_prior=prior,
            headroom_audit=headroom,
            output_root=output / task_id,
            include_permuted=False,
        )
        probability = float(prior["factors"][0]["probability_true"])
        if not math.isclose(
            probability, float(crn["literature_probability_true"]), abs_tol=1e-12
        ):
            raise ValueError(f"DREAM4 arm probability mismatch: {task_id}")
        task_rows.append(
            {
                "task_id": task_id,
                "arms": sorted(manifests),
                "literature_probability_true": probability,
                "reference_cases_sha256": _sha256(
                    task_root / "reference_class_cases.json"
                ),
                "predictive_prior_sha256": _sha256(
                    task_root / "predictive_prior_preview.json"
                ),
            }
        )
    report = {
        "contract_version": "egab.dream4_predictive_v14_arm_build.v1",
        "status": "ready_for_discordant_pilot",
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_crn_protocol_sha256": _sha256(crn_path),
        "task_ids": task_ids,
        "development_task_id": str(suite_manifest["development_task_id"]),
        "confirmatory_task_ids": [
            str(value) for value in suite_manifest["confirmatory_task_ids"]
        ],
        "arms": ["NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"],
        "proposal_space": "open",
        "prior_delivery": "controller_private_probability_to_agent_state_sample",
        "probability_visible_to_agent": False,
        "source_observation_visible_to_agent": False,
        "online_prior_update": False,
        "treatment_outcomes_seen": False,
        "tasks": task_rows,
    }
    atomic_write_json(output / "ARM_BUILD_MANIFEST.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", required=True, type=Path)
    parser.add_argument("--frozen-crn-protocol", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = generate(
        suite_root=args.suite_root,
        frozen_crn_protocol=args.frozen_crn_protocol,
        output_root=args.output_root,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
