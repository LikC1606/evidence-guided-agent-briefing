#!/usr/bin/env python3
"""Finalize admitted V12 task arms or record a treatment-blind rejection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_fixed_prior_arms import generate_fixed_prior_v12_arms
from scripts.fixed_prior_admission import validate_fixed_prior_admission
from scripts.fixed_task_prior import build_task_start_prior
from scripts.prior_source_robustness import neutralize_fragile_factors
from scripts.task_prior_contracts import atomic_write_json


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def finalize_v12(
    *,
    package_root: Path,
    native_hypothesis_path: Path,
    admission_audit_path: Path,
    output_root: Path,
) -> dict[str, object]:
    package = package_root.expanduser().resolve()
    native = _load_json(native_hypothesis_path.expanduser().resolve())
    audit = _load_json(admission_audit_path.expanduser().resolve())
    task = _load_json(package / "task_contract.json")
    latent = _load_json(package / "latent_prior.json")
    bridge = _load_json(package / "factor_decision_bridge.json")
    robustness = _load_json(package / "prior_robustness.json")
    prior = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    prior = neutralize_fragile_factors(prior, robustness)
    audit_errors = validate_fixed_prior_admission(
        audit,
        prior=prior,
        decision_bridge=bridge,
        task_contract=task,
        native_hypothesis=native,
        source_robustness=robustness,
    )
    if audit_errors:
        raise ValueError("; ".join(audit_errors))
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"V12 finalization output already exists: {output}")
    output.mkdir(parents=True)
    decision: dict[str, object] = {
        "contract_version": "egab.fixed_prior_v12_finalization.v1",
        "task_id": audit.get("task_id"),
        "admission_status": audit.get("status"),
        "reason_codes": audit.get("reason_codes", []),
        "treatment_arms_generated": False,
        "arms": [],
    }
    if audit.get("status") == "admitted":
        arms = generate_fixed_prior_v12_arms(
            package, audit, native, output / "arms"
        )
        decision["treatment_arms_generated"] = True
        decision["arms"] = list(arms)
    elif audit.get("status") != "rejected":
        raise ValueError("V12 finalization requires an admitted or rejected audit")
    atomic_write_json(output / "FINALIZATION_DECISION.json", decision)
    return decision


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--native-hypothesis", required=True, type=Path)
    parser.add_argument("--admission-audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    decision = finalize_v12(
        package_root=args.package,
        native_hypothesis_path=args.native_hypothesis,
        admission_audit_path=args.admission_audit,
        output_root=args.output,
    )
    print(json.dumps(decision, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
