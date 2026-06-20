#!/usr/bin/env python3
"""Validate EGAB versioned artifact contracts."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


POLICY_IR_VERSION = "egab.policy_ir.v1"
EVIDENCE_MECHANISM_CARD_VERSION = "egab.evidence_mechanism_card.v1"
ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION = "egab.route_evidence_mechanism_binding.v1"
ROUTE_EXECUTION_CONTRACT_VERSION = "egab.route_execution_contract.v1"
METRIC_PRIORITY_POLICY_VERSION = "egab.metric_priority_policy.v1"
TRAJECTORY_CONTROL_VERSION = "egab.trajectory_control.v1"
ROUTE_TRAJECTORY_VERSION = "egab.route_trajectory.v1"
VALID_RUN_VERSION = "egab.valid_run_curation.v1"
FAILURE_DIAGNOSIS_VERSION = "egab.failure_diagnosis.v1"
EXPERIMENT_PROTOCOL_VERSION = "egab.experiment_protocol.v1"
PROCESS_METRICS_BY_ARM_VERSION = "egab.process_metrics_by_arm.v1"
ENDPOINT_METRICS_BY_ARM_VERSION = "egab.endpoint_metrics_by_arm.v1"
MATCHED_ARM_COMPARISON_VERSION = "egab.matched_arm_comparison.v1"
EXPERIMENT_REPORT_VERSION = "egab.experiment_report.v1"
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
EXECUTION_MODES = {
    "artifact_backed_experiment",
    "external_solver_or_algorithm",
    "model_backed_reasoning",
    "programmatic_validation",
    "retrieval_or_data_build",
    "training_or_finetuning",
}

POLICY_REQUIRED = {
    "contract_version",
    "task",
    "evidence_cards",
    "evidence_mechanism_cards",
    "route_evidence_mechanism_bindings",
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


def require_type(errors: list[str], path: str, value: Any, expected_type: type | tuple[type, ...]) -> bool:
    if not isinstance(value, expected_type):
        if isinstance(expected_type, tuple):
            type_name = "|".join(item.__name__ for item in expected_type)
        else:
            type_name = expected_type.__name__
        errors.append(f"{path} must be {type_name}")
        return False
    return True


def normalize_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def route_cluster_has_transferable_mechanism(cluster: dict[str, Any]) -> bool:
    mechanisms = [item for item in normalize_strings(cluster.get("mechanisms")) if item != "task_specific_mechanism"]
    if not mechanisms:
        return False
    evidence_rows = cluster.get("mechanism_evidence")
    if not isinstance(evidence_rows, list) or not evidence_rows:
        return False
    for row in evidence_rows:
        if not isinstance(row, dict):
            continue
        mechanism = str(row.get("mechanism") or "").strip()
        if mechanism == "task_specific_mechanism":
            continue
        if mechanism and mechanism not in mechanisms:
            continue
        evidence = row.get("evidence")
        if row.get("support_level") in {"explicit_route_family_spec", "reviewed_memo_and_task_context"}:
            return True
        if isinstance(evidence, list) and bool(evidence):
            return True
    return False


def validate_evidence_mechanism_cards(payload: dict[str, Any], errors: list[str]) -> None:
    cards = payload.get("evidence_mechanism_cards")
    require_type(errors, "policy_ir.evidence_mechanism_cards", cards, list)
    if not isinstance(cards, list):
        return
    selected_ids = {
        str(card.get("evidence_id") or "").strip()
        for card in payload.get("evidence_cards", [])
        if isinstance(card, dict) and str(card.get("evidence_id") or "").strip()
    } if isinstance(payload.get("evidence_cards"), list) else set()
    mechanism_ids: set[str] = set()
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] must be object")
            continue
        evidence_id = str(card.get("evidence_id") or "").strip()
        if not evidence_id:
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing evidence_id")
        else:
            mechanism_ids.add(evidence_id)
        if card.get("contract_version") != EVIDENCE_MECHANISM_CARD_VERSION:
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] contract_version must be {EVIDENCE_MECHANISM_CARD_VERSION}")
        if not normalize_strings(card.get("mechanisms")):
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing mechanisms")
        mechanism_evidence = card.get("mechanism_evidence")
        if not isinstance(mechanism_evidence, list) or not mechanism_evidence:
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing mechanism_evidence")
        if not normalize_strings(card.get("applicability_conditions")):
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing applicability_conditions")
        for field in ["metric_hypothesis", "edit_surface_hint", "claim_boundary"]:
            if not str(card.get(field) or "").strip():
                errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing {field}")
        if not normalize_strings(card.get("failure_conditions")):
            errors.append(f"policy_ir.evidence_mechanism_cards[{index}] missing failure_conditions")
    missing = sorted(selected_ids - mechanism_ids)
    if missing:
        errors.append(f"policy_ir evidence_cards missing evidence_mechanism_cards: {', '.join(missing)}")


def validate_route_evidence_mechanism_bindings(payload: dict[str, Any], errors: list[str]) -> None:
    bindings = payload.get("route_evidence_mechanism_bindings")
    require_type(errors, "policy_ir.route_evidence_mechanism_bindings", bindings, list)
    if not isinstance(bindings, list):
        return
    route_clusters = payload.get("route_clusters") if isinstance(payload.get("route_clusters"), list) else []
    by_route_id = {str(binding.get("route_id") or ""): binding for binding in bindings if isinstance(binding, dict)}
    by_family = {str(binding.get("family") or ""): binding for binding in bindings if isinstance(binding, dict)}
    for index, binding in enumerate(bindings):
        if not isinstance(binding, dict):
            errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}] must be object")
            continue
        if binding.get("contract_version") != ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION:
            errors.append(
                f"policy_ir.route_evidence_mechanism_bindings[{index}] contract_version must be {ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION}"
            )
        if binding.get("status") != "ok":
            errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}] status must be ok")
        if not normalize_strings(binding.get("linked_mechanisms")):
            errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}] missing linked_mechanisms")
        links = binding.get("evidence_links")
        if not isinstance(links, list) or not links:
            errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}] missing evidence_links")
            continue
        for link_index, link in enumerate(links):
            if not isinstance(link, dict):
                errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] must be object")
                continue
            if link.get("status") != "linked":
                errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] status must be linked")
            if not str(link.get("evidence_id") or "").strip():
                errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] missing evidence_id")
            if not normalize_strings(link.get("mechanisms")):
                errors.append(f"policy_ir.route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] missing mechanisms")
    for route_index, cluster in enumerate(route_clusters):
        if not isinstance(cluster, dict):
            continue
        route_id = str(cluster.get("route_id") or f"{cluster.get('family', 'unknown')}_{route_index}")
        family = str(cluster.get("family") or "")
        binding = by_route_id.get(route_id) or by_family.get(family)
        if not binding:
            errors.append(f"policy_ir.route_clusters[{route_index}] missing route_evidence_mechanism_binding")
            continue
        evidence_ids = set(normalize_strings(cluster.get("supporting_evidence_ids")))
        bound_ids = set(normalize_strings(binding.get("supporting_evidence_ids")))
        if evidence_ids - bound_ids:
            errors.append(f"policy_ir.route_clusters[{route_index}] binding missing evidence ids: {', '.join(sorted(evidence_ids - bound_ids))}")


def validate_route_execution_contract(cluster: dict[str, Any], index: int, errors: list[str]) -> None:
    contract = cluster.get("execution_contract")
    if not isinstance(contract, dict):
        errors.append(f"policy_ir.route_clusters[{index}] missing execution_contract")
        return
    if contract.get("contract_version") != ROUTE_EXECUTION_CONTRACT_VERSION:
        errors.append(
            f"policy_ir.route_clusters[{index}].execution_contract.contract_version must be {ROUTE_EXECUTION_CONTRACT_VERSION}"
        )
    mode = str(contract.get("required_execution_mode") or "").strip()
    if mode not in EXECUTION_MODES:
        errors.append(
            f"policy_ir.route_clusters[{index}].execution_contract.required_execution_mode must be one of {', '.join(sorted(EXECUTION_MODES))}"
        )
    artifacts = contract.get("required_artifacts")
    if not isinstance(artifacts, list) or not normalize_strings(artifacts):
        errors.append(f"policy_ir.route_clusters[{index}].execution_contract.required_artifacts must be a non-empty list")
    downgrade = contract.get("downgrade_policy")
    if not isinstance(downgrade, dict):
        errors.append(f"policy_ir.route_clusters[{index}].execution_contract.downgrade_policy must be object")
    else:
        if downgrade.get("allowed_without_review") is not False:
            errors.append(
                f"policy_ir.route_clusters[{index}].execution_contract.downgrade_policy.allowed_without_review must be false"
            )
        if downgrade.get("requires_new_route_label") is not True:
            errors.append(
                f"policy_ir.route_clusters[{index}].execution_contract.downgrade_policy.requires_new_route_label must be true"
            )
        fields = downgrade.get("required_record_fields")
        if not isinstance(fields, list) or len(normalize_strings(fields)) < 3:
            errors.append(
                f"policy_ir.route_clusters[{index}].execution_contract.downgrade_policy.required_record_fields must list audit fields"
            )
    if not normalize_strings(contract.get("forbidden_shortcuts")):
        errors.append(f"policy_ir.route_clusters[{index}].execution_contract.forbidden_shortcuts must be non-empty")
    if mode == "model_backed_reasoning":
        shortcut_text = " ".join(normalize_strings(contract.get("forbidden_shortcuts"))).lower()
        artifact_text = " ".join(normalize_strings(artifacts)).lower() if isinstance(artifacts, list) else ""
        if not any(term in artifact_text for term in ["raw_model", "model_config", "parse_report"]):
            errors.append(
                f"policy_ir.route_clusters[{index}].execution_contract model_backed_reasoning must require raw model/config/parse artifacts"
            )
        if not any(term in shortcut_text for term in ["heuristic", "keyword", "regex", "deterministic"]):
            errors.append(
                f"policy_ir.route_clusters[{index}].execution_contract model_backed_reasoning must forbid silent heuristic downgrade"
            )


def validate_metric_priority_policy(payload: dict[str, Any], errors: list[str]) -> None:
    diagnostic = payload.get("diagnostic_prior")
    if not isinstance(diagnostic, dict) or "metric_priority_policy" not in diagnostic:
        return
    policy = diagnostic.get("metric_priority_policy")
    if not isinstance(policy, dict):
        errors.append("policy_ir.diagnostic_prior.metric_priority_policy must be object")
        return
    if policy.get("contract_version") != METRIC_PRIORITY_POLICY_VERSION:
        errors.append(
            f"policy_ir.diagnostic_prior.metric_priority_policy.contract_version must be {METRIC_PRIORITY_POLICY_VERSION}"
        )
    for field in ("primary_metric", "metric_direction", "auxiliary_metric_policy"):
        if not isinstance(policy.get(field), str) or not policy.get(field, "").strip():
            errors.append(f"policy_ir.diagnostic_prior.metric_priority_policy.{field} must be non-empty string")
    for field in ("conflict_resolution_rules", "required_feedback_fields", "linked_failure_mode_ids"):
        values = policy.get(field)
        if not isinstance(values, list) or not normalize_strings(values):
            errors.append(f"policy_ir.diagnostic_prior.metric_priority_policy.{field} must be non-empty list")


def validate_trajectory_control(payload: dict[str, Any], errors: list[str]) -> None:
    diagnostic = payload.get("diagnostic_prior")
    if not isinstance(diagnostic, dict) or "trajectory_control" not in diagnostic:
        return
    policy = diagnostic.get("trajectory_control")
    if not isinstance(policy, dict):
        errors.append("policy_ir.diagnostic_prior.trajectory_control must be object")
        return
    if policy.get("contract_version") != TRAJECTORY_CONTROL_VERSION:
        errors.append(
            f"policy_ir.diagnostic_prior.trajectory_control.contract_version must be {TRAJECTORY_CONTROL_VERSION}"
        )
    if policy.get("free_route_requires_label") is not True:
        errors.append("policy_ir.diagnostic_prior.trajectory_control.free_route_requires_label must be true")
    for field in ("required_round_record_fields", "adherence_checks", "drift_conditions", "correction_actions", "linked_failure_mode_ids"):
        values = policy.get(field)
        if not isinstance(values, list) or not normalize_strings(values):
            errors.append(f"policy_ir.diagnostic_prior.trajectory_control.{field} must be non-empty list")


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
    validate_evidence_mechanism_cards(payload, errors)
    validate_route_evidence_mechanism_bindings(payload, errors)
    require_type(errors, "policy_ir.route_clusters", payload.get("route_clusters"), list)
    require_type(errors, "policy_ir.review_actions", payload.get("review_actions"), dict)
    require_type(errors, "policy_ir.route_taxonomy", payload.get("route_taxonomy"), dict)
    require_type(errors, "policy_ir.pivot_rules", payload.get("pivot_rules"), list)
    require_type(errors, "policy_ir.avoid_list", payload.get("avoid_list"), list)
    require_type(errors, "policy_ir.claim_boundaries", payload.get("claim_boundaries"), list)
    require_type(errors, "policy_ir.abstention", payload.get("abstention"), dict)
    validate_metric_priority_policy(payload, errors)
    validate_trajectory_control(payload, errors)
    if isinstance(payload.get("claim_boundaries"), list) and not payload["claim_boundaries"]:
        errors.append("policy_ir.claim_boundaries must not be empty")
    if isinstance(payload.get("abstention"), dict) and "no_strong_route_available" not in payload["abstention"]:
        errors.append("policy_ir.abstention missing no_strong_route_available")
    route_clusters = payload.get("route_clusters") if isinstance(payload.get("route_clusters"), list) else []
    abstention = payload.get("abstention") if isinstance(payload.get("abstention"), dict) else {}
    no_strong_route = bool(abstention.get("no_strong_route_available"))
    if no_strong_route and route_clusters:
        errors.append("policy_ir abstains but route_clusters is non-empty")
    if not no_strong_route and isinstance(payload.get("route_clusters"), list) and not route_clusters:
        errors.append("policy_ir does not abstain but route_clusters is empty")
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
        for index, cluster in enumerate(route_clusters):
            if not isinstance(cluster, dict):
                errors.append(f"policy_ir.route_clusters[{index}] must be object")
                continue
            if "supporting_evidence_ids" not in cluster:
                errors.append(f"policy_ir.route_clusters[{index}] missing supporting_evidence_ids")
            elif not isinstance(cluster.get("supporting_evidence_ids"), list):
                errors.append(f"policy_ir.route_clusters[{index}].supporting_evidence_ids must be list")
            if "mechanisms" not in cluster:
                errors.append(f"policy_ir.route_clusters[{index}] missing mechanisms")
            elif not isinstance(cluster.get("mechanisms"), list):
                errors.append(f"policy_ir.route_clusters[{index}].mechanisms must be list")
            if "mechanism_evidence" not in cluster:
                errors.append(f"policy_ir.route_clusters[{index}] missing mechanism_evidence")
            elif not isinstance(cluster.get("mechanism_evidence"), list):
                errors.append(f"policy_ir.route_clusters[{index}].mechanism_evidence must be list")
            if isinstance(cluster.get("mechanisms"), list) and isinstance(cluster.get("mechanism_evidence"), list):
                if not route_cluster_has_transferable_mechanism(cluster):
                    errors.append(f"policy_ir.route_clusters[{index}] lacks transferable mechanism evidence")
            validate_route_execution_contract(cluster, index, errors)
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
    primary_comparison = payload.get("primary_comparison")
    if not isinstance(primary_comparison, dict):
        errors.append("experiment_protocol.primary_comparison must be object")
    else:
        if primary_comparison.get("control_arm") != "FREE_TEXT_BRIEF":
            errors.append("experiment_protocol.primary_comparison.control_arm must be FREE_TEXT_BRIEF")
        if primary_comparison.get("treatment_arm") != "VERIFIED_POLICY_BRIEF":
            errors.append("experiment_protocol.primary_comparison.treatment_arm must be VERIFIED_POLICY_BRIEF")
        rationale = primary_comparison.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            errors.append("experiment_protocol.primary_comparison.rationale must be non-empty string")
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
    args = parser.parse_args()
    result = validate(args)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
