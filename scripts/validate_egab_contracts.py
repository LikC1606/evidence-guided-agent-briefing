#!/usr/bin/env python3
"""Validate EGAB versioned artifact contracts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


POLICY_IR_VERSION = "egab.policy_ir.v1"
ROUTE_TRAJECTORY_VERSION = "egab.route_trajectory.v1"
VALID_RUN_VERSION = "egab.valid_run_curation.v1"
FAILURE_DIAGNOSIS_VERSION = "egab.failure_diagnosis.v1"
EXPERIMENT_PROTOCOL_VERSION = "egab.experiment_protocol.v1"
FAILURE_TYPES = {
    "retrieval_mismatch",
    "weak_route_compilation",
    "brief_ignored",
    "invalid_proposal",
    "endpoint_variance",
    "post_hoc_contamination",
    "valid_run_curation_risk",
}
FAILURE_SEVERITIES = {"low", "medium", "high"}

POLICY_REQUIRED = {
    "contract_version",
    "task",
    "evidence_cards",
    "route_clusters",
    "review_actions",
    "pivot_rules",
    "avoid_list",
    "claim_boundaries",
    "abstention",
}

VALID_RUN_CSV_REQUIRED = {
    "claim_tier",
    "include_reason",
    "run_root",
    "run_dir",
    "arm",
    "seed_base",
    "status",
    "candidate_runs",
    "max_runs",
    "context_contract_ok",
}
EXPERIMENT_PROTOCOL_REQUIRED = {
    "contract_version",
    "experiment_name",
    "objective",
    "arms",
    "matched_factors",
    "primary_process_metrics",
    "endpoint_metrics",
    "inclusion_criteria",
    "exclusion_criteria",
    "claim_boundaries",
}
EXPERIMENT_PROTOCOL_ARMS = {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}


def read_json(path: Path, errors: list[str]) -> Any:
    if not path.is_file():
        errors.append(f"missing artifact: {path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"cannot parse JSON {path}: {exc}")
        return None


def read_csv(path: Path, errors: list[str]) -> list[dict[str, str]]:
    if not path.is_file():
        errors.append(f"missing artifact: {path}")
        return []
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except Exception as exc:
        errors.append(f"cannot parse CSV {path}: {exc}")
        return []


def require_type(errors: list[str], path: str, value: Any, expected_type: type | tuple[type, ...]) -> bool:
    if not isinstance(value, expected_type):
        if isinstance(expected_type, tuple):
            type_name = "|".join(item.__name__ for item in expected_type)
        else:
            type_name = expected_type.__name__
        errors.append(f"{path} must be {type_name}")
        return False
    return True


def validate_policy_ir(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("policy_ir root must be object")
        return None, errors
    missing = sorted(POLICY_REQUIRED - set(payload))
    if missing:
        errors.append(f"policy_ir missing required fields: {', '.join(missing)}")
    if payload.get("contract_version") != POLICY_IR_VERSION:
        errors.append(f"policy_ir contract_version must be {POLICY_IR_VERSION}")
    require_type(errors, "policy_ir.evidence_cards", payload.get("evidence_cards"), list)
    require_type(errors, "policy_ir.route_clusters", payload.get("route_clusters"), list)
    require_type(errors, "policy_ir.review_actions", payload.get("review_actions"), dict)
    require_type(errors, "policy_ir.pivot_rules", payload.get("pivot_rules"), list)
    require_type(errors, "policy_ir.avoid_list", payload.get("avoid_list"), list)
    require_type(errors, "policy_ir.claim_boundaries", payload.get("claim_boundaries"), list)
    require_type(errors, "policy_ir.abstention", payload.get("abstention"), dict)
    if isinstance(payload.get("claim_boundaries"), list) and not payload["claim_boundaries"]:
        errors.append("policy_ir.claim_boundaries must not be empty")
    if isinstance(payload.get("abstention"), dict) and "no_strong_route_available" not in payload["abstention"]:
        errors.append("policy_ir.abstention missing no_strong_route_available")
    if isinstance(payload.get("evidence_cards"), list):
        for index, card in enumerate(payload["evidence_cards"]):
            if not isinstance(card, dict) or not card.get("evidence_id"):
                errors.append(f"policy_ir.evidence_cards[{index}] missing evidence_id")
    if isinstance(payload.get("route_clusters"), list):
        for index, cluster in enumerate(payload["route_clusters"]):
            if not isinstance(cluster, dict):
                errors.append(f"policy_ir.route_clusters[{index}] must be object")
                continue
            if "supporting_evidence_ids" not in cluster:
                errors.append(f"policy_ir.route_clusters[{index}] missing supporting_evidence_ids")
            elif not isinstance(cluster.get("supporting_evidence_ids"), list):
                errors.append(f"policy_ir.route_clusters[{index}].supporting_evidence_ids must be list")
    return str(payload.get("contract_version") or ""), errors


def validate_route_summary(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if isinstance(payload, list):
        payload = {"contract_version": ROUTE_TRAJECTORY_VERSION, "runs": payload}
    if not isinstance(payload, dict):
        errors.append("route_trajectory root must be object or legacy list")
        return None, errors
    if payload.get("contract_version") != ROUTE_TRAJECTORY_VERSION:
        errors.append(f"route_trajectory contract_version must be {ROUTE_TRAJECTORY_VERSION}")
    runs = payload.get("runs")
    if not isinstance(runs, list):
        errors.append("route_trajectory.runs must be list")
        return str(payload.get("contract_version") or ""), errors
    for index, row in enumerate(runs):
        if not isinstance(row, dict):
            errors.append(f"route_trajectory.runs[{index}] must be object")
            continue
        for field in ("run_dir", "arm", "rounds"):
            if field not in row:
                errors.append(f"route_trajectory.runs[{index}] missing {field}")
    return str(payload.get("contract_version") or ""), errors


def validate_valid_run_summary(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("valid_run_curation root must be object")
        return None, errors
    if payload.get("contract_version") != VALID_RUN_VERSION:
        errors.append(f"valid_run_curation contract_version must be {VALID_RUN_VERSION}")
    tables = payload.get("tables")
    if not isinstance(tables, dict):
        errors.append("valid_run_curation.tables must be object")
        return str(payload.get("contract_version") or ""), errors
    for table_name, table in tables.items():
        if not isinstance(table, dict):
            errors.append(f"valid_run_curation.tables.{table_name} must be object")
            continue
        for field in ("claim_tier", "included_rows", "excluded_rows", "matched_seeds", "arms"):
            if field not in table:
                errors.append(f"valid_run_curation.tables.{table_name} missing {field}")
    return str(payload.get("contract_version") or ""), errors


def validate_valid_run_csv(path: Path) -> tuple[str, list[str]]:
    errors: list[str] = []
    rows = read_csv(path, errors)
    if not rows:
        errors.append("valid_run_csv has no rows")
        return VALID_RUN_VERSION, errors
    fields = set(rows[0])
    missing = sorted(VALID_RUN_CSV_REQUIRED - fields)
    if missing:
        errors.append(f"valid_run_csv missing required fields: {', '.join(missing)}")
    for index, row in enumerate(rows):
        if row.get("status") != "complete":
            errors.append(f"valid_run_csv row {index} status must be complete")
        if not row.get("claim_tier"):
            errors.append(f"valid_run_csv row {index} missing claim_tier")
    return VALID_RUN_VERSION, errors


def validate_failure_diagnosis(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("failure_diagnosis root must be object")
        return None, errors
    if payload.get("contract_version") != FAILURE_DIAGNOSIS_VERSION:
        errors.append(f"failure_diagnosis contract_version must be {FAILURE_DIAGNOSIS_VERSION}")
    if payload.get("status") != "diagnosed":
        errors.append("failure_diagnosis.status must be diagnosed")
    failures = payload.get("failures")
    if not isinstance(failures, list):
        errors.append("failure_diagnosis.failures must be list")
        return str(payload.get("contract_version") or ""), errors
    failure_count = payload.get("failure_count")
    if not isinstance(failure_count, int):
        errors.append("failure_diagnosis.failure_count must be integer")
    elif failure_count != len(failures):
        errors.append("failure_diagnosis.failure_count must equal len(failures)")
    boundary = payload.get("diagnostic_boundary")
    if not isinstance(boundary, str) or not boundary.strip():
        errors.append("failure_diagnosis.diagnostic_boundary must be non-empty string")
    for index, failure in enumerate(failures):
        if not isinstance(failure, dict):
            errors.append(f"failure_diagnosis.failures[{index}] must be object")
            continue
        if failure.get("type") not in FAILURE_TYPES:
            errors.append(f"failure_diagnosis.failures[{index}].type unknown")
        if failure.get("severity") not in FAILURE_SEVERITIES:
            errors.append(f"failure_diagnosis.failures[{index}].severity must be low, medium, or high")
        evidence = failure.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            errors.append(f"failure_diagnosis.failures[{index}].evidence must be non-empty string")
    return str(payload.get("contract_version") or ""), errors


def validate_experiment_protocol(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("experiment_protocol root must be object")
        return None, errors
    missing = sorted(EXPERIMENT_PROTOCOL_REQUIRED - set(payload))
    if missing:
        errors.append(f"experiment_protocol missing required fields: {', '.join(missing)}")
    if payload.get("contract_version") != EXPERIMENT_PROTOCOL_VERSION:
        errors.append(f"experiment_protocol contract_version must be {EXPERIMENT_PROTOCOL_VERSION}")
    arms = payload.get("arms")
    if not isinstance(arms, list):
        errors.append("experiment_protocol.arms must be list")
    else:
        names = {str(row.get("name")) for row in arms if isinstance(row, dict)}
        if names != EXPERIMENT_PROTOCOL_ARMS:
            errors.append("experiment_protocol.arms must contain exactly NO_BRIEF, FREE_TEXT_BRIEF, VERIFIED_POLICY_BRIEF")
        for index, arm in enumerate(arms):
            if not isinstance(arm, dict):
                errors.append(f"experiment_protocol.arms[{index}] must be object")
                continue
            if not isinstance(arm.get("artifact_contract"), str) or not arm.get("artifact_contract", "").strip():
                errors.append(f"experiment_protocol.arms[{index}].artifact_contract must be non-empty string")
    require_type(errors, "experiment_protocol.matched_factors", payload.get("matched_factors"), dict)
    for field in ["primary_process_metrics", "endpoint_metrics", "inclusion_criteria", "exclusion_criteria", "claim_boundaries"]:
        value = payload.get(field)
        if require_type(errors, f"experiment_protocol.{field}", value, list) and not value:
            errors.append(f"experiment_protocol.{field} must not be empty")
    matched = payload.get("matched_factors")
    if isinstance(matched, dict):
        for field in ["agent", "model_backend", "task", "seed_set", "budget", "evaluator", "allowed_edit_surface"]:
            if field not in matched:
                errors.append(f"experiment_protocol.matched_factors missing {field}")
    return str(payload.get("contract_version") or ""), errors


def validate(args: argparse.Namespace) -> dict[str, Any]:
    errors: list[str] = []
    validated: dict[str, str] = {}
    if args.policy_ir:
        version, artifact_errors = validate_policy_ir(args.policy_ir)
        errors.extend(artifact_errors)
        if version:
            validated["policy_ir"] = version
    if args.route_summary:
        version, artifact_errors = validate_route_summary(args.route_summary)
        errors.extend(artifact_errors)
        if version:
            validated["route_trajectory"] = version
    if args.valid_run_summary:
        version, artifact_errors = validate_valid_run_summary(args.valid_run_summary)
        errors.extend(artifact_errors)
        if version:
            validated["valid_run_curation"] = version
    if args.valid_run_csv:
        version, artifact_errors = validate_valid_run_csv(args.valid_run_csv)
        errors.extend(artifact_errors)
        validated["valid_run_csv"] = version
    if args.failure_diagnosis:
        version, artifact_errors = validate_failure_diagnosis(args.failure_diagnosis)
        errors.extend(artifact_errors)
        if version:
            validated["failure_diagnosis"] = version
    if args.experiment_protocol:
        version, artifact_errors = validate_experiment_protocol(args.experiment_protocol)
        errors.extend(artifact_errors)
        if version:
            validated["experiment_protocol"] = version
    if not validated and not errors:
        errors.append("no artifacts supplied")
    return {"status": "ok" if not errors else "failed", "validated": validated, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-ir", type=Path)
    parser.add_argument("--route-summary", type=Path)
    parser.add_argument("--valid-run-summary", type=Path)
    parser.add_argument("--valid-run-csv", type=Path)
    parser.add_argument("--failure-diagnosis", type=Path)
    parser.add_argument("--experiment-protocol", type=Path)
    args = parser.parse_args()
    result = validate(args)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
