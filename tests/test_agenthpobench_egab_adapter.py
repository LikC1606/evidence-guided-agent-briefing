from __future__ import annotations

from scripts.agenthpobench_egab_adapter import _action_id, _decode_action, _proposal_schema


def test_agenthpobench_action_ids_round_trip() -> None:
    action = _action_id("scaler", "standard")
    assert '"' not in action
    assert "\\" not in action
    assert _decode_action(action) == ("scaler", "standard")
    assert _decode_action(_action_id("max_depth", None)) == ("max_depth", None)


def test_agenthpobench_proposal_schema_is_strict_output_compatible() -> None:
    schema = _proposal_schema([_action_id("C", 1.0)])
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["properties"]["reason"]["minLength"] == 1
