#!/usr/bin/env python3
"""Generate treatment-blind V14 arm bundles for UCI HAR."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import generate_predictive_prior_v14_arms
from scripts.reference_class_predictive_prior import build_headroom_audit
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(*, suite_root: Path, output_root: Path) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    suite_path = suite / "SUITE_MANIFEST.json"
    decision_path = suite / "NATIVE_HEADROOM_DECISION.json"
    prior_build_path = suite / "HAR_SOURCE_CONDITIONED_PRIOR_BUILD.json"
    crn_path = suite / "PUBLIC_V14_CRN_PROTOCOL.json"
    manifest = _load(suite_path)
    decision = _load(decision_path)
    prior_build = _load(prior_build_path)
    crn = _load(crn_path)
    if manifest.get("treatment_arms_generated") is not False:
        raise ValueError("suite already records treatment-arm generation")
    if manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("arm generation must precede treatment outcomes")
    if (
        decision.get("status") != "admitted"
        or decision.get("treatment_generation_allowed") is not True
        or decision.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("Native admission does not allow treatment")
    if (
        prior_build.get("status") != "ready"
        or prior_build.get("treatment_arms_generated") is not False
        or prior_build.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("source-conditioned prior is not treatment-blind and ready")
    if (
        crn.get("status") != "frozen_before_treatment"
        or crn.get("treatment_arms_generated") is not False
        or crn.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("CRNs were not frozen before treatment")
    task_ids = [str(value) for value in manifest.get("task_ids", [])]
    if task_ids != [str(value) for value in prior_build.get("task_ids", [])]:
        raise ValueError("prior tasks do not match suite")
    if set(task_ids) != {str(value) for value in crn.get("task_ids", [])}:
        raise ValueError("CRN tasks do not match suite")
    decision_rows = {
        str(row["task_id"]): row
        for row in decision.get("tasks", [])
        if isinstance(row, dict) and "task_id" in row
    }
    if set(decision_rows) != set(task_ids):
        raise ValueError("Native admission rows do not match suite")

    output.mkdir(parents=True)
    task_rows: list[dict[str, object]] = []
    for task_id in task_ids:
        task_root = suite / task_id
        build_manifest = _load(task_root / "build_manifest.json")
        reference = _load(task_root / "reference_class_cases.json")
        prior = _load(task_root / "predictive_prior_preview.json")
        native = decision_rows[task_id]
        headroom = build_headroom_audit(
            task_id=task_id,
            ceiling_reached=False,
            native_artifact_sha256=str(native["round_manifest_sha256"]),
            evaluator_sha256=str(build_manifest["evaluator_sha256"]),
        )
        atomic_write_json(task_root / "predictive_headroom_audit.json", headroom)
        task_output = output / task_id
        arms = generate_predictive_prior_v14_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference,
            compiled_prior=prior,
            headroom_audit=headroom,
            output_root=task_output,
            include_permuted=False,
        )
        if set(arms) != {
            "NATIVE",
            "EVIDENCE_ONLY",
            "UNIFORM_PRIOR",
            "LITERATURE_PRIOR",
        }:
            raise ValueError("HAR V14 requires exactly four main arm bundles")
        task_rows.append(
            {
                "task_id": task_id,
                "reference_cases_sha256": canonical_sha256(reference),
                "predictive_prior_sha256": canonical_sha256(prior),
                "headroom_audit_sha256": canonical_sha256(headroom),
                "source_conditioning_sha256": _sha256(
                    task_root / "prior_package" / "source_conditioning.json"
                ),
                "arm_manifest_sha256": {
                    arm: _sha256(task_output / arm / "arm_manifest.json")
                    for arm in sorted(arms)
                },
            }
        )
    report: dict[str, object] = {
        "contract_version": "egab.uci_har_predictive_v14_arm_build.v1",
        "status": "ready_for_paired_pilot",
        "task_ids": task_ids,
        "arms": [
            "NATIVE",
            "EVIDENCE_ONLY",
            "UNIFORM_PRIOR",
            "LITERATURE_PRIOR",
        ],
        "source_suite_manifest_sha256": _sha256(suite_path),
        "source_native_decision_sha256": _sha256(decision_path),
        "source_conditioned_prior_build_sha256": _sha256(prior_build_path),
        "source_crn_protocol_sha256": _sha256(crn_path),
        "probability_visible_to_agent": False,
        "source_observation_visible_to_agent": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "tasks": task_rows,
        "treatment_arms_generated": True,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
        "next_action": "run_first_discordant_uniform_vs_literature_pilot",
    }
    atomic_write_json(output / "ARM_BUILD_MANIFEST.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = generate(suite_root=args.suite_root, output_root=args.output_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
