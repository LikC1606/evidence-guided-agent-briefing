#!/usr/bin/env python3
"""Compile, audit, and freeze the three-arm EGAB-Lite paper profile."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite import (
    LITE_MAIN_ARMS,
    build_lite_calibration_report,
    generate_egab_lite_arms,
)
from scripts.egab_lite_source_independence import (
    build_lite_source_independence_audit,
)
from scripts.reference_class_predictive_prior import (
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import (
    validate_task_conditioning_audit,
)
from scripts.task_prior_contracts import atomic_write_json


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def finalize_egab_lite(
    *,
    package_root: Path,
    reference_cases_path: Path | None,
    output_root: Path,
    cohort_root: Path | None = None,
) -> dict[str, object]:
    package = package_root.expanduser().resolve()
    cohort = cohort_root.expanduser().resolve() if cohort_root is not None else package
    if cohort_root is not None:
        task_contract = _load_json(package / "task_contract.json")
        bridge = _load_json(cohort / "REFERENCE_BRIDGE_DECISION.json")
        if bridge.get("status") != "admitted":
            raise ValueError("retrieval-to-reference bridge is not admitted")
        if bridge.get("task_contract_sha256") != canonical_sha256(task_contract):
            raise ValueError("cohort bridge does not bind the package task contract")
        frozen_reference_path = cohort / "reference_class_cases.json"
        if (
            reference_cases_path is not None
            and canonical_sha256(_load_json(reference_cases_path.expanduser().resolve()))
            != canonical_sha256(_load_json(frozen_reference_path))
        ):
            raise ValueError("explicit reference cases disagree with the cohort bridge")
        reference_path = frozen_reference_path
    elif reference_cases_path is None:
        raise ValueError("reference_cases_path is required without cohort_root")
    else:
        reference_path = reference_cases_path.expanduser().resolve()
    reference = _load_json(reference_path)
    evidence = _load_json(package / "evidence.json")
    compiled = _load_json(cohort / "predictive_prior.json")
    conditioning = _load_json(cohort / "task_conditioning_audit.json")
    if cohort_root is not None:
        if task_contract.get("task_id") != reference.get("task_id"):
            raise ValueError("package task contract and cohort task IDs do not match")
        source_manifest = _load_json(cohort / "source_family_manifest.json")
        source_audit = _load_json(cohort / "source_independence_audit.json")
        recomputed_source_audit = build_lite_source_independence_audit(
            reference_cases=reference,
            source_family_manifest=source_manifest,
        )
        if canonical_sha256(source_audit) != canonical_sha256(
            recomputed_source_audit
        ):
            raise ValueError("cohort source-independence audit does not recompute")
        if source_audit.get("positive_efficacy_eligible") is not True:
            raise ValueError("cohort source-independence audit is not eligible")
        if (
            bridge.get("reference_cases_sha256") != canonical_sha256(reference)
            or bridge.get("predictive_prior_sha256") != canonical_sha256(compiled)
            or bridge.get("source_independence_audit_sha256")
            != canonical_sha256(source_audit)
        ):
            raise ValueError("cohort bridge artifact hashes do not match")
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    prior_errors = validate_reference_class_predictive_prior(compiled)
    conditioning_errors = validate_task_conditioning_audit(conditioning)
    if prior_errors or conditioning_errors:
        raise ValueError("; ".join([*prior_errors, *conditioning_errors]))
    reference_sha256 = canonical_sha256(reference)
    compiled_sha256 = canonical_sha256(compiled)
    if compiled.get("reference_cases_sha256") != reference_sha256:
        raise ValueError("conditioned prior does not bind the frozen reference cases")
    if conditioning.get("matched_reference_cases_sha256") != reference_sha256:
        raise ValueError("task-conditioning audit does not bind the reference cases")
    if conditioning.get("admitted_predictive_prior_sha256") != compiled_sha256:
        raise ValueError("task-conditioning audit does not bind the predictive prior")
    if not (
        conditioning.get("task_id")
        == compiled.get("task_id")
        == reference.get("task_id")
    ):
        raise ValueError("task-conditioning artifacts have inconsistent task IDs")
    informative_factor_ids = {
        str(row["factor_id"]) for row in compiled["factors"] if row["informative"]
    }
    calibration_factor_ids = informative_factor_ids or {
        str(row["factor_id"]) for row in compiled["factors"]
    }
    calibration = None
    try:
        calibration = build_lite_calibration_report(
            reference,
            factor_ids=calibration_factor_ids,
        )
    except ValueError:
        if conditioning["status"] == "admitted":
            raise
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"EGAB-Lite finalization output already exists: {output}")
    output.mkdir(parents=True)
    atomic_write_json(output / "reference_class_cases.frozen.json", reference)
    atomic_write_json(output / "predictive_prior.conditioned.json", compiled)
    atomic_write_json(output / "task_conditioning_audit.frozen.json", conditioning)
    if calibration is not None:
        atomic_write_json(output / "prior_calibration_report.json", calibration)

    reasons: list[str] = []
    if conditioning["status"] != "admitted":
        reasons.append("task_conditioned_prior_abstained")
    if compiled["prior_readiness"] != "ready":
        reasons.append("no_informative_reference_class_property")
    if calibration is None:
        reasons.append("insufficient_matched_reference_cases_for_calibration")
    informative = [row for row in compiled["factors"] if row["informative"]]
    if any(row["factor_type"] != "property" for row in informative):
        reasons.append("lite_profile_requires_property_factors")
    if len(informative) != 1:
        reasons.append("lite_profile_requires_exactly_one_binary_property")
    if calibration is not None:
        properties = calibration["properties"]
        if any(
            row["true_count"] == 0 or row["false_count"] == 0
            for row in properties
        ):
            reasons.append("reference_outcomes_lack_state_coverage")
        if any(
            row["brier_score"] >= row["uniform_brier_score"]
            for row in properties
        ):
            reasons.append("loo_brier_not_better_than_uniform")
        if any(
            row["log_loss"] >= row["uniform_log_loss"]
            for row in properties
        ):
            reasons.append("loo_log_loss_not_better_than_uniform")
    admitted = not reasons
    decision: dict[str, object] = {
        "contract_version": "egab.egab_lite_finalization.v2",
        "task_id": compiled["task_id"],
        "reference_cases_sha256": compiled["reference_cases_sha256"],
        "status": "admitted" if admitted else "rejected",
        "reason_codes": reasons,
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "prior_delivery_mode": "direct_probability",
        "online_prior_update": False,
        "task_conditioning_audit_sha256": canonical_sha256(conditioning),
        "arms": [],
        "treatment_arms_generated": False,
    }
    if admitted:
        manifests = generate_egab_lite_arms(
            package_root=package,
            reference_cases=reference,
            compiled_prior=compiled,
            output_root=output / "arms",
            prior_delivery_mode="direct_probability",
            arms=LITE_MAIN_ARMS,
        )
        if tuple(manifests) != LITE_MAIN_ARMS:
            raise ValueError("EGAB-Lite generator did not produce the main three arms")
        decision["arms"] = list(manifests)
        decision["treatment_arms_generated"] = True
    atomic_write_json(output / "FINALIZATION_DECISION.json", decision)
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--reference-cases", type=Path)
    parser.add_argument("--cohort", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    decision = finalize_egab_lite(
        package_root=args.package,
        reference_cases_path=args.reference_cases,
        output_root=args.output,
        cohort_root=args.cohort,
    )
    print(json.dumps(decision, ensure_ascii=True, sort_keys=True))
    return 0 if decision["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
