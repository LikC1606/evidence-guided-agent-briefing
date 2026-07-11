from pathlib import Path

from scripts.route_action_constraints import audit_route_actions


def policy() -> dict:
    return {
        "contract_version": "egab.policy_ir.v3",
        "route_clusters": [
            {"route_id": "control-001", "supporting_evidence_ids": ["E1"]},
            {
                "route_id": "route-001",
                "supporting_evidence_ids": ["E1"],
                "action_constraints": {
                    "contract_version": "egab.route_action_constraints.v1",
                    "adapter_id": "example.tags.v1",
                    "require_any": ["kind:a", "kind:b"],
                    "require_all": ["budget:small"],
                    "forbid": ["risk:unsafe"],
                    "exception_required_for_any": ["kind:b"],
                },
            },
        ],
    }


def decision(route_id: str | None, exception: object = None) -> dict:
    return {
        "unit_id": "u1",
        "selected_route_id": route_id,
        "action": "abstain" if route_id is None else "select",
        "exception": exception,
    }


def test_compatible_action_passes() -> None:
    report = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    assert report["route_action_status"] == "compatible"
    assert report["route_action_compatibility_rate"] == 1.0


def test_control_route_and_forbidden_tag_fail() -> None:
    control = audit_route_actions(
        [decision("control-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    forbidden = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small", "risk:unsafe"}},
        required=True,
    )
    assert "unselectable_route" in control["route_action_violation_codes"]
    assert "forbidden_action_tag" in forbidden["route_action_violation_codes"]


def test_deferred_tag_requires_grounded_exception() -> None:
    missing = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:b", "budget:small"}},
        required=True,
    )
    grounded = audit_route_actions(
        [
            decision(
                "route-001",
                {
                    "rule_ids": ["r1"],
                    "rationale": "public trigger",
                    "evidence_ids": ["E1"],
                },
            )
        ],
        ["u1"],
        policy(),
        {"u1": {"kind:b", "budget:small"}},
        required=True,
    )
    assert missing["route_action_status"] == "exception_required"
    assert grounded["route_action_status"] == "compatible"
    assert grounded["route_action_exception_count"] == 1


def test_valid_abstention_is_not_checked() -> None:
    report = audit_route_actions(
        [decision(None)],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    assert report["route_action_status"] == "compatible"
    assert report["route_action_checked_count"] == 0
    assert report["route_action_compatibility_rate"] is None


def test_mixed_adapter_policy_is_invalid() -> None:
    mixed = policy()
    mixed["route_clusters"].append(
        {
            "route_id": "route-002",
            "supporting_evidence_ids": ["E1"],
            "action_constraints": {
                "contract_version": "egab.route_action_constraints.v1",
                "adapter_id": "other.tags.v1",
                "require_any": ["kind:a"],
                "require_all": [],
                "forbid": [],
                "exception_required_for_any": [],
            },
        }
    )
    report = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        mixed,
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    assert report["route_action_status"] == "invalid"
    assert "invalid_action_constraints" in report["route_action_violation_codes"]


def test_nonrequired_path_and_generic_source_vocabulary() -> None:
    report = audit_route_actions([], [], None, None, required=False)
    assert report["route_action_status"] == "not_required"
    source = (
        Path(__file__).parents[1] / "scripts" / "route_action_constraints.py"
    ).read_text()
    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in source.lower()
