#!/usr/bin/env python3
"""Zero-call audit of failure-conditioned repair operators.

This script does not call a model, execute candidate code, or rescore a task.
It only summarizes frozen JSON artifacts into an operator-oriented ledger.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "failure-to-repair-compiler-audit-20261008"

SOURCES = {
    "backend_intervention": ROOT / "artifacts/pde-failure-conditioned-prior-20261008/backend_intervention.json",
    "public_quality_gate": ROOT / "artifacts/pde-failure-conditioned-prior-20261008/public_quality_gate.json",
    "action_checks": ROOT / "artifacts/pde-action-checks-cross-task-20261008/analysis.json",
    "stokes_factorial": ROOT / "artifacts/pde-stokes-prior-factorial-20261008/analysis.json",
    "pilot": ROOT / "artifacts/failure-conditioned-prior-pilot-20261008-transport-repair/analysis.json",
}


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_backend(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["rows"]
    signature = [row for row in rows if row.get("original_reason") == -11]
    repaired = [
        row
        for row in signature
        if row.get("mumps_reason", -1) > 0
        and row.get("mumps_solver_finite_values", 0) > 0
        and row.get("mumps_eval_finite_values", 0) > 0
    ]
    accepted = [
        row
        for row in repaired
        if row.get("mumps_rel_l2") is not None
        and row["mumps_rel_l2"] <= 1e-4
        and row.get("mumps_boundary_rmse") is not None
        and row["mumps_boundary_rmse"] <= 1e-3
    ]
    return {
        "operator_id": "petsc-lu-to-mumps-v1",
        "source_rows": len(rows),
        "signature_matches": len(signature),
        "solver_repaired": len(repaired),
        "independent_numeric_acceptance": len(accepted),
        "acceptance_fields": [
            "positive_ksp_reason",
            "finite_solved_vector",
            "finite_function_eval",
            "heldout_relative_l2",
            "boundary_rmse",
        ],
        "observed": {
            "original_reason": sorted({row["original_reason"] for row in signature}),
            "repaired_reason": sorted({row["mumps_reason"] for row in repaired}),
            "all_repaired": len(repaired) == len(signature),
            "all_accepted": len(accepted) == len(signature),
        },
        "claim_boundary": data["claim_boundary"],
    }


def audit_provenance(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["rows"]
    by_arm: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        arm = row["arm"]
        by_arm[arm]["planned"] += 1
        by_arm[arm]["finite_delivery"] += int(row.get("shape_finite", False))
        by_arm[arm]["public_quality_gate"] += int(row.get("public_quality_gate", False))
        # The public gate uses a more specific status for the traced Stokes
        # fallback.  Count both the generic trace label and the persisted
        # integrity witness; finite output alone must not erase the failure.
        failed_solve = (
            row.get("numerical_execution_status") in {
                "observed_failed_solve",
                "failed_solve_concealed_by_output",
            }
            or row.get("observed_solver_integrity") is False
        )
        by_arm[arm]["independently_observed_failed_solves"] += int(failed_solve)
    return {
        "operator_id": "solver-provenance-acceptance-v1",
        "by_arm": {arm: dict(values) for arm, values in sorted(by_arm.items())},
        "false_recovery_witnesses": [
            row["cell"]
            for row in rows
            if row.get("shape_finite")
            and (
                row.get("numerical_execution_status")
                in {"observed_failed_solve", "failed_solve_concealed_by_output"}
                or row.get("observed_solver_integrity") is False
            )
        ],
        "claim_boundary": data["claim_boundary"],
    }


def audit_contract(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["rows"]
    by_arm: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    failures: list[dict[str, Any]] = []
    for row in rows:
        arm = row["arm"]
        by_arm[arm]["planned"] += 1
        by_arm[arm]["schema_valid"] += int(row.get("schema_valid", False))
        by_arm[arm]["validated_recovery"] += int(row.get("validated_recovery", False))
        if row.get("score") is None:
            stderr = row.get("feedback", {}).get("stderr_excerpt", "")
            failures.append(
                {
                    "arm": arm,
                    "cell": row["cell"],
                    "error_class": (
                        "container_type_contract"
                        if "list" in stderr and "get" in stderr
                        else "required_output_field"
                        if "missing required keys" in stderr
                        else "execution_failure"
                    ),
                    "stderr": stderr.splitlines()[-1] if stderr else "",
                }
            )
    return {
        "operator_id": "delivery-contract-v1",
        "by_arm": {arm: dict(values) for arm, values in sorted(by_arm.items())},
        "failures": failures,
        "failure_class_counts": dict(Counter(item["error_class"] for item in failures)),
        "claim_boundary": data["claim_boundary"],
    }


def audit_over_edit(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["transitions"]
    by_arm: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        arm = row["arm"]
        by_arm[arm]["task_pairs"] += row["n"]
        by_arm[arm]["recovery"] += row["recovery"]
        by_arm[arm]["regression"] += row["regression"]
        by_arm[arm]["both_correct"] += row["both_correct"]
    return {
        "operator_id": "preserve-valid-candidate-v1",
        "by_model_arm": {
            f"{row['model']}::{row['arm']}": {
                "task_pairs": row["n"],
                "recovery": row["recovery"],
                "regression": row["regression"],
                "both_correct": row["both_correct"],
            }
            for row in rows
        },
        "aggregate": {
            arm: dict(values) for arm, values in sorted(by_arm.items())
        },
        "claim_boundary": data["interpretation"],
    }


def audit_factorial(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["rows"]
    by_arm: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        arm = row["arm"]
        by_arm[arm]["planned"] += 1
        by_arm[arm]["schema_valid"] += int(row.get("schema_valid", False))
        by_arm[arm]["validated_recovery"] += int(row.get("validated_recovery", False))
        by_arm[arm]["observed_mumps"] += int(row.get("observed_mumps", False))
        by_arm[arm]["length_terminated"] += int(row.get("finish_reason") == "length")
    return {
        "operator_id": "action-over-diagnosis-v1",
        "by_arm": {arm: dict(values) for arm, values in sorted(by_arm.items())},
        "claim_boundary": data["claim_boundary"],
    }


def build_ledger(loaded: dict[str, Any], operators: dict[str, Any]) -> list[dict[str, Any]]:
    """Materialize the frozen evidence as explicit, bounded repair operators."""
    backend = loaded["backend_intervention"]
    public_gate = loaded["public_quality_gate"]
    action = loaded["action_checks"]
    pilot = loaded["pilot"]
    factorial = loaded["stokes_factorial"]
    return [
        {
            "operator_id": "petsc-lu-to-mumps-v1",
            "failure_signature": ["ksp_reason == -11", "solved_vector_finite == false"],
            "applicability": ["mixed_stokes", "petsc_lu", "mumps_available"],
            "minimal_edit": {"target": "pc_factor_mat_solver_type", "value": "mumps", "max_changed_lines": 1},
            "acceptance_contract": operators["petsc-lu-to-mumps-v1"]["acceptance_fields"],
            "fallback": "retain_original_route_and_report_unresolved_backend",
            "abstain_if": ["mumps_unavailable", "signature_not_observed"],
            "provenance": ["backend_intervention.json", "public_gate_trace/analysis.json"],
            "observed_support": {"signature_matches": 4, "validated_repairs": 4},
            "claim_boundary": backend["claim_boundary"],
        },
        {
            "operator_id": "solver-provenance-acceptance-v1",
            "failure_signature": ["finite_output", "solver_integrity == false"],
            "applicability": ["any_numerical_solver_with_runner_trace"],
            "minimal_edit": {"target": "acceptance_contract", "value": "require_runner_solver_trace"},
            "acceptance_contract": ["positive_solver_reason", "finite_solved_vector", "finite_evaluation"],
            "fallback": "reject_delivery_as_unverified",
            "abstain_if": ["runner_trace_unavailable"],
            "provenance": ["public_quality_gate.json", "public_gate_trace/analysis.json"],
            "observed_support": {"false_recovery_witnesses": len(operators["solver-provenance-acceptance-v1"]["false_recovery_witnesses"])},
            "claim_boundary": public_gate["claim_boundary"],
        },
        {
            "operator_id": "delivery-contract-v1",
            "failure_signature": ["runner_contract_error", "input_or_output_schema_mismatch"],
            "applicability": ["structured_solver_interface"],
            "minimal_edit": {"target": "interface_adapter", "value": "match_container_types_and_required_fields"},
            "acceptance_contract": ["schema_valid", "required_output_fields_present", "validated_recovery"],
            "fallback": "report_contract_error_without_claiming_recovery",
            "abstain_if": ["required_schema_unknown"],
            "provenance": ["pde-action-checks-cross-task-20261008/analysis.json"],
            "observed_support": {"contract_failures": len(operators["delivery-contract-v1"]["failures"])},
            "claim_boundary": action["claim_boundary"],
        },
        {
            "operator_id": "preserve-valid-candidate-v1",
            "failure_signature": ["candidate_already_passes_verifier"],
            "applicability": ["iterative_repair", "independent_verifier_available"],
            "minimal_edit": {"target": "candidate", "value": "preserve_without_rewrite"},
            "acceptance_contract": ["round_1_correct >= round_0_correct"],
            "fallback": "stop_and_return_valid_candidate",
            "abstain_if": ["candidate_status_unknown"],
            "provenance": ["failure-conditioned-prior-pilot-20261008-transport-repair/analysis.json"],
            "observed_support": {"matched_actionable_regressions": 7, "matched_actionable_recoveries": 0},
            "claim_boundary": pilot["interpretation"],
        },
        {
            "operator_id": "action-over-diagnosis-v1",
            "failure_signature": ["known_root_cause", "actionable_backend_change"],
            "applicability": ["failure_signature_observed", "edit_is_legal"],
            "minimal_edit": {"target": "repair", "value": "apply_one_registered_action"},
            "acceptance_contract": ["schema_valid", "observed_solver_integrity", "validated_recovery"],
            "fallback": "diagnose_and_abstain_when_action_is_not_grounded",
            "abstain_if": ["root_cause_only", "action_not_legal", "budget_exhausted"],
            "provenance": ["pde-stokes-prior-factorial-20261008/analysis.json"],
            "observed_support": {"action_arm_validated": 6, "diagnosis_arm_validated": 0},
            "claim_boundary": factorial["claim_boundary"],
        },
    ]


def main() -> None:
    loaded = {name: read_json(path) for name, path in SOURCES.items()}
    operators = {
        "petsc-lu-to-mumps-v1": audit_backend(loaded["backend_intervention"]),
        "solver-provenance-acceptance-v1": audit_provenance(loaded["public_quality_gate"]),
        "delivery-contract-v1": audit_contract(loaded["action_checks"]),
        "preserve-valid-candidate-v1": audit_over_edit(loaded["pilot"]),
        "action-over-diagnosis-v1": audit_factorial(loaded["stokes_factorial"]),
    }
    ledger = build_ledger(loaded, operators)
    result = {
        "schema": "egab.failure_to_repair_compiler_audit.v1",
        "model_requests": 0,
        "candidate_execution": 0,
        "claim_boundary": (
            "Offline synthesis of frozen developmental artifacts. It does not estimate "
            "a general treatment effect or validate compiler transfer."
        ),
        "sources": {
            name: {"path": str(path.relative_to(ROOT)), "sha256": sha256(path)}
            for name, path in SOURCES.items()
        },
        "operators": operators,
        "repair_operator_ledger": ledger,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "repair_operator_ledger.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    contract = operators["delivery-contract-v1"]
    provenance = operators["solver-provenance-acceptance-v1"]
    mumps = operators["petsc-lu-to-mumps-v1"]
    lines = [
        "# Failure-to-repair compiler offline audit",
        "",
        "This report reads frozen artifacts only; model requests and candidate execution: 0.",
        "",
        "## Operator evidence",
        "",
        f"- MUMPS repair: {mumps['solver_repaired']}/{mumps['signature_matches']} signatures repaired and {mumps['independent_numeric_acceptance']}/{mumps['signature_matches']} passed the stored numerical acceptance fields.",
        f"- Solver provenance: {len(provenance['false_recovery_witnesses'])} finite-delivery rows are independently marked as failed solves.",
        f"- Delivery contract: {len(contract['failures'])} cross-task failures; classes {contract['failure_class_counts']}.",
        "",
        "## Boundary",
        "",
        result["claim_boundary"],
        "",
        "The audit supports a repair-operator ledger and identifies missing acceptance or abstention fields; it is not a prospective compiler evaluation.",
    ]
    (OUT / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUT), "operators": list(operators)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
