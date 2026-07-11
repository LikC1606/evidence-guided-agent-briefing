#!/usr/bin/env python3
"""Validate EGAB v2 policies and audit shared decision traces."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.action_binding import audit_action_bindings
from scripts.route_action_constraints import (
    audit_route_actions,
    validate_route_action_policy,
)


POLICY_IR_V2 = "egab.policy_ir.v2"
POLICY_IR_V3 = "egab.policy_ir.v3"
DECISION_TRACE_V1 = "egab.decision_trace.v1"
DECISION_TRACE_V2 = "egab.decision_trace.v2"
RULE_FIELDS = [
    "candidate_rule",
    "selection_rule",
    "incumbent_rule",
    "pivot_rule",
    "uncertainty_rule",
]
GUARD_FAILURE_ACTIONS = {
    "reject_candidate",
    "retain_incumbent",
    "require_exception",
    "abstain",
}
TRACE_ACTIONS = {"select", "retain", "pivot", "abstain"}
GUARD_OUTCOMES = {"pass", "fail", "unknown", "not_applicable"}


def violation(
    code: str,
    message: str,
    *,
    unit_id: str | None = None,
    rule_id: str | None = None,
) -> dict[str, object]:
    return {"code": code, "message": message, "unit_id": unit_id, "rule_id": rule_id}


def _strings(value: object) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return None
    return list(value)


def flattened_protocol_rules(protocol: object) -> list[dict[str, object]]:
    if not isinstance(protocol, dict):
        return []
    rules: list[dict[str, object]] = []
    candidate = protocol.get("candidate_rule")
    if isinstance(candidate, dict):
        rules.append(candidate)
    guards = protocol.get("ordered_guards")
    if isinstance(guards, list):
        rules.extend(guard for guard in guards if isinstance(guard, dict))
    for name in RULE_FIELDS[1:]:
        rule = protocol.get(name)
        if isinstance(rule, dict):
            rules.append(rule)
    return rules


def validate_policy_ir_v2(policy_ir: object) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    if not isinstance(policy_ir, dict):
        return [violation("invalid_policy_root", "policy IR must be an object")]
    if policy_ir.get("contract_version") != POLICY_IR_V2:
        findings.append(violation("invalid_policy_version", f"policy IR must use {POLICY_IR_V2}"))

    cards = policy_ir.get("evidence_cards")
    evidence_ids = {
        str(card.get("evidence_id"))
        for card in cards
        if isinstance(card, dict) and isinstance(card.get("evidence_id"), str) and card.get("evidence_id")
    } if isinstance(cards, list) else set()

    route_ids: list[str] = []
    routes = policy_ir.get("route_clusters")
    if not isinstance(routes, list):
        findings.append(violation("invalid_route_clusters", "route_clusters must be a list"))
    else:
        for index, route in enumerate(routes):
            route_id = route.get("route_id") if isinstance(route, dict) else None
            if not isinstance(route_id, str) or not route_id:
                findings.append(violation("missing_route_id", f"route cluster {index} is missing route_id"))
            else:
                route_ids.append(route_id)
    for route_id in sorted({value for value in route_ids if route_ids.count(value) > 1}):
        findings.append(violation("duplicate_route_id", f"duplicate route ID: {route_id}"))

    protocol = policy_ir.get("decision_protocol")
    if not isinstance(protocol, dict):
        findings.append(violation("invalid_decision_protocol", "decision_protocol must be an object"))
        return findings
    for name in RULE_FIELDS:
        if not isinstance(protocol.get(name), dict):
            findings.append(violation("missing_policy_rule", f"decision_protocol is missing {name}"))
    guards = protocol.get("ordered_guards")
    if not isinstance(guards, list) or not guards:
        findings.append(violation("missing_policy_guard", "ordered_guards must be a non-empty list"))

    rule_ids: list[str] = []
    for rule in flattened_protocol_rules(protocol):
        rule_id = rule.get("rule_id")
        if not isinstance(rule_id, str) or not rule_id:
            findings.append(violation("missing_rule_id", "every policy rule must have a rule_id"))
            continue
        rule_ids.append(rule_id)
        text = rule.get("check") if "check" in rule else rule.get("instruction")
        if not isinstance(text, str) or not text.strip():
            findings.append(
                violation("missing_rule_instruction", "every policy rule must have non-empty text", rule_id=rule_id)
            )
        grounding = _strings(rule.get("evidence_ids"))
        if not grounding:
            findings.append(
                violation("missing_policy_evidence_id", "policy rule has no evidence IDs", rule_id=rule_id)
            )
        else:
            for evidence_id in grounding:
                if evidence_id not in evidence_ids:
                    findings.append(
                        violation(
                            "unresolved_policy_evidence_id",
                            f"policy evidence ID does not resolve: {evidence_id}",
                            rule_id=rule_id,
                        )
                    )
        if "check" in rule and rule.get("on_fail") not in GUARD_FAILURE_ACTIONS:
            findings.append(
                violation("invalid_guard_failure_action", "guard has invalid on_fail", rule_id=rule_id)
            )
    for rule_id in sorted({value for value in rule_ids if rule_ids.count(value) > 1}):
        findings.append(violation("duplicate_rule_id", f"duplicate rule ID: {rule_id}", rule_id=rule_id))
    return findings


def validate_policy_ir_v3(policy_ir: object) -> list[dict[str, object]]:
    if not isinstance(policy_ir, dict):
        return [violation("invalid_policy_root", "policy IR must be an object")]

    policy_v2 = dict(policy_ir)
    policy_v2["contract_version"] = POLICY_IR_V2
    findings = validate_policy_ir_v2(policy_v2)
    if policy_ir.get("contract_version") != POLICY_IR_V3:
        findings.append(
            violation("invalid_policy_version", f"policy IR must use {POLICY_IR_V3}")
        )

    selectable, constraint_findings = validate_route_action_policy(policy_ir)
    findings.extend(constraint_findings)
    if not selectable:
        findings.append(
            violation(
                "missing_selectable_route",
                "policy IR v3 must contain at least one constrained route",
            )
        )
    return findings


def _empty_report(
    status: str,
    required_count: int,
    findings: list[dict[str, object]],
    binding_report: dict[str, object] | None = None,
    route_action_report: dict[str, object] | None = None,
) -> dict[str, object]:
    binding = binding_report or audit_action_bindings([], [], None, required=False)
    route_action = route_action_report or audit_route_actions(
        [], [], None, None, required=False
    )
    binding_findings = list(binding["action_binding_violations"])
    route_findings = list(route_action["route_action_violations"])
    combined_findings = [*findings, *binding_findings, *route_findings]
    return {
        "decision_trace_status": status,
        "trace_valid": False,
        "checked_decision_count": 0,
        "required_decision_count": required_count,
        "violation_codes": list(
            dict.fromkeys(str(row["code"]) for row in combined_findings)
        ),
        "violations": combined_findings,
        "rule_adoption_count": 0,
        "policy_adoption_rate": None,
        "guard_violation_count": 0,
        "unsupported_pivot_count": 0,
        "uncertainty_decision_count": 0,
        "incumbent_retention_under_uncertainty_count": 0,
        "incumbent_retention_rate_under_uncertainty": None,
        "exception_count": 0,
        "exception_rate": 0.0,
        "decision_records": [],
        **binding,
        **route_action,
    }


def audit_decision_trace(
    trace: object,
    *,
    decision_unit_ids: list[str],
    expected_arm: str,
    expected_round: int,
    policy_ir: dict[str, object] | None = None,
    expected_trace_version: str = DECISION_TRACE_V1,
    expected_action_bindings: dict[str, str] | None = None,
    expected_action_tags: dict[str, set[str]] | None = None,
) -> dict[str, object]:
    required_units = list(decision_unit_ids)
    route_action_required = (
        expected_arm == "VERIFIED_POLICY_BRIEF"
        and isinstance(policy_ir, dict)
        and policy_ir.get("contract_version") == POLICY_IR_V3
    )
    if expected_trace_version not in {DECISION_TRACE_V1, DECISION_TRACE_V2}:
        return _empty_report(
            "invalid",
            len(required_units),
            [violation("invalid_expected_trace_version", "unsupported trace version")],
            route_action_report=audit_route_actions(
                None,
                required_units,
                policy_ir,
                expected_action_tags,
                required=route_action_required,
            ),
        )
    binding_required = expected_trace_version == DECISION_TRACE_V2
    if trace is None:
        return _empty_report(
            "missing",
            len(required_units),
            [violation("missing_decision_trace", "decision trace is missing")],
            audit_action_bindings(
                None,
                required_units,
                expected_action_bindings,
                required=binding_required,
            ),
            audit_route_actions(
                None,
                required_units,
                policy_ir,
                expected_action_tags,
                required=route_action_required,
            ),
        )
    if not isinstance(trace, dict):
        return _empty_report(
            "invalid",
            len(required_units),
            [violation("invalid_trace_root", "decision trace must be an object")],
            audit_action_bindings(
                trace,
                required_units,
                expected_action_bindings,
                required=binding_required,
            ),
            audit_route_actions(
                trace,
                required_units,
                policy_ir,
                expected_action_tags,
                required=route_action_required,
            ),
        )

    contract_findings: list[dict[str, object]] = []
    if trace.get("contract_version") != expected_trace_version:
        contract_findings.append(
            violation(
                "invalid_trace_version",
                f"trace must use {expected_trace_version}",
            )
        )
    if trace.get("arm") != expected_arm:
        contract_findings.append(violation("trace_arm_mismatch", "trace arm does not match run contract"))
    if trace.get("round") != expected_round:
        contract_findings.append(violation("trace_round_mismatch", "trace round does not match run contract"))
    decisions = trace.get("decisions")
    if not isinstance(decisions, list):
        contract_findings.append(violation("invalid_trace_decisions", "trace decisions must be a list"))
    if contract_findings:
        return _empty_report(
            "invalid",
            len(required_units),
            contract_findings,
            audit_action_bindings(
                decisions,
                required_units,
                expected_action_bindings,
                required=binding_required,
            ),
            audit_route_actions(
                decisions,
                required_units,
                policy_ir,
                expected_action_tags,
                required=route_action_required,
            ),
        )
    assert isinstance(decisions, list)

    policy_rules: set[str] = set()
    policy_evidence: set[str] = set()
    policy_routes: set[str] = set()
    findings: list[dict[str, object]] = []
    if expected_arm == "VERIFIED_POLICY_BRIEF":
        if not isinstance(policy_ir, dict):
            findings.append(violation("missing_verified_policy", "verified trace requires policy IR"))
        else:
            policy_findings = (
                validate_policy_ir_v3(policy_ir)
                if policy_ir.get("contract_version") == POLICY_IR_V3
                else validate_policy_ir_v2(policy_ir)
            )
            if policy_findings:
                findings.append(violation("invalid_verified_policy", "verified policy IR is invalid"))
            policy_rules = {
                str(rule["rule_id"])
                for rule in flattened_protocol_rules(policy_ir.get("decision_protocol"))
                if isinstance(rule.get("rule_id"), str)
            }
            cards = policy_ir.get("evidence_cards")
            policy_evidence = {
                str(card["evidence_id"])
                for card in cards
                if isinstance(card, dict) and isinstance(card.get("evidence_id"), str)
            } if isinstance(cards, list) else set()
            routes = policy_ir.get("route_clusters")
            policy_routes = {
                str(route["route_id"])
                for route in routes
                if isinstance(route, dict)
                and isinstance(route.get("route_id"), str)
                and (
                    policy_ir.get("contract_version") != POLICY_IR_V3
                    or "action_constraints" in route
                )
            } if isinstance(routes, list) else set()

    unit_values = [row.get("unit_id") for row in decisions if isinstance(row, dict)]
    for unit_id in required_units:
        count = unit_values.count(unit_id)
        if count == 0:
            findings.append(violation("missing_decision_unit", f"missing decision unit: {unit_id}", unit_id=unit_id))
        elif count > 1:
            findings.append(violation("duplicate_decision_unit", f"duplicate decision unit: {unit_id}", unit_id=unit_id))
    for unit_id in unit_values:
        if isinstance(unit_id, str) and unit_id not in required_units:
            findings.append(violation("unexpected_decision_unit", f"unexpected decision unit: {unit_id}", unit_id=unit_id))

    records: list[dict[str, object]] = []
    guard_violations = 0
    unsupported_pivots = 0
    uncertainty_count = 0
    retained_uncertain = 0
    exception_count = 0
    for row in decisions:
        if not isinstance(row, dict):
            findings.append(violation("invalid_decision", "decision must be an object"))
            continue
        unit_id = row.get("unit_id") if isinstance(row.get("unit_id"), str) else None
        before = len(findings)
        candidates = _strings(row.get("candidate_route_ids"))
        checks = row.get("guard_checks")
        action = row.get("action")
        selected = row.get("selected_route_id")
        incumbent = row.get("incumbent_route_id")
        observation = row.get("action_observation")
        exception = row.get("exception")
        exception_rules: set[str] = set()

        if candidates is None:
            findings.append(violation("invalid_candidate_routes", "candidate_route_ids must be strings", unit_id=unit_id))
            candidates = []
        if len(candidates) != len(set(candidates)):
            findings.append(violation("duplicate_candidate_route", "candidate routes must be unique", unit_id=unit_id))
        if action not in TRACE_ACTIONS:
            findings.append(violation("invalid_trace_action", "decision action is invalid", unit_id=unit_id))
        if action != "abstain" and not candidates:
            findings.append(violation("missing_candidate_route", "non-abstain decision needs candidates", unit_id=unit_id))
        if selected is not None and (not isinstance(selected, str) or selected not in candidates):
            findings.append(violation("selected_route_not_candidate", "selected route is not a candidate", unit_id=unit_id))

        if exception is not None:
            exception_count += 1
            if not isinstance(exception, dict):
                findings.append(violation("invalid_exception", "exception must be an object or null", unit_id=unit_id))
            else:
                exception_rule_values = _strings(exception.get("rule_ids"))
                if exception_rule_values:
                    exception_rules = set(exception_rule_values)
                else:
                    findings.append(violation("invalid_exception_rule_ids", "exception rule_ids must be non-empty", unit_id=unit_id))
                rationale = exception.get("rationale")
                if not isinstance(rationale, str) or not rationale.strip():
                    findings.append(violation("invalid_exception_rationale", "exception rationale must be non-empty", unit_id=unit_id))
                exception_evidence = _strings(exception.get("evidence_ids"))
                if not exception_evidence:
                    findings.append(violation("invalid_exception_evidence_ids", "exception evidence_ids must be non-empty", unit_id=unit_id))
                if expected_arm == "VERIFIED_POLICY_BRIEF":
                    for rule_id in exception_rules - policy_rules:
                        findings.append(violation("unresolved_exception_rule_id", f"exception rule does not resolve: {rule_id}", unit_id=unit_id, rule_id=rule_id))
                    for evidence_id in set(exception_evidence or []) - policy_evidence:
                        findings.append(violation("unresolved_exception_evidence_id", f"exception evidence does not resolve: {evidence_id}", unit_id=unit_id))

        uncertain = False
        if not isinstance(checks, list):
            findings.append(violation("invalid_guard_checks", "guard_checks must be a list", unit_id=unit_id))
            checks = []
        for check in checks:
            if not isinstance(check, dict):
                findings.append(violation("invalid_guard_check", "guard check must be an object", unit_id=unit_id))
                continue
            rule_id = check.get("rule_id")
            candidate_id = check.get("candidate_route_id")
            outcome = check.get("outcome")
            check_observation = check.get("observation")
            if not isinstance(rule_id, str) or not rule_id:
                findings.append(violation("invalid_trace_rule_id", "guard check requires rule_id", unit_id=unit_id))
                continue
            if expected_arm == "VERIFIED_POLICY_BRIEF" and rule_id not in policy_rules:
                findings.append(violation("unresolved_trace_rule_id", f"trace rule does not resolve: {rule_id}", unit_id=unit_id, rule_id=rule_id))
            if not isinstance(candidate_id, str) or candidate_id not in candidates:
                findings.append(violation("guard_candidate_not_declared", "guard candidate is not declared", unit_id=unit_id, rule_id=rule_id))
            if outcome not in GUARD_OUTCOMES:
                findings.append(violation("invalid_guard_outcome", "guard outcome is invalid", unit_id=unit_id, rule_id=rule_id))
            if not isinstance(check_observation, str) or not check_observation.strip():
                findings.append(violation("missing_guard_observation", "guard observation is empty", unit_id=unit_id, rule_id=rule_id))
            if outcome == "unknown":
                uncertain = True
            if candidate_id == selected and outcome == "fail" and rule_id not in exception_rules:
                guard_violations += 1
                findings.append(violation("selected_failed_guard_without_exception", "selected route failed a guard without exception", unit_id=unit_id, rule_id=rule_id))
            if action == "pivot" and outcome == "unknown" and rule_id not in exception_rules:
                unsupported_pivots += 1
                findings.append(violation("unknown_guard_pivot_without_exception", "unknown guard led to pivot without exception", unit_id=unit_id, rule_id=rule_id))

        evidence_values = _strings(row.get("evidence_ids"))
        if evidence_values is None:
            findings.append(violation("invalid_trace_evidence_ids", "evidence_ids must be a list of strings", unit_id=unit_id))
            evidence_values = []
        if expected_arm == "VERIFIED_POLICY_BRIEF":
            for evidence_id in set(evidence_values) - policy_evidence:
                findings.append(violation("unresolved_trace_evidence_id", f"trace evidence does not resolve: {evidence_id}", unit_id=unit_id))
            for route_id in set(candidates) | ({selected} if isinstance(selected, str) else set()) | ({incumbent} if isinstance(incumbent, str) else set()):
                if route_id not in policy_routes:
                    findings.append(violation("unresolved_trace_route_id", f"trace route does not resolve: {route_id}", unit_id=unit_id))

        if action == "select" and not isinstance(selected, str):
            findings.append(violation("select_missing_route", "select action requires a selected route", unit_id=unit_id))
        elif action == "retain":
            if not isinstance(incumbent, str) or selected != incumbent:
                findings.append(violation("retain_changed_route", "retain must keep the incumbent route", unit_id=unit_id))
        elif action == "pivot":
            if not isinstance(incumbent, str):
                findings.append(violation("pivot_missing_incumbent", "pivot must declare the incumbent", unit_id=unit_id))
            if not isinstance(observation, str) or not observation.strip():
                findings.append(violation("pivot_missing_trigger", "pivot must record a trigger", unit_id=unit_id))
            if isinstance(incumbent, str) and selected == incumbent:
                findings.append(violation("pivot_retained_incumbent", "pivot must change the incumbent", unit_id=unit_id))
        elif action == "abstain" and selected is not None:
            findings.append(violation("abstain_selected_route", "abstain cannot select a route", unit_id=unit_id))

        if uncertain:
            uncertainty_count += 1
            if action == "retain":
                retained_uncertain += 1
        records.append(
            {
                "unit_id": unit_id,
                "selected_route_id": selected,
                "selected_action_id": row.get("selected_action_id"),
                "action": action,
                "compliant": len(findings) == before,
                "uncertain": uncertain,
            }
        )

    binding = audit_action_bindings(
        decisions,
        required_units,
        expected_action_bindings,
        required=binding_required,
    )
    findings.extend(binding["action_binding_violations"])
    route_action = audit_route_actions(
        decisions,
        required_units,
        policy_ir,
        expected_action_tags,
        required=route_action_required,
    )
    findings.extend(route_action["route_action_violations"])
    codes = list(dict.fromkeys(str(row["code"]) for row in findings))
    compliant_count = sum(bool(record["compliant"]) for record in records)
    checked_count = len(decisions)
    verified = expected_arm == "VERIFIED_POLICY_BRIEF"
    return {
        "decision_trace_status": "compliant" if not findings else "noncompliant",
        "trace_valid": True,
        "checked_decision_count": checked_count,
        "required_decision_count": len(required_units),
        "violation_codes": codes,
        "violations": findings,
        "rule_adoption_count": compliant_count if verified else 0,
        "policy_adoption_rate": compliant_count / len(required_units) if verified and required_units else None,
        "guard_violation_count": guard_violations,
        "unsupported_pivot_count": unsupported_pivots,
        "uncertainty_decision_count": uncertainty_count,
        "incumbent_retention_under_uncertainty_count": retained_uncertain,
        "incumbent_retention_rate_under_uncertainty": retained_uncertain / uncertainty_count if uncertainty_count else None,
        "exception_count": exception_count,
        "exception_rate": exception_count / checked_count if checked_count else 0.0,
        "decision_records": records,
        **binding,
        **route_action,
    }


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--run-contract", type=Path, required=True)
    parser.add_argument("--policy-ir", type=Path)
    parser.add_argument("--expected-action-bindings", type=Path)
    parser.add_argument("--expected-action-tags", type=Path)
    args = parser.parse_args(argv)
    contract = _load_json(args.run_contract)
    if not isinstance(contract, dict):
        raise ValueError("run contract must be an object")
    trace = _load_json(args.trace) if args.trace.is_file() else None
    policy = _load_json(args.policy_ir) if args.policy_ir and args.policy_ir.is_file() else None
    bindings = (
        _load_json(args.expected_action_bindings)
        if args.expected_action_bindings and args.expected_action_bindings.is_file()
        else None
    )
    if bindings is not None and (
        not isinstance(bindings, dict)
        or not all(isinstance(key, str) and isinstance(value, str) for key, value in bindings.items())
    ):
        raise ValueError("expected action bindings must be a string-to-string object")
    tag_values = (
        _load_json(args.expected_action_tags)
        if args.expected_action_tags and args.expected_action_tags.is_file()
        else None
    )
    if tag_values is not None and (
        not isinstance(tag_values, dict)
        or not all(
            isinstance(key, str)
            and isinstance(value, list)
            and all(isinstance(tag, str) and tag for tag in value)
            for key, value in tag_values.items()
        )
    ):
        raise ValueError("expected action tags must map strings to string arrays")
    tags = (
        {key: set(value) for key, value in tag_values.items()}
        if isinstance(tag_values, dict)
        else None
    )
    trace_contract = contract.get("decision_trace_contract")
    expected_trace_version = (
        str(trace_contract.get("contract_version"))
        if isinstance(trace_contract, dict)
        else DECISION_TRACE_V1
    )
    report = audit_decision_trace(
        trace,
        decision_unit_ids=list(contract.get("decision_unit_ids", [])),
        expected_arm=str(contract.get("arm", "")),
        expected_round=int(contract.get("round", 0)),
        policy_ir=policy if isinstance(policy, dict) else None,
        expected_trace_version=expected_trace_version,
        expected_action_bindings=bindings if isinstance(bindings, dict) else None,
        expected_action_tags=tags,
    )
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["decision_trace_status"] == "compliant" else 1


if __name__ == "__main__":
    raise SystemExit(main())
