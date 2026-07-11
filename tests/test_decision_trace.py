from __future__ import annotations

import pytest

from scripts.decision_protocol import audit_decision_trace
from tests.test_decision_protocol import minimal_policy, minimal_trace


def audit(trace: object, *, arm: str = "VERIFIED_POLICY_BRIEF") -> dict[str, object]:
    return audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm=arm,
        expected_round=1,
        policy_ir=minimal_policy() if arm == "VERIFIED_POLICY_BRIEF" else None,
    )


@pytest.mark.parametrize("action", ["select", "retain", "pivot", "abstain"])
def test_trace_accepts_consistent_action_paths(action: str) -> None:
    trace = minimal_trace(action=action)
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    if action == "retain":
        decision["incumbent_route_id"] = "route-a"
        decision["selected_route_id"] = "route-a"
        decision["action_observation"] = "Public evidence does not displace the incumbent."
    elif action == "pivot":
        decision["incumbent_route_id"] = "route-b"
        decision["selected_route_id"] = "route-a"
        decision["action_observation"] = "Pivot trigger: route-b failed a declared public check."
    elif action == "abstain":
        decision["candidate_route_ids"] = []
        decision["guard_checks"] = []
        decision["selected_route_id"] = None
        decision["action_observation"] = "Public evidence is unresolved, so abstain."

    assert audit(trace)["decision_trace_status"] == "compliant"


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda row: row.update(selected_route_id="route-c"), "selected_route_not_candidate"),
        (
            lambda row: row.update(
                action="retain", incumbent_route_id="route-a", selected_route_id="route-b"
            ),
            "retain_changed_route",
        ),
        (
            lambda row: row.update(
                action="pivot", incumbent_route_id=None, action_observation="Pivot trigger is public."
            ),
            "pivot_missing_incumbent",
        ),
        (
            lambda row: row.update(
                action="pivot", incumbent_route_id="route-b", action_observation=""
            ),
            "pivot_missing_trigger",
        ),
        (
            lambda row: row.update(action="abstain", selected_route_id="route-a"),
            "abstain_selected_route",
        ),
    ],
)
def test_trace_rejects_inconsistent_actions(mutate, code: str) -> None:
    trace = minimal_trace()
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    mutate(decision)

    assert code in audit(trace)["violation_codes"]


def test_unknown_guard_cannot_trigger_pivot_without_exception() -> None:
    trace = minimal_trace(action="pivot")
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["incumbent_route_id"] = "route-b"
    decision["action_observation"] = "Pivot trigger: public evidence remains unresolved."
    decision["guard_checks"] = [
        {
            "rule_id": "guard-001",
            "candidate_route_id": "route-a",
            "outcome": "unknown",
            "observation": "The public check is unresolved.",
        }
    ]

    assert "unknown_guard_pivot_without_exception" in audit(trace)["violation_codes"]


def test_trace_rejects_missing_and_duplicate_units() -> None:
    missing = minimal_trace()
    missing["decisions"] = []
    duplicate = minimal_trace()
    duplicate["decisions"].append(dict(duplicate["decisions"][0]))

    assert audit(missing)["violation_codes"] == ["missing_decision_unit"]
    assert set(audit(duplicate)["violation_codes"]) == {"duplicate_decision_unit"}


def test_missing_and_invalid_trace_have_distinct_statuses() -> None:
    assert audit(None)["decision_trace_status"] == "missing"
    invalid = audit("not-an-object")
    assert invalid["decision_trace_status"] == "invalid"
    assert invalid["trace_valid"] is False


def test_free_text_trace_uses_local_ids_without_policy_resolution() -> None:
    trace = minimal_trace()
    trace["arm"] = "FREE_TEXT_BRIEF"
    decision = trace["decisions"][0]
    assert isinstance(decision, dict)
    decision["evidence_ids"] = ["LOCAL-EVIDENCE"]
    checks = decision["guard_checks"]
    assert isinstance(checks, list) and isinstance(checks[0], dict)
    checks[0]["rule_id"] = "local-guard-001"

    report = audit(trace, arm="FREE_TEXT_BRIEF")

    assert report["decision_trace_status"] == "compliant"
    assert report["policy_adoption_rate"] is None
