from __future__ import annotations

import json

import pytest

from scripts.decision_protocol import audit_decision_trace, main
from tests.test_decision_protocol import minimal_policy, minimal_policy_v3, minimal_trace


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
    assert report["route_action_status"] == "not_required"


def test_v2_trace_is_bound_to_expected_action() -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "a" * 64

    report = audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
        expected_trace_version="egab.decision_trace.v2",
        expected_action_bindings={"unit-001": "sha256:" + "a" * 64},
    )

    assert report["decision_trace_status"] == "compliant"
    assert report["action_binding_status"] == "bound"
    assert report["route_action_status"] == "not_required"


def test_v2_action_mismatch_does_not_invalidate_trace_shape() -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "b" * 64

    report = audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
        expected_trace_version="egab.decision_trace.v2",
        expected_action_bindings={"unit-001": "sha256:" + "a" * 64},
    )

    assert report["trace_valid"] is True
    assert report["decision_trace_status"] == "noncompliant"
    assert report["action_binding_status"] == "mismatch"
    assert "submitted_action_mismatch" in report["violation_codes"]


def test_cli_accepts_adapter_computed_action_map(tmp_path, capsys) -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "a" * 64
    contract = {
        "arm": "VERIFIED_POLICY_BRIEF",
        "round": 1,
        "decision_unit_ids": ["unit-001"],
        "decision_trace_contract": {
            "contract_version": "egab.decision_trace.v2"
        },
    }
    paths = {}
    for name, payload in {
        "trace": trace,
        "contract": contract,
        "policy": minimal_policy(),
        "bindings": {"unit-001": "sha256:" + "a" * 64},
    }.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")

    assert main(
        [
            "--trace",
            str(paths["trace"]),
            "--run-contract",
            str(paths["contract"]),
            "--policy-ir",
            str(paths["policy"]),
            "--expected-action-bindings",
            str(paths["bindings"]),
        ]
    ) == 0
    assert json.loads(capsys.readouterr().out)["action_binding_status"] == "bound"


def test_cli_accepts_adapter_computed_action_tags(tmp_path, capsys) -> None:
    trace = minimal_trace(selected="route-b")
    trace["contract_version"] = "egab.decision_trace.v2"
    decision = trace["decisions"][0]
    decision["candidate_route_ids"] = ["route-b"]
    decision["selected_action_id"] = "sha256:" + "a" * 64
    decision["guard_checks"][0]["candidate_route_id"] = "route-b"
    contract = {
        "arm": "VERIFIED_POLICY_BRIEF",
        "round": 1,
        "decision_unit_ids": ["unit-001"],
        "decision_trace_contract": {
            "contract_version": "egab.decision_trace.v2"
        },
    }
    paths = {}
    for name, payload in {
        "trace": trace,
        "contract": contract,
        "policy": minimal_policy_v3(),
        "bindings": {"unit-001": "sha256:" + "a" * 64},
        "tags": {"unit-001": ["kind:a", "budget:small"]},
    }.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")

    assert main(
        [
            "--trace",
            str(paths["trace"]),
            "--run-contract",
            str(paths["contract"]),
            "--policy-ir",
            str(paths["policy"]),
            "--expected-action-bindings",
            str(paths["bindings"]),
            "--expected-action-tags",
            str(paths["tags"]),
        ]
    ) == 0
    assert json.loads(capsys.readouterr().out)["route_action_status"] == "compatible"
