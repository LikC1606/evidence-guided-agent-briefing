#!/usr/bin/env python3
"""Compile and finalize an EGAB V13 reference-class predictive-prior task."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import (
    generate_predictive_prior_v13_arms,
)
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
    validate_headroom_audit,
    validate_reference_evidence_bindings,
)
from scripts.task_prior_contracts import atomic_write_json


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def finalize_predictive_prior_v13(
    *,
    package_root: Path,
    reference_cases_path: Path,
    headroom_audit_path: Path,
    output_root: Path,
    include_permuted: bool = True,
) -> dict[str, object]:
    package = package_root.expanduser().resolve()
    reference = _load_json(reference_cases_path.expanduser().resolve())
    headroom = _load_json(headroom_audit_path.expanduser().resolve())
    evidence = _load_json(package / "evidence.json")
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    headroom_errors = validate_headroom_audit(headroom)
    if binding_errors or headroom_errors:
        raise ValueError("; ".join([*binding_errors, *headroom_errors]))
    compiled = compile_reference_class_predictive_prior(reference)
    if headroom.get("task_id") != compiled.get("task_id"):
        raise ValueError("V13 headroom and predictive-prior task mismatch")
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"V13 finalization output already exists: {output}")
    output.mkdir(parents=True)
    atomic_write_json(output / "reference_class_cases.frozen.json", reference)
    atomic_write_json(output / "predictive_prior.compiler.json", compiled)
    atomic_write_json(output / "headroom_audit.frozen.json", headroom)
    admitted = (
        compiled["prior_readiness"] == "ready"
        and headroom["status"] == "passed"
    )
    reason_codes: list[str] = []
    if compiled["prior_readiness"] != "ready":
        reason_codes.append("no_informative_reference_class_factor")
    if headroom["status"] != "passed":
        reason_codes.extend(str(value) for value in headroom["reason_codes"])
    decision: dict[str, object] = {
        "contract_version": "egab.predictive_prior_v13_finalization.v1",
        "task_id": compiled["task_id"],
        "status": "admitted" if admitted else "rejected",
        "reason_codes": reason_codes,
        "treatment_arms_generated": False,
        "arms": [],
    }
    if admitted:
        manifests = generate_predictive_prior_v13_arms(
            package_root=package,
            reference_cases=reference,
            compiled_prior=compiled,
            headroom_audit=headroom,
            output_root=output / "arms",
            include_permuted=include_permuted,
        )
        decision["treatment_arms_generated"] = True
        decision["arms"] = list(manifests)
    atomic_write_json(output / "FINALIZATION_DECISION.json", decision)
    return decision


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--reference-cases", required=True, type=Path)
    parser.add_argument("--headroom-audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--no-permuted", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    decision = finalize_predictive_prior_v13(
        package_root=args.package,
        reference_cases_path=args.reference_cases,
        headroom_audit_path=args.headroom_audit,
        output_root=args.output,
        include_permuted=not args.no_permuted,
    )
    print(json.dumps(decision, ensure_ascii=False, sort_keys=True))
    return 0 if decision["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
