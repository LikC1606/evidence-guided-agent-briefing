from __future__ import annotations

from copy import deepcopy

import scripts.decision_protocol as decision_protocol
from scripts.decision_protocol import audit_decision_trace, validate_policy_ir_v2


def instruction(rule_id: str, text: str) -> dict[str, object]:
    return {"rule_id": rule_id, "instruction": text, "evidence_ids": ["E001"]}


def minimal_policy() -> dict[str, object]:
    return {
        "contract_version": "egab.policy_ir.v2",
        "task": "Choose a bounded route.",
        "evidence_cards": [{"evidence_id": "E001"}],
        "route_clusters": [
            {"route_id": "route-a", "supporting_evidence_ids": ["E001"]},
            {"route_id": "route-b", "supporting_evidence_ids": ["E001"]},
        ],
        "decision_protocol": {
            "candidate_rule": instruction("candidate-001", "Compare the bounded candidates."),
            "ordered_guards": [
                {
                    "rule_id": "guard-001",
                    "check": "Reject a route when its prerequisite is absent.",
                    "on_fail": "reject_candidate",
                    "evidence_ids": ["E001"],
                }
            ],
            "selection_rule": instruction("select-001", "Select a candidate that passes applicable guards."),
            "incumbent_rule": instruction("retain-001", "Retain the incumbent without decisive evidence."),
            "pivot_rule": instruction("pivot-001", "Pivot only after a declared trigger."),
            "uncertainty_rule": instruction("uncertain-001", "Retain, abstain, or declare an exception."),
        },
    }


def minimal_policy_v3() -> dict[str, object]:
    policy = deepcopy(minimal_policy())
    policy["contract_version"] = "egab.policy_ir.v3"
    routes = policy["route_clusters"]
    assert isinstance(routes, list) and isinstance(routes[1], dict)
    routes[1]["action_constraints"] = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": "example.tags.v1",
        "require_any": ["kind:a", "kind:deferred"],
        "require_all": ["budget:small"],
        "forbid": ["kind:forbidden"],
        "exception_required_for_any": ["kind:deferred"],
    }
    return policy


def minimal_trace(*, selected: str | None = "route-a", action: str = "select") -> dict[str, object]:
    return {
        "contract_version": "egab.decision_trace.v1",
        "arm": "VERIFIED_POLICY_BRIEF",
        "round": 1,
        "decisions": [
            {
                "unit_id": "unit-001",
                "incumbent_route_id": None,
                "candidate_route_ids": ["route-a", "route-b"],
                "guard_checks": [
                    {
                        "rule_id": "guard-001",
                        "candidate_route_id": "route-a",
                        "outcome": "pass",
                        "observation": "The prerequisite is present.",
                    }
                ],
                "selected_route_id": selected,
                "action": action,
                "action_observation": "route-a passed the applicable guard.",
                "evidence_ids": ["E001"],
                "exception": None,
            }
        ],
    }


def minimal_v3_trace(*, selected: str = "route-b") -> dict[str, object]:
    trace = minimal_trace(selected=selected)
    trace["contract_version"] = "egab.decision_trace.v2"
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["candidate_route_ids"] = [selected]
    decision["selected_action_id"] = "sha256:" + "a" * 64
    checks = decision["guard_checks"]
    assert isinstance(checks, list) and isinstance(checks[0], dict)
    checks[0]["candidate_route_id"] = selected
    return trace


def audit_v3(
    trace: object,
    *,
    tags: set[str],
    arm: str = "VERIFIED_POLICY_BRIEF",
) -> dict[str, object]:
    return audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm=arm,
        expected_round=1,
        policy_ir=minimal_policy_v3() if arm == "VERIFIED_POLICY_BRIEF" else None,
        expected_trace_version="egab.decision_trace.v2",
        expected_action_bindings={"unit-001": "sha256:" + "a" * 64},
        expected_action_tags={"unit-001": tags},
    )


def audit(trace: object) -> dict[str, object]:
    return audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
    )


def test_validate_policy_ir_v2_accepts_domain_neutral_policy() -> None:
    assert validate_policy_ir_v2(minimal_policy()) == []


def test_validate_policy_ir_v3_accepts_selectable_route_constraints() -> None:
    assert decision_protocol.validate_policy_ir_v3(minimal_policy_v3()) == []


def test_validate_policy_ir_v3_requires_selectable_route() -> None:
    policy = minimal_policy_v3()
    routes = policy["route_clusters"]
    assert isinstance(routes, list) and isinstance(routes[1], dict)
    del routes[1]["action_constraints"]

    codes = {
        row["code"] for row in decision_protocol.validate_policy_ir_v3(policy)
    }

    assert codes == {"missing_selectable_route"}


def test_v3_route_action_tags_are_audited_with_decision_trace() -> None:
    report = audit_v3(minimal_v3_trace(), tags={"kind:a", "budget:small"})

    assert report["decision_trace_status"] == "compliant"
    assert report["route_action_status"] == "compatible"
    assert report["route_action_compatibility_rate"] == 1.0


def test_v3_control_route_is_not_selectable() -> None:
    report = audit_v3(
        minimal_v3_trace(selected="route-a"),
        tags={"kind:a", "budget:small"},
    )

    assert report["decision_trace_status"] == "noncompliant"
    assert "unselectable_route" in report["violation_codes"]


def test_v3_deferred_action_requires_exception() -> None:
    report = audit_v3(
        minimal_v3_trace(),
        tags={"kind:deferred", "budget:small"},
    )

    assert report["decision_trace_status"] == "noncompliant"
    assert report["route_action_status"] == "exception_required"
    assert "route_action_exception_required" in report["violation_codes"]


def test_v3_grounded_exception_allows_deferred_action() -> None:
    trace = minimal_v3_trace()
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["exception"] = {
        "rule_ids": ["guard-001"],
        "rationale": "A public observation supports this bounded exception.",
        "evidence_ids": ["E001"],
    }

    report = audit_v3(trace, tags={"kind:deferred", "budget:small"})

    assert report["decision_trace_status"] == "compliant"
    assert report["route_action_status"] == "compatible"
    assert report["route_action_exception_count"] == 1


def test_validate_policy_ir_v2_rejects_duplicate_and_unresolved_ids() -> None:
    policy = minimal_policy()
    protocol = policy["decision_protocol"]
    assert isinstance(protocol, dict)
    pivot = protocol["pivot_rule"]
    uncertainty = protocol["uncertainty_rule"]
    assert isinstance(pivot, dict) and isinstance(uncertainty, dict)
    pivot["rule_id"] = "select-001"
    uncertainty["evidence_ids"] = ["E404"]

    codes = {row["code"] for row in validate_policy_ir_v2(policy)}

    assert codes == {"duplicate_rule_id", "unresolved_policy_evidence_id"}


def test_validate_policy_ir_v2_rejects_duplicate_routes_and_empty_grounding() -> None:
    policy = minimal_policy()
    routes = policy["route_clusters"]
    protocol = policy["decision_protocol"]
    assert isinstance(routes, list) and isinstance(protocol, dict)
    assert isinstance(routes[1], dict)
    routes[1]["route_id"] = "route-a"
    candidate = protocol["candidate_rule"]
    assert isinstance(candidate, dict)
    candidate["evidence_ids"] = []

    codes = {row["code"] for row in validate_policy_ir_v2(policy)}

    assert codes == {"duplicate_route_id", "missing_policy_evidence_id"}


def test_broader_route_cannot_survive_failed_prerequisite_without_exception() -> None:
    trace = minimal_trace(selected="route-b")
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["guard_checks"] = [
        {
            "rule_id": "guard-001",
            "candidate_route_id": "route-b",
            "outcome": "fail",
            "observation": "The declared prerequisite is absent.",
        }
    ]

    report = audit(trace)

    assert report["decision_trace_status"] == "noncompliant"
    assert report["violation_codes"] == ["selected_failed_guard_without_exception"]


def test_explicit_exception_allows_failed_guard_selection() -> None:
    trace = minimal_trace(selected="route-b")
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["guard_checks"] = [
        {
            "rule_id": "guard-001",
            "candidate_route_id": "route-b",
            "outcome": "fail",
            "observation": "The declared prerequisite is absent.",
        }
    ]
    decision["exception"] = {
        "rule_ids": ["guard-001"],
        "rationale": "A public observation supports a bounded exception.",
        "evidence_ids": ["E001"],
    }

    report = audit(trace)

    assert report["decision_trace_status"] == "compliant"
    assert report["exception_count"] == 1


def test_verified_trace_rejects_unresolved_rule_and_evidence_ids() -> None:
    trace = minimal_trace()
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    checks = decision["guard_checks"]
    assert isinstance(checks, list) and isinstance(checks[0], dict)
    checks[0]["rule_id"] = "guard-404"
    decision["evidence_ids"] = ["E404"]

    codes = set(audit(trace)["violation_codes"])

    assert codes == {"unresolved_trace_rule_id", "unresolved_trace_evidence_id"}


def test_verified_exception_requires_resolved_rules_rationale_and_evidence() -> None:
    trace = deepcopy(minimal_trace())
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["exception"] = {
        "rule_ids": ["guard-404"],
        "rationale": "",
        "evidence_ids": ["E404"],
    }

    codes = set(audit(trace)["violation_codes"])

    assert codes == {
        "invalid_exception_rationale",
        "unresolved_exception_rule_id",
        "unresolved_exception_evidence_id",
    }
