#!/usr/bin/env python3
"""Validate EGAB versioned artifact contracts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    from route_action_constraints import validate_route_action_policy
    from task_prior_adapters import validate_prior_use_trace
else:
    from scripts.route_action_constraints import validate_route_action_policy
    from scripts.task_prior_adapters import validate_prior_use_trace


POLICY_IR_VERSION = "egab.policy_ir.v1"
POLICY_IR_VERSIONS = {
    POLICY_IR_VERSION,
    "egab.policy_ir.v2",
    "egab.policy_ir.v3",
}
ROUTE_TRAJECTORY_VERSION = "egab.route_trajectory.v1"
VALID_RUN_VERSION = "egab.valid_run_curation.v1"
FAILURE_DIAGNOSIS_VERSION = "egab.failure_diagnosis.v1"
EXPERIMENT_PROTOCOL_VERSION = "egab.experiment_protocol.v1"
PROCESS_METRICS_BY_ARM_VERSION = "egab.process_metrics_by_arm.v1"
ENDPOINT_METRICS_BY_ARM_VERSION = "egab.endpoint_metrics_by_arm.v1"
MATCHED_ARM_COMPARISON_VERSION = "egab.matched_arm_comparison.v1"
EXPERIMENT_REPORT_VERSION = "egab.experiment_report.v1"
PRIOR_USE_TRACE_VERSION = "egab.prior_use_trace.v2"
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
    "route_taxonomy",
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
VALID_RUN_PREVIEW_REQUIRED = {
    "preflight_report",
    "preflight_verified",
}
EXPERIMENT_PROTOCOL_REQUIRED = {
    "contract_version",
    "experiment_name",
    "objective",
    "arms",
    "primary_comparison",
    "evidence_pool_control",
    "matched_factors",
    "primary_process_metrics",
    "endpoint_metrics",
    "inclusion_criteria",
    "exclusion_criteria",
    "claim_boundaries",
}
EXPERIMENT_PROTOCOL_ARMS = {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
SOFT_PRIOR_PROTOCOL_ARMS = {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}
BAYESIAN_PRIOR_PROTOCOL_ARMS = {
    "NO_PRIOR",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "EGAB_PRIOR",
}
SOFT_PRIOR_PROTOCOL_REQUIRED = (
    EXPERIMENT_PROTOCOL_REQUIRED
    - {"evidence_pool_control", "primary_process_metrics"}
    | {"evidence_snapshot_control", "mechanism_metrics"}
)
BAYESIAN_PRIOR_PROTOCOL_REQUIRED = SOFT_PRIOR_PROTOCOL_REQUIRED | {"primary_comparisons"}
EXPERIMENT_PROTOCOL_DIAGNOSTIC_ARMS = {"IRRELEVANT_BRIEF", "SEARCH_ONLY"}
DIAGNOSTIC_FORBIDDEN_MOUNTS = {
    "IRRELEVANT_BRIEF": {"agent_brief.md", "policy_ir.json", "evidence_registry.json"},
    "SEARCH_ONLY": {"agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"},
}
EXPERIMENT_REPORT_COMPARISON_REQUIRED = {
    "metric",
    "improvement_direction",
    "matched_seed_count",
    "mean_delta_treatment_minus_control",
    "mean_improvement",
    "bootstrap_ci95_improvement",
}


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


def validate_prior_use_trace_artifact(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if payload is None:
        return None, errors
    report = validate_prior_use_trace(payload, endpoint_status="complete")
    if report["trace_status"] != "valid":
        errors.extend(str(item) for item in report.get("trace_errors", ["invalid prior-use trace"]))
    version = payload.get("contract_version") if isinstance(payload, dict) else None
    return str(version) if version else None, errors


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
    version = payload.get("contract_version")
    if version not in POLICY_IR_VERSIONS:
        errors.append(
            "policy_ir contract_version must be egab.policy_ir.v1, "
            "egab.policy_ir.v2, or egab.policy_ir.v3"
        )
    require_type(errors, "policy_ir.evidence_cards", payload.get("evidence_cards"), list)
    require_type(errors, "policy_ir.route_clusters", payload.get("route_clusters"), list)
    require_type(errors, "policy_ir.review_actions", payload.get("review_actions"), dict)
    require_type(errors, "policy_ir.route_taxonomy", payload.get("route_taxonomy"), dict)
    require_type(errors, "policy_ir.pivot_rules", payload.get("pivot_rules"), list)
    require_type(errors, "policy_ir.avoid_list", payload.get("avoid_list"), list)
    require_type(errors, "policy_ir.claim_boundaries", payload.get("claim_boundaries"), list)
    require_type(errors, "policy_ir.abstention", payload.get("abstention"), dict)
    if isinstance(payload.get("claim_boundaries"), list) and not payload["claim_boundaries"]:
        errors.append("policy_ir.claim_boundaries must not be empty")
    if isinstance(payload.get("abstention"), dict) and "no_strong_route_available" not in payload["abstention"]:
        errors.append("policy_ir.abstention missing no_strong_route_available")
    taxonomy = payload.get("route_taxonomy")
    if isinstance(taxonomy, dict):
        mode = taxonomy.get("mode")
        if mode not in {"lm_static_pack", "dynamic_task_derived"}:
            errors.append("policy_ir.route_taxonomy.mode must be lm_static_pack or dynamic_task_derived")
        if "lm_domain_pack_used" not in taxonomy or not isinstance(taxonomy.get("lm_domain_pack_used"), bool):
            errors.append("policy_ir.route_taxonomy.lm_domain_pack_used must be bool")
        if "route_families" not in taxonomy or not isinstance(taxonomy.get("route_families"), dict):
            errors.append("policy_ir.route_taxonomy.route_families must be object")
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
            if version in {"egab.policy_ir.v2", "egab.policy_ir.v3"} and not cluster.get("route_id"):
                errors.append(f"policy_ir.route_clusters[{index}] missing route_id")
    if version in {"egab.policy_ir.v2", "egab.policy_ir.v3"}:
        protocol = payload.get("decision_protocol")
        if not isinstance(protocol, dict):
            errors.append("policy_ir.decision_protocol must be object")
        else:
            required_rules = {
                "candidate_rule",
                "ordered_guards",
                "selection_rule",
                "incumbent_rule",
                "pivot_rule",
                "uncertainty_rule",
            }
            missing_rules = sorted(required_rules - set(protocol))
            if missing_rules:
                errors.append(
                    "policy_ir.decision_protocol missing required fields: "
                    + ", ".join(missing_rules)
                )
            guards = protocol.get("ordered_guards")
            if not isinstance(guards, list) or not guards:
                errors.append("policy_ir.decision_protocol.ordered_guards must be non-empty list")
    if version == "egab.policy_ir.v3":
        selectable, findings = validate_route_action_policy(payload)
        if not selectable:
            errors.append("policy_ir v3 requires at least one selectable route")
        if findings:
            errors.append("policy_ir v3 contains invalid action constraints")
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
        for field in VALID_RUN_PREVIEW_REQUIRED:
            if field not in table:
                errors.append(f"valid_run_curation.tables.{table_name} missing {field}")
        if "preflight_verified" in table and not isinstance(table.get("preflight_verified"), bool):
            errors.append(f"valid_run_curation.tables.{table_name}.preflight_verified must be bool")
        if "preflight_report" in table and not isinstance(table.get("preflight_report"), str):
            errors.append(f"valid_run_curation.tables.{table_name}.preflight_report must be string")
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
    prior_mode = payload.get("prior_mode", "legacy-policy")
    soft_prior = prior_mode == "soft-prior"
    bayesian_prior = prior_mode == "bayesian-prior"
    if prior_mode not in {"legacy-policy", "soft-prior", "bayesian-prior"}:
        errors.append(
            "experiment_protocol.prior_mode must be legacy-policy, soft-prior, or bayesian-prior"
        )
    required = (
        BAYESIAN_PRIOR_PROTOCOL_REQUIRED
        if bayesian_prior
        else (SOFT_PRIOR_PROTOCOL_REQUIRED if soft_prior else EXPERIMENT_PROTOCOL_REQUIRED)
    )
    missing = sorted(required - set(payload))
    if missing:
        errors.append(f"experiment_protocol missing required fields: {', '.join(missing)}")
    if payload.get("contract_version") != EXPERIMENT_PROTOCOL_VERSION:
        errors.append(f"experiment_protocol contract_version must be {EXPERIMENT_PROTOCOL_VERSION}")
    arms = payload.get("arms")
    if not isinstance(arms, list):
        errors.append("experiment_protocol.arms must be list")
    else:
        names = {str(row.get("name")) for row in arms if isinstance(row, dict)}
        expected_arms = (
            BAYESIAN_PRIOR_PROTOCOL_ARMS
            if bayesian_prior
            else (SOFT_PRIOR_PROTOCOL_ARMS if soft_prior else EXPERIMENT_PROTOCOL_ARMS)
        )
        if names != expected_arms:
            expected = ", ".join(
                ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
                if bayesian_prior
                else (
                    ["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"]
                    if soft_prior
                    else ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
                )
            )
            errors.append(f"experiment_protocol.arms must contain exactly {expected}")
        for index, arm in enumerate(arms):
            if not isinstance(arm, dict):
                errors.append(f"experiment_protocol.arms[{index}] must be object")
                continue
            if not isinstance(arm.get("artifact_contract"), str) or not arm.get("artifact_contract", "").strip():
                errors.append(f"experiment_protocol.arms[{index}].artifact_contract must be non-empty string")
    primary_comparison = payload.get("primary_comparison")
    if not isinstance(primary_comparison, dict):
        errors.append("experiment_protocol.primary_comparison must be object")
    else:
        expected_control = (
            "UNIFORM_PRIOR"
            if bayesian_prior
            else ("EVIDENCE_ONLY" if soft_prior else "FREE_TEXT_BRIEF")
        )
        expected_treatment = (
            "EGAB_PRIOR"
            if bayesian_prior
            else ("SOFT_PRIOR" if soft_prior else "VERIFIED_POLICY_BRIEF")
        )
        if primary_comparison.get("control_arm") != expected_control:
            errors.append(
                f"experiment_protocol.primary_comparison.control_arm must be {expected_control}"
            )
        if primary_comparison.get("treatment_arm") != expected_treatment:
            errors.append(
                f"experiment_protocol.primary_comparison.treatment_arm must be {expected_treatment}"
            )
        rationale = primary_comparison.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            errors.append("experiment_protocol.primary_comparison.rationale must be non-empty string")
    if bayesian_prior:
        comparisons = payload.get("primary_comparisons")
        if not isinstance(comparisons, list):
            errors.append("experiment_protocol.primary_comparisons must be list")
        else:
            pairs = {
                (row.get("control_arm"), row.get("treatment_arm"))
                for row in comparisons
                if isinstance(row, dict)
            }
            expected_pairs = {
                ("EVIDENCE_ONLY", "EGAB_PRIOR"),
                ("UNIFORM_PRIOR", "EGAB_PRIOR"),
            }
            if pairs != expected_pairs:
                errors.append("experiment_protocol.primary_comparisons must contain both Bayesian contrasts")
            for index, comparison in enumerate(comparisons):
                if not isinstance(comparison, dict) or not isinstance(
                    comparison.get("rationale"), str
                ) or not comparison.get("rationale", "").strip():
                    errors.append(
                        f"experiment_protocol.primary_comparisons[{index}].rationale must be non-empty string"
                    )
        snapshot_control = payload.get("evidence_snapshot_control")
        if not isinstance(snapshot_control, dict):
            errors.append("experiment_protocol.evidence_snapshot_control must be object")
        else:
            if snapshot_control.get("required_equal_arms") != [
                "EVIDENCE_ONLY",
                "UNIFORM_PRIOR",
                "EGAB_PRIOR",
            ]:
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.required_equal_arms must be EVIDENCE_ONLY, UNIFORM_PRIOR, EGAB_PRIOR"
                )
            if snapshot_control.get("field") != "evidence_snapshot_sha256":
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.field must be evidence_snapshot_sha256"
                )
            if snapshot_control.get("require_matching_snapshot") is not True:
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.require_matching_snapshot must be true"
                )
    elif soft_prior:
        snapshot_control = payload.get("evidence_snapshot_control")
        if not isinstance(snapshot_control, dict):
            errors.append("experiment_protocol.evidence_snapshot_control must be object")
        else:
            if snapshot_control.get("required_equal_arms") != ["EVIDENCE_ONLY", "SOFT_PRIOR"]:
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.required_equal_arms must be EVIDENCE_ONLY, SOFT_PRIOR"
                )
            if snapshot_control.get("field") != "evidence_snapshot_sha256":
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.field must be evidence_snapshot_sha256"
                )
            if snapshot_control.get("require_matching_snapshot") is not True:
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.require_matching_snapshot must be true"
                )
            purpose = snapshot_control.get("purpose")
            if not isinstance(purpose, str) or not purpose.strip():
                errors.append(
                    "experiment_protocol.evidence_snapshot_control.purpose must be non-empty string"
                )
    else:
        evidence_pool_control = payload.get("evidence_pool_control")
        if not isinstance(evidence_pool_control, dict):
            errors.append("experiment_protocol.evidence_pool_control must be object")
        else:
            if evidence_pool_control.get("source") != "same_retained_evidence_registry":
                errors.append("experiment_protocol.evidence_pool_control.source must be same_retained_evidence_registry")
            if evidence_pool_control.get("free_text_arm") != "FREE_TEXT_BRIEF":
                errors.append("experiment_protocol.evidence_pool_control.free_text_arm must be FREE_TEXT_BRIEF")
            if evidence_pool_control.get("verified_policy_arm") != "VERIFIED_POLICY_BRIEF":
                errors.append("experiment_protocol.evidence_pool_control.verified_policy_arm must be VERIFIED_POLICY_BRIEF")
            if evidence_pool_control.get("require_matching_evidence_fingerprint") is not True:
                errors.append("experiment_protocol.evidence_pool_control.require_matching_evidence_fingerprint must be true")
            purpose = evidence_pool_control.get("purpose")
            if not isinstance(purpose, str) or not purpose.strip():
                errors.append("experiment_protocol.evidence_pool_control.purpose must be non-empty string")
    secondary_comparisons = payload.get("secondary_comparisons")
    if secondary_comparisons is not None and not isinstance(secondary_comparisons, list):
        errors.append("experiment_protocol.secondary_comparisons must be list")
    diagnostic_arms = payload.get("diagnostic_arms")
    diagnostic_names: set[str] = set()
    if diagnostic_arms is not None:
        if not isinstance(diagnostic_arms, list):
            errors.append("experiment_protocol.diagnostic_arms must be list")
        else:
            for index, arm in enumerate(diagnostic_arms):
                if not isinstance(arm, dict):
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}] must be object")
                    continue
                name = str(arm.get("name") or "")
                diagnostic_names.add(name)
                if name not in EXPERIMENT_PROTOCOL_DIAGNOSTIC_ARMS:
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}].name unknown")
                if not isinstance(arm.get("artifact_contract"), str) or not arm.get("artifact_contract", "").strip():
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}].artifact_contract must be non-empty string")
                if arm.get("analysis_role") != "diagnostic_only":
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}].analysis_role must be diagnostic_only")
                must_not_mount = arm.get("must_not_mount")
                if not isinstance(must_not_mount, list) or not all(isinstance(item, str) and item for item in must_not_mount):
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}].must_not_mount must be non-empty string list")
                    must_not_mount_set: set[str] = set()
                else:
                    must_not_mount_set = set(must_not_mount)
                missing_forbidden = sorted(DIAGNOSTIC_FORBIDDEN_MOUNTS.get(name, set()) - must_not_mount_set)
                if missing_forbidden:
                    errors.append(f"experiment_protocol.diagnostic_arms[{index}] {name} must forbid mounts: {', '.join(missing_forbidden)}")
    diagnostic_comparisons = payload.get("diagnostic_comparisons")
    if diagnostic_comparisons is not None:
        if not isinstance(diagnostic_comparisons, list):
            errors.append("experiment_protocol.diagnostic_comparisons must be list")
        else:
            for index, comparison in enumerate(diagnostic_comparisons):
                if not isinstance(comparison, dict):
                    errors.append(f"experiment_protocol.diagnostic_comparisons[{index}] must be object")
                    continue
                control_arm = comparison.get("control_arm")
                if control_arm not in EXPERIMENT_PROTOCOL_DIAGNOSTIC_ARMS:
                    errors.append(f"experiment_protocol.diagnostic_comparisons[{index}].control_arm must be diagnostic arm")
                if diagnostic_names and control_arm not in diagnostic_names:
                    errors.append(f"experiment_protocol.diagnostic_comparisons[{index}].control_arm missing from diagnostic_arms")
                if comparison.get("treatment_arm") != "VERIFIED_POLICY_BRIEF":
                    errors.append(f"experiment_protocol.diagnostic_comparisons[{index}].treatment_arm must be VERIFIED_POLICY_BRIEF")
                purpose = comparison.get("purpose")
                if not isinstance(purpose, str) or not purpose.strip():
                    errors.append(f"experiment_protocol.diagnostic_comparisons[{index}].purpose must be non-empty string")
                claim_scope = comparison.get("claim_scope")
                if claim_scope != "mechanism diagnostic, not primary endpoint superiority":
                    errors.append(
                        f"experiment_protocol.diagnostic_comparisons[{index}].claim_scope must be mechanism diagnostic, not primary endpoint superiority"
                    )
    require_type(errors, "experiment_protocol.matched_factors", payload.get("matched_factors"), dict)
    metric_field = (
        "mechanism_metrics"
        if soft_prior or bayesian_prior
        else "primary_process_metrics"
    )
    for field in [metric_field, "endpoint_metrics", "inclusion_criteria", "exclusion_criteria", "claim_boundaries"]:
        value = payload.get(field)
        if require_type(errors, f"experiment_protocol.{field}", value, list) and not value:
            errors.append(f"experiment_protocol.{field} must not be empty")
    matched = payload.get("matched_factors")
    if isinstance(matched, dict):
        for field in ["agent", "model_backend", "task", "seed_set", "budget", "evaluator", "allowed_edit_surface"]:
            if field not in matched:
                errors.append(f"experiment_protocol.matched_factors missing {field}")
    return str(payload.get("contract_version") or ""), errors


def validate_process_metrics_by_arm(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("process_metrics_by_arm root must be object")
        return None, errors
    if payload.get("contract_version") != PROCESS_METRICS_BY_ARM_VERSION:
        errors.append(f"process_metrics_by_arm contract_version must be {PROCESS_METRICS_BY_ARM_VERSION}")
    source = payload.get("source_route_summary")
    if not isinstance(source, str) or not source.strip():
        errors.append("process_metrics_by_arm.source_route_summary must be non-empty string")
    arms = payload.get("arms")
    if not isinstance(arms, list):
        errors.append("process_metrics_by_arm.arms must be list")
        return str(payload.get("contract_version") or ""), errors
    for index, arm in enumerate(arms):
        if not isinstance(arm, dict):
            errors.append(f"process_metrics_by_arm.arms[{index}] must be object")
            continue
        if not isinstance(arm.get("arm"), str) or not arm.get("arm", "").strip():
            errors.append(f"process_metrics_by_arm.arms[{index}].arm must be non-empty string")
        if not isinstance(arm.get("n_runs"), int):
            errors.append(f"process_metrics_by_arm.arms[{index}].n_runs must be integer")
        if not isinstance(arm.get("seed_bases"), list):
            errors.append(f"process_metrics_by_arm.arms[{index}].seed_bases must be list")
        metrics = arm.get("metrics")
        if not isinstance(metrics, dict):
            errors.append(f"process_metrics_by_arm.arms[{index}].metrics must be object")
            continue
        for metric_name, summary in metrics.items():
            if not isinstance(summary, dict):
                errors.append(f"process_metrics_by_arm.arms[{index}].metrics.{metric_name} must be object")
                continue
            for field in ("n", "mean", "min", "max"):
                if field not in summary:
                    errors.append(f"process_metrics_by_arm.arms[{index}].metrics.{metric_name} missing {field}")
            if "n" in summary and not isinstance(summary.get("n"), int):
                errors.append(f"process_metrics_by_arm.arms[{index}].metrics.{metric_name}.n must be integer")
    return str(payload.get("contract_version") or ""), errors


def validate_endpoint_metrics_by_arm(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("endpoint_metrics_by_arm root must be object")
        return None, errors
    if payload.get("contract_version") != ENDPOINT_METRICS_BY_ARM_VERSION:
        errors.append(f"endpoint_metrics_by_arm contract_version must be {ENDPOINT_METRICS_BY_ARM_VERSION}")
    if payload.get("score_direction") not in {"min", "max"}:
        errors.append("endpoint_metrics_by_arm.score_direction must be min or max")
    source = payload.get("source_valid_run_csv")
    if not isinstance(source, str) or not source.strip():
        errors.append("endpoint_metrics_by_arm.source_valid_run_csv must be non-empty string")
    horizons = payload.get("horizons")
    if not isinstance(horizons, list) or not horizons:
        errors.append("endpoint_metrics_by_arm.horizons must be a non-empty list")
    elif any(not isinstance(item, int) or item <= 0 for item in horizons):
        errors.append("endpoint_metrics_by_arm.horizons must contain positive integers")
    for list_name in ("arms", "runs"):
        if not isinstance(payload.get(list_name), list):
            errors.append(f"endpoint_metrics_by_arm.{list_name} must be list")
    arms = payload.get("arms")
    if isinstance(arms, list):
        for index, arm in enumerate(arms):
            if not isinstance(arm, dict):
                errors.append(f"endpoint_metrics_by_arm.arms[{index}] must be object")
                continue
            if not isinstance(arm.get("arm"), str) or not arm.get("arm", "").strip():
                errors.append(f"endpoint_metrics_by_arm.arms[{index}].arm must be non-empty string")
            if not isinstance(arm.get("n_runs"), int):
                errors.append(f"endpoint_metrics_by_arm.arms[{index}].n_runs must be integer")
            if not isinstance(arm.get("seed_bases"), list):
                errors.append(f"endpoint_metrics_by_arm.arms[{index}].seed_bases must be list")
            metrics = arm.get("metrics")
            if not isinstance(metrics, dict):
                errors.append(f"endpoint_metrics_by_arm.arms[{index}].metrics must be object")
                continue
            for metric_name, summary in metrics.items():
                if not isinstance(summary, dict):
                    errors.append(f"endpoint_metrics_by_arm.arms[{index}].metrics.{metric_name} must be object")
                    continue
                for field in ("n", "mean", "min", "max"):
                    if field not in summary:
                        errors.append(f"endpoint_metrics_by_arm.arms[{index}].metrics.{metric_name} missing {field}")
    return str(payload.get("contract_version") or ""), errors


def validate_matched_arm_comparison(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("matched_arm_comparison root must be object")
        return None, errors
    if payload.get("contract_version") != MATCHED_ARM_COMPARISON_VERSION:
        errors.append(f"matched_arm_comparison contract_version must be {MATCHED_ARM_COMPARISON_VERSION}")
    for field in ("source", "control_arm", "treatment_arm"):
        if not isinstance(payload.get(field), str) or not payload.get(field, "").strip():
            errors.append(f"matched_arm_comparison.{field} must be non-empty string")
    comparisons = payload.get("comparisons")
    if not isinstance(comparisons, list):
        errors.append("matched_arm_comparison.comparisons must be list")
        return str(payload.get("contract_version") or ""), errors
    for index, row in enumerate(comparisons):
        if not isinstance(row, dict):
            errors.append(f"matched_arm_comparison.comparisons[{index}] must be object")
            continue
        for field in ("metric", "control_arm", "treatment_arm", "improvement_direction", "matched_seed_count", "bootstrap_ci95_improvement", "pairs"):
            if field not in row:
                errors.append(f"matched_arm_comparison.comparisons[{index}] missing {field}")
        if row.get("improvement_direction") not in {"lower_is_better", "higher_is_better"}:
            errors.append(f"matched_arm_comparison.comparisons[{index}].improvement_direction invalid")
        if "matched_seed_count" in row and not isinstance(row.get("matched_seed_count"), int):
            errors.append(f"matched_arm_comparison.comparisons[{index}].matched_seed_count must be integer")
        ci = row.get("bootstrap_ci95_improvement")
        if not isinstance(ci, list) or len(ci) != 2:
            errors.append(f"matched_arm_comparison.comparisons[{index}].bootstrap_ci95_improvement must have two values")
        if "pairs" in row and not isinstance(row.get("pairs"), list):
            errors.append(f"matched_arm_comparison.comparisons[{index}].pairs must be list")
    return str(payload.get("contract_version") or ""), errors


def validate_experiment_report(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        errors.append("experiment_report root must be object")
        return None, errors
    if payload.get("contract_version") != EXPERIMENT_REPORT_VERSION:
        errors.append(f"experiment_report contract_version must be {EXPERIMENT_REPORT_VERSION}")
    for field in (
        "experiment_name",
        "objective",
        "artifacts",
        "primary_comparison",
        "evidence_pool_control",
        "claim_boundaries",
        "claim_status",
        "endpoint_comparisons",
    ):
        if field not in payload:
            errors.append(f"experiment_report missing {field}")
    if "artifacts" in payload and not isinstance(payload.get("artifacts"), dict):
        errors.append("experiment_report.artifacts must be object")
    primary_comparison = payload.get("primary_comparison")
    if "primary_comparison" in payload and not isinstance(primary_comparison, dict):
        errors.append("experiment_report.primary_comparison must be object")
    elif isinstance(primary_comparison, dict):
        if primary_comparison.get("control_arm") != "FREE_TEXT_BRIEF":
            errors.append("experiment_report.primary_comparison.control_arm must be FREE_TEXT_BRIEF")
        if primary_comparison.get("treatment_arm") != "VERIFIED_POLICY_BRIEF":
            errors.append("experiment_report.primary_comparison.treatment_arm must be VERIFIED_POLICY_BRIEF")
        rationale = primary_comparison.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            errors.append("experiment_report.primary_comparison.rationale must be non-empty string")
    evidence_pool_control = payload.get("evidence_pool_control")
    if "evidence_pool_control" in payload and not isinstance(evidence_pool_control, dict):
        errors.append("experiment_report.evidence_pool_control must be object")
    elif isinstance(evidence_pool_control, dict):
        if evidence_pool_control.get("source") != "same_retained_evidence_registry":
            errors.append("experiment_report.evidence_pool_control.source must be same_retained_evidence_registry")
        if evidence_pool_control.get("free_text_arm") != "FREE_TEXT_BRIEF":
            errors.append("experiment_report.evidence_pool_control.free_text_arm must be FREE_TEXT_BRIEF")
        if evidence_pool_control.get("verified_policy_arm") != "VERIFIED_POLICY_BRIEF":
            errors.append("experiment_report.evidence_pool_control.verified_policy_arm must be VERIFIED_POLICY_BRIEF")
        if evidence_pool_control.get("require_matching_evidence_fingerprint") is not True:
            errors.append("experiment_report.evidence_pool_control.require_matching_evidence_fingerprint must be true")
        purpose = evidence_pool_control.get("purpose")
        if not isinstance(purpose, str) or not purpose.strip():
            errors.append("experiment_report.evidence_pool_control.purpose must be non-empty string")
    if "claim_boundaries" in payload:
        boundaries = payload.get("claim_boundaries")
        if not isinstance(boundaries, list):
            errors.append("experiment_report.claim_boundaries must be list")
        elif not boundaries:
            errors.append("experiment_report.claim_boundaries must not be empty")
    if "claim_status" in payload and not isinstance(payload.get("claim_status"), dict):
        errors.append("experiment_report.claim_status must be object")
    elif isinstance(payload.get("claim_status"), dict):
        claim_status = payload["claim_status"]
        if claim_status.get("proxy_review_not_human_validation") is not True:
            errors.append("experiment_report.claim_status.proxy_review_not_human_validation must be true")
        if "diagnostic_endpoint_claim_allowed" in claim_status and claim_status.get("diagnostic_endpoint_claim_allowed") is not False:
            errors.append("experiment_report.claim_status.diagnostic_endpoint_claim_allowed must be false")
    diagnostic_arms = payload.get("diagnostic_arms")
    diagnostic_names: set[str] = set()
    if diagnostic_arms is not None:
        if not isinstance(diagnostic_arms, list):
            errors.append("experiment_report.diagnostic_arms must be list")
        else:
            for index, arm in enumerate(diagnostic_arms):
                if not isinstance(arm, dict):
                    errors.append(f"experiment_report.diagnostic_arms[{index}] must be object")
                    continue
                name = str(arm.get("name") or "")
                diagnostic_names.add(name)
                if name not in EXPERIMENT_PROTOCOL_DIAGNOSTIC_ARMS:
                    errors.append(f"experiment_report.diagnostic_arms[{index}].name unknown")
                if arm.get("analysis_role") != "diagnostic_only":
                    errors.append(f"experiment_report.diagnostic_arms[{index}].analysis_role must be diagnostic_only")
                must_not_mount = arm.get("must_not_mount")
                if not isinstance(must_not_mount, list) or not all(isinstance(item, str) and item for item in must_not_mount):
                    errors.append(f"experiment_report.diagnostic_arms[{index}].must_not_mount must be non-empty string list")
                    must_not_mount_set: set[str] = set()
                else:
                    must_not_mount_set = set(must_not_mount)
                missing_forbidden = sorted(DIAGNOSTIC_FORBIDDEN_MOUNTS.get(name, set()) - must_not_mount_set)
                if missing_forbidden:
                    errors.append(f"experiment_report.diagnostic_arms[{index}] {name} must forbid mounts: {', '.join(missing_forbidden)}")
    diagnostic_comparisons = payload.get("diagnostic_comparisons")
    if diagnostic_comparisons is not None:
        if not isinstance(diagnostic_comparisons, list):
            errors.append("experiment_report.diagnostic_comparisons must be list")
        else:
            for index, comparison in enumerate(diagnostic_comparisons):
                if not isinstance(comparison, dict):
                    errors.append(f"experiment_report.diagnostic_comparisons[{index}] must be object")
                    continue
                control_arm = comparison.get("control_arm")
                if control_arm not in EXPERIMENT_PROTOCOL_DIAGNOSTIC_ARMS:
                    errors.append(f"experiment_report.diagnostic_comparisons[{index}].control_arm must be diagnostic arm")
                if diagnostic_names and control_arm not in diagnostic_names:
                    errors.append(f"experiment_report.diagnostic_comparisons[{index}].control_arm missing from diagnostic_arms")
                if comparison.get("treatment_arm") != "VERIFIED_POLICY_BRIEF":
                    errors.append(f"experiment_report.diagnostic_comparisons[{index}].treatment_arm must be VERIFIED_POLICY_BRIEF")
                purpose = comparison.get("purpose")
                if not isinstance(purpose, str) or not purpose.strip():
                    errors.append(f"experiment_report.diagnostic_comparisons[{index}].purpose must be non-empty string")
                if comparison.get("claim_scope") != "mechanism diagnostic, not primary endpoint superiority":
                    errors.append(
                        f"experiment_report.diagnostic_comparisons[{index}].claim_scope must be mechanism diagnostic, not primary endpoint superiority"
                    )
    for list_name in ("endpoint_comparisons", "process_comparisons"):
        if list_name not in payload:
            continue
        comparisons = payload.get(list_name)
        if not isinstance(comparisons, list):
            errors.append(f"experiment_report.{list_name} must be list")
            continue
        for index, row in enumerate(comparisons):
            if not isinstance(row, dict):
                errors.append(f"experiment_report.{list_name}[{index}] must be object")
                continue
            missing = sorted(EXPERIMENT_REPORT_COMPARISON_REQUIRED - set(row))
            if missing:
                errors.append(f"experiment_report.{list_name}[{index}] missing {', '.join(missing)}")
            if row.get("improvement_direction") not in {"lower_is_better", "higher_is_better"}:
                errors.append(f"experiment_report.{list_name}[{index}].improvement_direction invalid")
            if "matched_seed_count" in row and not isinstance(row.get("matched_seed_count"), int):
                errors.append(f"experiment_report.{list_name}[{index}].matched_seed_count must be integer")
            ci = row.get("bootstrap_ci95_improvement")
            if "bootstrap_ci95_improvement" in row and (not isinstance(ci, list) or len(ci) != 2):
                errors.append(f"experiment_report.{list_name}[{index}].bootstrap_ci95_improvement must have two values")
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
    if args.process_metrics_by_arm:
        version, artifact_errors = validate_process_metrics_by_arm(args.process_metrics_by_arm)
        errors.extend(artifact_errors)
        if version:
            validated["process_metrics_by_arm"] = version
    if args.endpoint_metrics_by_arm:
        version, artifact_errors = validate_endpoint_metrics_by_arm(args.endpoint_metrics_by_arm)
        errors.extend(artifact_errors)
        if version:
            validated["endpoint_metrics_by_arm"] = version
    if args.matched_arm_comparison:
        version, artifact_errors = validate_matched_arm_comparison(args.matched_arm_comparison)
        errors.extend(artifact_errors)
        if version:
            validated["matched_arm_comparison"] = version
    if args.experiment_report:
        version, artifact_errors = validate_experiment_report(args.experiment_report)
        errors.extend(artifact_errors)
        if version:
            validated["experiment_report"] = version
    prior_use_trace = getattr(args, "prior_use_trace", None)
    if prior_use_trace:
        version, artifact_errors = validate_prior_use_trace_artifact(prior_use_trace)
        errors.extend(artifact_errors)
        if version:
            validated["prior_use_trace"] = version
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
    parser.add_argument("--process-metrics-by-arm", type=Path)
    parser.add_argument("--endpoint-metrics-by-arm", type=Path)
    parser.add_argument("--matched-arm-comparison", type=Path)
    parser.add_argument("--experiment-report", type=Path)
    parser.add_argument("--prior-use-trace", type=Path)
    args = parser.parse_args()
    result = validate(args)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
