#!/usr/bin/env python3
"""Score whether task_profile.json is complete and consistent with policy_ir."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


QUALITY_VERSION = "egab.task_profile_quality.v1"
TASK_PROFILE_VERSION = "egab.task_profile.v1"
TASK_CONTRACT_VERSION = "egab.task_contract.v1"
MECHANISM_AUDIT_VERSION = "egab.mechanism_audit.v1"
EVIDENCE_MECHANISM_CARD_VERSION = "egab.evidence_mechanism_card.v1"
ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION = "egab.route_evidence_mechanism_binding.v1"
POLICY_EVIDENCE_TYPES = {"support", "contradiction", "limitation", "implementation"}
KNOWN_EXECUTION_MODES = {
    "lm_training",
    "prompt_or_inference",
    "supervised_modeling",
    "program_or_script_patch",
    "task_specific_dynamic",
}
KNOWN_DOMAIN_PACKS = {"lm_static_pack", "dynamic_task_derived"}
DYNAMIC_EXECUTION_MODES = {
    "prompt_or_inference",
    "supervised_modeling",
    "program_or_script_patch",
    "task_specific_dynamic",
}
MANDATORY_CHECKS = {
    "profile_present",
    "contract_version",
    "execution_mode_known",
    "domain_pack_known",
    "domain_pack_consistent",
    "policy_profile_consistent",
    "route_taxonomy_consistent",
    "field_sources_present",
    "task_contract_present",
    "task_contract_version",
    "task_contract_consistent",
    "task_contract_status_ok_for_verified_policy",
    "task_contract_valid_run_rules_present",
    "repair_artifact_consistent",
    "repair_status_ok_for_verified_policy",
    "mechanism_audit_present",
    "mechanism_audit_contract_version",
    "mechanism_audit_covers_routes",
    "mechanism_canonical_route_coverage_ok",
    "selected_routes_have_transferable_mechanisms",
    "evidence_mechanism_cards_present",
    "evidence_mechanism_cards_contract_version",
    "evidence_mechanism_cards_consistent",
    "selected_evidence_have_mechanism_cards",
    "evidence_mechanism_cards_have_actionable_fields",
    "route_evidence_mechanism_bindings_present",
    "route_evidence_mechanism_bindings_contract_version",
    "route_evidence_mechanism_bindings_consistent",
    "route_evidence_mechanism_bindings_cover_routes",
    "route_evidence_mechanism_binding_quality_ok",
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.85)
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    return parser.parse_args(argv)


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def normalize_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def policy_task_profile(policy_ir: Any) -> dict[str, Any]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_profile"), dict):
        return policy_ir["task_profile"]
    return {}


def route_taxonomy(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    taxonomy = policy_ir.get("route_taxonomy")
    if isinstance(taxonomy, dict):
        return taxonomy
    coverage = policy_ir.get("coverage")
    if isinstance(coverage, dict) and isinstance(coverage.get("route_taxonomy"), dict):
        return coverage["route_taxonomy"]
    return {}


def policy_task_context_repair(policy_ir: Any) -> dict[str, Any]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_context_repair"), dict):
        return policy_ir["task_context_repair"]
    return {}


def policy_task_contract(policy_ir: Any) -> dict[str, Any]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_contract"), dict):
        return policy_ir["task_contract"]
    return {}


def route_clusters(policy_ir: Any) -> list[dict[str, Any]]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("route_clusters"), list):
        return [row for row in policy_ir["route_clusters"] if isinstance(row, dict)]
    return []


def selected_evidence_cards(policy_ir: Any) -> list[dict[str, Any]]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("evidence_cards"), list):
        return [row for row in policy_ir["evidence_cards"] if isinstance(row, dict)]
    return []


def policy_mechanism_audit(policy_ir: Any, task_root: Path) -> dict[str, Any]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("mechanism_audit"), dict):
        return policy_ir["mechanism_audit"]
    payload = read_json(task_root / "mechanism_audit.json")
    return payload if isinstance(payload, dict) else {}


def evidence_mechanism_cards(policy_ir: Any, task_root: Path) -> list[dict[str, Any]]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("evidence_mechanism_cards"), list):
        return [row for row in policy_ir["evidence_mechanism_cards"] if isinstance(row, dict)]
    payload = read_json(task_root / "evidence_mechanism_cards.json")
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    return []


def evidence_mechanism_cards_consistent(policy_ir: Any, task_root: Path) -> bool:
    if not isinstance(policy_ir, dict):
        return False
    policy_cards = policy_ir.get("evidence_mechanism_cards")
    file_cards = read_json(task_root / "evidence_mechanism_cards.json")
    return isinstance(policy_cards, list) and isinstance(file_cards, list) and policy_cards == file_cards


def route_evidence_mechanism_bindings(policy_ir: Any, task_root: Path) -> list[dict[str, Any]]:
    if isinstance(policy_ir, dict) and isinstance(policy_ir.get("route_evidence_mechanism_bindings"), list):
        return [row for row in policy_ir["route_evidence_mechanism_bindings"] if isinstance(row, dict)]
    payload = read_json(task_root / "route_evidence_mechanism_bindings.json")
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    return []


def route_evidence_mechanism_bindings_consistent(policy_ir: Any, task_root: Path) -> bool:
    if not isinstance(policy_ir, dict):
        return False
    policy_bindings = policy_ir.get("route_evidence_mechanism_bindings")
    file_bindings = read_json(task_root / "route_evidence_mechanism_bindings.json")
    return isinstance(policy_bindings, list) and isinstance(file_bindings, list) and policy_bindings == file_bindings


def mechanism_audit_family_index(mechanism_audit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = mechanism_audit.get("families")
    if not isinstance(rows, list):
        return {}
    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, dict) and str(row.get("family") or "").strip():
            index[str(row["family"])] = row
    return index


def mechanism_audit_covers_routes(mechanism_audit: dict[str, Any], clusters: list[dict[str, Any]]) -> bool:
    if not clusters:
        return bool(mechanism_audit)
    family_index = mechanism_audit_family_index(mechanism_audit)
    return bool(family_index) and all(str(row.get("family") or "") in family_index for row in clusters)


def mechanism_evidence_sources_present(mechanism_audit: dict[str, Any], clusters: list[dict[str, Any]]) -> bool:
    family_index = mechanism_audit_family_index(mechanism_audit)
    if not clusters:
        return bool(mechanism_audit)
    for cluster in clusters:
        family = str(cluster.get("family") or "")
        entry = family_index.get(family)
        if not entry:
            return False
        evidence_rows = entry.get("evidence")
        if not isinstance(evidence_rows, list) or not evidence_rows:
            return False
        route_has_support = False
        for row in evidence_rows:
            if not isinstance(row, dict):
                continue
            mechanism = str(row.get("mechanism") or "")
            if mechanism == "task_specific_mechanism":
                continue
            support = str(row.get("support_level") or "")
            evidence = row.get("evidence")
            if support == "explicit_route_family_spec" or (isinstance(evidence, list) and bool(evidence)):
                route_has_support = True
                break
        if not route_has_support:
            return False
    return True


def mechanism_canonical_route_coverage_ok(mechanism_audit: dict[str, Any], clusters: list[dict[str, Any]]) -> bool:
    if not mechanism_audit:
        return False
    if not clusters:
        return True
    canonical_coverage = mechanism_audit.get("canonical_coverage")
    task_specific_ratio = mechanism_audit.get("task_specific_ratio")
    try:
        return float(canonical_coverage) >= 0.75 and float(task_specific_ratio) <= 0.25
    except (TypeError, ValueError):
        return False


def selected_routes_have_transferable_mechanisms(mechanism_audit: dict[str, Any], clusters: list[dict[str, Any]]) -> bool:
    if not clusters:
        return True
    family_index = mechanism_audit_family_index(mechanism_audit)
    for cluster in clusters:
        family = str(cluster.get("family") or "")
        audit_entry = family_index.get(family, {})
        mechanisms = normalize_strings(cluster.get("mechanisms")) or normalize_strings(audit_entry.get("mechanisms"))
        transferable = [item for item in mechanisms if item != "task_specific_mechanism"]
        if not transferable:
            return False
        mechanism_evidence = cluster.get("mechanism_evidence")
        if isinstance(mechanism_evidence, list) and mechanism_evidence:
            continue
        audit_evidence = audit_entry.get("evidence")
        if not isinstance(audit_evidence, list):
            return False
        has_transferable_evidence = False
        for row in audit_evidence:
            if not isinstance(row, dict):
                continue
            if str(row.get("mechanism") or "") == "task_specific_mechanism":
                continue
            evidence = row.get("evidence")
            if row.get("support_level") == "explicit_route_family_spec" or (isinstance(evidence, list) and bool(evidence)):
                has_transferable_evidence = True
                break
        if not has_transferable_evidence:
            return False
    return True


def selected_evidence_have_mechanism_cards(cards: list[dict[str, Any]], selected_cards: list[dict[str, Any]]) -> bool:
    if not selected_cards:
        return True
    card_index = {str(card.get("evidence_id") or ""): card for card in cards if str(card.get("evidence_id") or "").strip()}
    for selected in selected_cards:
        evidence_id = str(selected.get("evidence_id") or "")
        if not evidence_id or evidence_id not in card_index:
            return False
        card = card_index[evidence_id]
        mechanisms = normalize_strings(card.get("mechanisms"))
        mechanism_evidence = card.get("mechanism_evidence")
        if not mechanisms or not isinstance(mechanism_evidence, list) or not mechanism_evidence:
            return False
        if mechanisms == ["task_specific_mechanism"]:
            failure_text = " ".join(normalize_strings(card.get("failure_conditions"))).lower()
            if "review" not in failure_text and "stronger evidence" not in failure_text:
                return False
    return True


def evidence_mechanism_cards_have_actionable_fields(cards: list[dict[str, Any]]) -> bool:
    if not cards:
        return False
    for card in cards:
        if card.get("contract_version") != EVIDENCE_MECHANISM_CARD_VERSION:
            return False
        if str(card.get("evidence_type") or "") not in POLICY_EVIDENCE_TYPES:
            return False
        if not str(card.get("evidence_id") or "").strip():
            return False
        if not normalize_strings(card.get("mechanisms")):
            return False
        if not isinstance(card.get("mechanism_evidence"), list) or not card["mechanism_evidence"]:
            return False
        if not normalize_strings(card.get("applicability_conditions")):
            return False
        if not str(card.get("metric_hypothesis") or "").strip():
            return False
        if not str(card.get("edit_surface_hint") or "").strip():
            return False
        if not normalize_strings(card.get("failure_conditions")):
            return False
        if not str(card.get("claim_boundary") or "").strip():
            return False
    return True


def route_evidence_mechanism_bindings_cover_routes(bindings: list[dict[str, Any]], clusters: list[dict[str, Any]]) -> bool:
    if not clusters:
        return True
    by_route_id = {str(binding.get("route_id") or ""): binding for binding in bindings if str(binding.get("route_id") or "").strip()}
    by_family = {str(binding.get("family") or ""): binding for binding in bindings if str(binding.get("family") or "").strip()}
    for index, cluster in enumerate(clusters):
        route_id = str(cluster.get("route_id") or f"{cluster.get('family', 'unknown')}_{index}")
        family = str(cluster.get("family") or "")
        binding = by_route_id.get(route_id) or by_family.get(family)
        if not binding:
            return False
        if binding.get("contract_version") != ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION:
            return False
        if binding.get("status") != "ok":
            return False
        evidence_ids = normalize_strings(cluster.get("supporting_evidence_ids"))
        bound_ids = normalize_strings(binding.get("supporting_evidence_ids"))
        if set(evidence_ids) - set(bound_ids):
            return False
        links = binding.get("evidence_links")
        if not isinstance(links, list) or not links:
            return False
        for link in links:
            if not isinstance(link, dict):
                return False
            if link.get("status") != "linked":
                return False
            if not normalize_strings(link.get("mechanisms")):
                return False
        if not normalize_strings(binding.get("linked_mechanisms")):
            return False
    return True


def evidence_card_index(cards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(card.get("evidence_id") or ""): card
        for card in cards
        if str(card.get("evidence_id") or "").strip()
    }


def source_kind_is_constraint_or_feasibility(card: dict[str, Any]) -> bool:
    source_kind = str(card.get("source_kind") or "").lower()
    source = str(card.get("source") or "").lower()
    evidence_type = str(card.get("evidence_type") or "").lower()
    evidence_subtype = str(card.get("evidence_subtype") or "").lower()
    return (
        source_kind in {"local_contract", "local_artifact", "documentation", "reviewed_memo"}
        or evidence_type in {"implementation"}
        or evidence_subtype in {"benchmark_documentation", "project_documentation", "official_documentation"}
        or any(marker in source for marker in ["github", "docs", "documentation", "local_artifact"])
    )


def binding_repair_actions(failures: list[str], warnings: list[str]) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []

    def add(action: str, reason: str, target: str) -> None:
        row = {"action": action, "reason": reason, "target": target}
        if row not in actions:
            actions.append(row)

    for failure in failures:
        lowered = failure.lower()
        if "missing route-evidence mechanism binding" in lowered:
            add(
                "rebuild_route_evidence_mechanism_binding",
                failure,
                "route_evidence_mechanism_bindings.json",
            )
        elif "missing supporting evidence ids" in lowered or "missing supporting evidence" in lowered:
            add(
                "add_missing_supporting_evidence_links",
                failure,
                "route_evidence_mechanism_bindings.evidence_links",
            )
        elif "no linked mechanisms" in lowered:
            add(
                "derive_linked_mechanisms_from_evidence_cards",
                failure,
                "route_evidence_mechanism_bindings.linked_mechanisms",
            )
        elif "task_specific_mechanism" in lowered:
            add(
                "repair_or_demote_task_specific_route",
                failure,
                "route_clusters.mechanisms",
            )
        elif "do not overlap route mechanisms" in lowered:
            add(
                "align_route_and_evidence_mechanisms",
                failure,
                "route_clusters.mechanisms / evidence_mechanism_cards.mechanisms",
            )
        elif "no evidence links" in lowered or "missing evidence_id" in lowered:
            add(
                "rebuild_evidence_links",
                failure,
                "route_evidence_mechanism_bindings.evidence_links",
            )
        elif "lacks mechanism card" in lowered:
            add(
                "create_missing_evidence_mechanism_card",
                failure,
                "evidence_mechanism_cards.json",
            )
        else:
            add("inspect_binding_failure", failure, "policy_ir.route_evidence_mechanism_bindings")
    for warning in warnings:
        lowered = warning.lower()
        if "task_specific" in lowered:
            add(
                "replace_keyword_overlap_with_transferable_mechanism_or_demote",
                warning,
                "evidence_mechanism_cards.mechanisms",
            )
        elif "no matched route mechanisms" in lowered:
            add(
                "add_matched_route_mechanisms_or_split_route",
                warning,
                "route_evidence_mechanism_bindings.evidence_links.matched_route_mechanisms",
            )
        elif "overclaim" in lowered:
            add(
                "downgrade_constraint_or_feasibility_evidence_claim",
                warning,
                "metric_hypothesis / claim_boundary",
            )
        else:
            add("inspect_binding_warning", warning, "route_evidence_mechanism_bindings")
    return actions


def route_evidence_mechanism_binding_quality(
    bindings: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    mechanism_cards: list[dict[str, Any]],
) -> dict[str, Any]:
    if not clusters:
        return {
            "status": "ok",
            "score": 1.0,
            "route_count": 0,
            "ok_route_count": 0,
            "weak_route_count": 0,
            "failed_route_count": 0,
            "routes": [],
        }
    cards_by_id = evidence_card_index(mechanism_cards)
    binding_by_route_id = {str(binding.get("route_id") or ""): binding for binding in bindings if str(binding.get("route_id") or "").strip()}
    binding_by_family = {str(binding.get("family") or ""): binding for binding in bindings if str(binding.get("family") or "").strip()}
    route_rows: list[dict[str, Any]] = []
    for index, cluster in enumerate(clusters):
        family = str(cluster.get("family") or "")
        route_id = str(cluster.get("route_id") or f"{family or 'unknown'}_{index}")
        route_mechanisms = set(normalize_strings(cluster.get("mechanisms")))
        route_evidence_ids = set(normalize_strings(cluster.get("supporting_evidence_ids")))
        binding = binding_by_route_id.get(route_id) or binding_by_family.get(family) or {}
        failures: list[str] = []
        warnings: list[str] = []
        if not binding:
            route_rows.append(
                {
                    "route_id": route_id,
                    "family": family,
                    "status": "failed",
                    "score": 0.0,
                    "failures": ["missing route-evidence mechanism binding"],
                    "warnings": [],
                    "repair_actions": binding_repair_actions(["missing route-evidence mechanism binding"], []),
                }
            )
            continue
        bound_ids = set(normalize_strings(binding.get("supporting_evidence_ids")))
        missing_bound_ids = sorted(route_evidence_ids - bound_ids)
        if missing_bound_ids:
            failures.append("binding missing supporting evidence IDs: " + ", ".join(missing_bound_ids))
        linked_mechanisms = set(normalize_strings(binding.get("linked_mechanisms")))
        if not linked_mechanisms:
            failures.append("binding has no linked mechanisms")
        if linked_mechanisms == {"task_specific_mechanism"}:
            failures.append("binding links only task_specific_mechanism")
        if route_mechanisms:
            non_task_route = {item for item in route_mechanisms if item != "task_specific_mechanism"}
            matched = linked_mechanisms & route_mechanisms
            if non_task_route and not matched:
                failures.append("linked mechanisms do not overlap route mechanisms")
        links = binding.get("evidence_links")
        if not isinstance(links, list) or not links:
            failures.append("binding has no evidence links")
            links = []
        linked_evidence_ids: set[str] = set()
        link_scores: list[float] = []
        for link in links:
            if not isinstance(link, dict):
                failures.append("binding contains non-object evidence link")
                continue
            evidence_id = str(link.get("evidence_id") or "").strip()
            if evidence_id:
                linked_evidence_ids.add(evidence_id)
            else:
                failures.append("evidence link missing evidence_id")
            if link.get("status") != "linked":
                failures.append(f"evidence link {evidence_id or '<missing>'} is not linked")
            link_mechanisms = set(normalize_strings(link.get("mechanisms")))
            matched_link_mechanisms = set(normalize_strings(link.get("matched_route_mechanisms")))
            if not link_mechanisms:
                failures.append(f"evidence link {evidence_id or '<missing>'} has no mechanisms")
            if link_mechanisms == {"task_specific_mechanism"}:
                warnings.append(f"evidence link {evidence_id or '<missing>'} is task_specific only")
            if route_mechanisms and route_mechanisms != {"task_specific_mechanism"} and not matched_link_mechanisms:
                warnings.append(f"evidence link {evidence_id or '<missing>'} has no matched route mechanisms")
            card = cards_by_id.get(evidence_id)
            if not card:
                failures.append(f"evidence link {evidence_id or '<missing>'} lacks mechanism card")
            elif source_kind_is_constraint_or_feasibility(card):
                hypothesis = str(link.get("metric_hypothesis") or card.get("metric_hypothesis") or "").lower()
                if any(term in hypothesis for term in ["improve", "superior", "beat", "outperform", "increase accuracy", "reduce loss"]):
                    warnings.append(f"evidence link {evidence_id} may overclaim constraint/feasibility evidence as endpoint evidence")
            link_score = 1.0
            if not link_mechanisms:
                link_score -= 0.35
            if link_mechanisms == {"task_specific_mechanism"}:
                link_score -= 0.35
            if route_mechanisms and route_mechanisms != {"task_specific_mechanism"} and not matched_link_mechanisms:
                link_score -= 0.2
            if not card:
                link_score -= 0.3
            link_scores.append(max(0.0, link_score))
        missing_link_ids = sorted(route_evidence_ids - linked_evidence_ids)
        if missing_link_ids:
            failures.append("evidence links missing supporting evidence IDs: " + ", ".join(missing_link_ids))
        base = 1.0 if not failures else max(0.0, 1.0 - 0.25 * len(failures))
        if link_scores:
            base = min(base, sum(link_scores) / len(link_scores))
        score = max(0.0, round(base - 0.05 * len(warnings), 3))
        status = "ok" if score >= 0.75 and not failures and not warnings else "failed" if failures else "weak"
        route_rows.append(
            {
                "route_id": route_id,
                "family": family,
                "status": status,
                "score": score,
                "route_mechanisms": sorted(route_mechanisms),
                "linked_mechanisms": sorted(linked_mechanisms),
                "supporting_evidence_ids": sorted(route_evidence_ids),
                "failures": failures,
                "warnings": warnings,
                "repair_actions": binding_repair_actions(failures, warnings),
            }
        )
    ok_count = sum(1 for row in route_rows if row["status"] == "ok")
    weak_count = sum(1 for row in route_rows if row["status"] == "weak")
    failed_count = sum(1 for row in route_rows if row["status"] == "failed")
    score = round(sum(float(row["score"]) for row in route_rows) / len(route_rows), 3) if route_rows else 1.0
    return {
        "status": "ok" if failed_count == 0 and score >= 0.75 else "failed",
        "score": score,
        "route_count": len(route_rows),
        "ok_route_count": ok_count,
        "weak_route_count": weak_count,
        "failed_route_count": failed_count,
        "repair_action_count": sum(len(row.get("repair_actions", [])) for row in route_rows),
        "routes": route_rows,
    }


def expected_domain_pack(execution_mode: str) -> str:
    if execution_mode == "lm_training":
        return "lm_static_pack"
    if execution_mode in DYNAMIC_EXECUTION_MODES:
        return "dynamic_task_derived"
    return ""


def selected_fields(profile: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "execution_mode",
        "domain_pack",
        "metric_direction",
        "profile_confidence",
        "allowed_edits",
        "forbidden_edits",
    ]
    return {key: profile.get(key) for key in keys}


def selected_contract_fields(contract: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "objective",
        "benchmark",
        "metric",
        "metric_direction",
        "budget",
        "allowed_edits",
        "forbidden_edits",
        "execution_mode",
        "domain_pack",
        "status",
    ]
    return {key: contract.get(key) for key in keys}


def task_contract_matches_profile(contract: dict[str, Any], profile: dict[str, Any]) -> bool:
    if not contract or not profile:
        return False
    for key in ["objective", "benchmark", "metric", "metric_direction", "budget", "allowed_edits", "forbidden_edits", "execution_mode", "domain_pack"]:
        if contract.get(key) != profile.get(key):
            return False
    return True


def valid_run_contract_present(contract: dict[str, Any]) -> bool:
    valid_run = contract.get("valid_run_contract")
    pivot = contract.get("pivot_contract")
    if not isinstance(valid_run, dict) or not isinstance(pivot, dict):
        return False
    required_valid = [
        "must_optimize_declared_metric",
        "must_preserve_budget",
        "must_stay_within_allowed_edits",
        "must_avoid_forbidden_edits",
        "must_report_invalid_runs",
    ]
    if not all(key in valid_run for key in required_valid):
        return False
    pivot_on = pivot.get("pivot_on")
    return isinstance(pivot_on, list) and bool(pivot_on)


def score_profile(task_root: Path, pass_threshold: float) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    profile = read_json(task_root / "task_profile.json")
    task_contract = read_json(task_root / "task_contract.json")
    repair = read_json(task_root / "task_context_repair.json")
    policy_ir = read_json(task_root / "policy_ir.json")
    profile = profile if isinstance(profile, dict) else {}
    task_contract = task_contract if isinstance(task_contract, dict) else {}
    repair = repair if isinstance(repair, dict) else {}
    policy_profile = policy_task_profile(policy_ir)
    policy_contract = policy_task_contract(policy_ir)
    policy_repair = policy_task_context_repair(policy_ir)
    taxonomy = route_taxonomy(policy_ir)
    clusters = route_clusters(policy_ir)
    selected_cards = selected_evidence_cards(policy_ir)
    mechanism_audit = policy_mechanism_audit(policy_ir, task_root)
    mechanism_cards = evidence_mechanism_cards(policy_ir, task_root)
    route_mechanism_bindings = route_evidence_mechanism_bindings(policy_ir, task_root)
    binding_quality = route_evidence_mechanism_binding_quality(route_mechanism_bindings, clusters, mechanism_cards)
    execution_mode = str(profile.get("execution_mode") or "")
    domain_pack = str(profile.get("domain_pack") or "")
    expected_pack = expected_domain_pack(execution_mode)
    taxonomy_mode = str(taxonomy.get("mode") or "")
    taxonomy_lm_pack = taxonomy.get("lm_domain_pack_used")
    missing_fields = list(profile.get("missing_core_fields") or [])
    repair_missing_fields = list(repair.get("missing_core_fields") or [])
    expected_repair_status = "needs_context_repair" if missing_fields else "ok"
    checks = {
        "profile_present": bool(profile),
        "contract_version": profile.get("contract_version") == TASK_PROFILE_VERSION,
        "objective_present": bool(str(profile.get("objective") or "").strip()),
        "execution_mode_known": execution_mode in KNOWN_EXECUTION_MODES,
        "domain_pack_known": domain_pack in KNOWN_DOMAIN_PACKS,
        "domain_pack_consistent": bool(expected_pack) and domain_pack == expected_pack,
        "field_sources_present": isinstance(profile.get("field_sources"), dict)
        and bool(profile["field_sources"].get("execution_mode"))
        and bool(profile["field_sources"].get("domain_pack")),
        "task_contract_present": bool(task_contract),
        "task_contract_version": task_contract.get("contract_version") == TASK_CONTRACT_VERSION,
        "task_contract_consistent": bool(policy_contract)
        and policy_contract == task_contract
        and task_contract_matches_profile(task_contract, profile),
        "task_contract_status_ok_for_verified_policy": task_contract.get("status") == "ok",
        "task_contract_valid_run_rules_present": valid_run_contract_present(task_contract),
        "repair_actions_consistent": (
            bool(profile.get("repair_actions")) if profile.get("missing_core_fields") else profile.get("repair_actions") == []
        ),
        "repair_artifact_consistent": bool(repair)
        and repair.get("status") == expected_repair_status
        and repair_missing_fields == missing_fields
        and policy_repair == repair,
        "repair_status_ok_for_verified_policy": repair.get("status") == "ok"
        and not repair.get("blocking_fields_for_verified_policy"),
        "metric_direction_known": not profile.get("metric") or profile.get("metric_direction") in {"higher", "lower", "unknown"},
        "edit_surface_present": bool(normalize_strings(profile.get("allowed_edits")) or normalize_strings(profile.get("forbidden_edits"))),
        "local_contract_count_present": int(profile.get("local_contract_count") or 0) >= 0,
        "policy_profile_consistent": bool(policy_profile)
        and selected_fields(policy_profile) == selected_fields(profile),
        "route_taxonomy_consistent": (
            not taxonomy
            or (
                taxonomy_mode == domain_pack
                and ((domain_pack == "lm_static_pack") == bool(taxonomy_lm_pack))
            )
        ),
        "mechanism_audit_present": bool(mechanism_audit),
        "mechanism_audit_contract_version": mechanism_audit.get("contract_version") == MECHANISM_AUDIT_VERSION,
        "mechanism_audit_covers_routes": mechanism_audit_covers_routes(mechanism_audit, clusters),
        "mechanism_canonical_route_coverage_ok": mechanism_canonical_route_coverage_ok(mechanism_audit, clusters),
        "mechanism_evidence_sources_present": mechanism_evidence_sources_present(mechanism_audit, clusters),
        "selected_routes_have_transferable_mechanisms": selected_routes_have_transferable_mechanisms(
            mechanism_audit,
            clusters,
        ),
        "evidence_mechanism_cards_present": bool(mechanism_cards),
        "evidence_mechanism_cards_contract_version": bool(mechanism_cards)
        and all(card.get("contract_version") == EVIDENCE_MECHANISM_CARD_VERSION for card in mechanism_cards),
        "evidence_mechanism_cards_consistent": evidence_mechanism_cards_consistent(policy_ir, task_root),
        "selected_evidence_have_mechanism_cards": selected_evidence_have_mechanism_cards(mechanism_cards, selected_cards),
        "evidence_mechanism_cards_have_actionable_fields": evidence_mechanism_cards_have_actionable_fields(mechanism_cards),
        "route_evidence_mechanism_bindings_present": bool(route_mechanism_bindings) or not clusters,
        "route_evidence_mechanism_bindings_contract_version": (
            (not clusters)
            or (
                bool(route_mechanism_bindings)
                and all(binding.get("contract_version") == ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION for binding in route_mechanism_bindings)
            )
        ),
        "route_evidence_mechanism_bindings_consistent": route_evidence_mechanism_bindings_consistent(policy_ir, task_root)
        if clusters
        else True,
        "route_evidence_mechanism_bindings_cover_routes": route_evidence_mechanism_bindings_cover_routes(route_mechanism_bindings, clusters),
        "route_evidence_mechanism_binding_quality_ok": binding_quality["status"] == "ok",
    }
    score = sum(1 for passed in checks.values() if passed) / len(checks)
    missing_checks = [name for name, passed in checks.items() if not passed]
    mandatory_missing_checks = [name for name in missing_checks if name in MANDATORY_CHECKS]
    passed = score >= pass_threshold and not mandatory_missing_checks
    return {
        "contract_version": QUALITY_VERSION,
        "status": "ok" if passed else "failed",
        "task_root": str(task_root),
        "score": score,
        "passed": passed,
        "pass_threshold": pass_threshold,
        "checks": checks,
        "missing_checks": missing_checks,
        "mandatory_missing_checks": mandatory_missing_checks,
        "profile_summary": selected_fields(profile),
        "task_contract_summary": selected_contract_fields(task_contract),
        "repair_status": repair.get("status"),
        "expected_domain_pack": expected_pack,
        "mechanism_audit_summary": {
            "status": mechanism_audit.get("status"),
            "route_count": mechanism_audit.get("route_count"),
            "canonical_coverage": mechanism_audit.get("canonical_coverage"),
            "task_specific_ratio": mechanism_audit.get("task_specific_ratio"),
        },
        "evidence_mechanism_card_count": len(mechanism_cards),
        "route_evidence_mechanism_binding_count": len(route_mechanism_bindings),
        "route_evidence_mechanism_binding_quality": binding_quality,
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_profile(args.task_root, args.pass_threshold)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
