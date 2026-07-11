import pytest

from scripts.action_binding import action_id, audit_action_bindings


def test_action_id_is_deterministic_across_object_key_order() -> None:
    first = {"family": "ratio", "params": {"terms": 3, "fit": True}}
    second = {"params": {"fit": True, "terms": 3}, "family": "ratio"}

    assert action_id(first) == action_id(second)
    assert action_id(first).startswith("sha256:")
    assert len(action_id(first)) == 71


def test_action_id_rejects_non_json_numbers() -> None:
    with pytest.raises(ValueError, match="JSON"):
        action_id({"score": float("nan")})


def test_action_binding_reports_bound_and_mismatch() -> None:
    expected = {"unit-001": action_id({"choice": "a"})}
    decisions = [{"unit_id": "unit-001", "selected_action_id": expected["unit-001"]}]
    assert audit_action_bindings(decisions, ["unit-001"], expected, required=True)[
        "action_binding_status"
    ] == "bound"

    decisions[0]["selected_action_id"] = action_id({"choice": "b"})
    report = audit_action_bindings(decisions, ["unit-001"], expected, required=True)
    assert report["action_binding_status"] == "mismatch"
    assert report["action_binding_violation_codes"] == ["submitted_action_mismatch"]


def test_action_binding_legacy_path_is_not_required() -> None:
    report = audit_action_bindings([], [], None, required=False)
    assert report["action_binding_status"] == "not_required"
    assert report["action_binding_rate"] is None


def test_required_action_binding_distinguishes_missing_from_invalid_trace() -> None:
    expected = {"unit-001": action_id({"choice": "a"})}

    missing = audit_action_bindings(None, ["unit-001"], expected, required=True)
    invalid = audit_action_bindings("bad-trace", ["unit-001"], expected, required=True)

    assert missing["action_binding_status"] == "missing"
    assert invalid["action_binding_status"] == "invalid"
