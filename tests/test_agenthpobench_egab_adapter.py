from __future__ import annotations

from scripts.agenthpobench_egab_adapter import (
    AgentHPOBenchAdapter,
    _action_id,
    _decode_action,
    _proposal_schema,
)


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


def test_agenthpobench_request_uses_bounded_controller_feedback() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id = "demo"
    adapter.seed = 7
    adapter.metric = "auc"
    adapter.direction = "higher"
    adapter.current = {"C": 3.0}
    adapter.history = [
        {"trial": 0, "config": {"C": 1.0}, "metrics": {"auc": 0.5}}
    ]
    recent = [
        {
            "round": 2,
            "action": _action_id("C", 2.0),
            "score": 0.6,
            "improved": True,
            "best_score": 0.6,
            "feedback": "auc=0.6",
        }
    ]
    external_prior = {
        "guidance": ["Try one linear calibration before changing model family."],
        "sources": ["https://example.org/paper"],
    }

    request = adapter._public_summary(
        {
            "best_candidate": {"C": 2.0},
            "best_score": 0.6,
            "current_score": 0.55,
            "current_objective_delta": -0.05,
            "budget_remaining": 1.0,
            "recent_history": recent,
            "external_prior": external_prior,
        },
        [_action_id("C", 4.0)],
    )

    assert request["best_config"] == {"C": 2.0}
    assert request["current_score"] == 0.55
    assert request["current_objective_delta"] == -0.05
    assert request["current_vs_best"] == {"C": {"current": 3.0, "best": 2.0}}
    assert request["history"] == recent
    assert request["legal_actions"] == [_action_id("C", 4.0)]
    assert request["external_prior"] == external_prior

    base_request = adapter._public_summary({}, [_action_id("C", 4.0)])
    assert base_request["history"] == [
        {"step": 0, "config": {"C": 1.0}, "score": 0.5}
    ]
    assert "external_prior" not in base_request


def test_minimum_public_gain_is_shared_by_every_arm() -> None:
    from scripts.agenthpobench_egab_adapter import _minimum_public_gain

    assert _minimum_public_gain({"minimum_public_gain": 0.01}) == 0.01
    # The runner reads acceptance_margin first; the adapter must agree.
    assert _minimum_public_gain({"acceptance_margin": 0.02, "minimum_public_gain": 0.01}) == 0.02
    assert _minimum_public_gain({}) == 0.0


def test_fresh_step_dir_never_collides_on_retry(tmp_path) -> None:
    from scripts.agenthpobench_egab_adapter import _fresh_step_dir

    first = _fresh_step_dir(tmp_path, "step-01")
    second = _fresh_step_dir(tmp_path, "step-01")
    third = _fresh_step_dir(tmp_path, "step-01")
    assert first.name == "step-01"
    assert second.name == "step-01-retry2"
    assert third.name == "step-01-retry3"
    assert all(path.is_dir() for path in (first, second, third))


def test_route_order_uses_prior_status_after_cold_start() -> None:
    from scripts.agenthpobench_egab_adapter import _prioritize_routes

    actions = ["x", "hint-contradicted", "hint-open"]
    summary = {
        "external_prior": None,
        "route_memory": [],
        "prior_status": [
            {"guidance_index": 0, "status": "contradicted", "hint_actions": [{"action": "hint-contradicted", "confidence": "high"}]},
            {"guidance_index": 1, "status": "untested", "hint_actions": [{"action": "hint-open", "confidence": "high"}]},
            {"guidance_index": 2, "status": "untested", "hint_actions": [{"action": "x", "confidence": "low"}]},
        ],
    }
    order = _prioritize_routes(actions, summary)
    # Only the open, non-low-confidence hint is promoted.
    assert order[0] == "hint-open"
    assert order.index("hint-contradicted") > 0


def test_route_order_uses_recent_window_when_route_memory_is_off() -> None:
    from scripts.agenthpobench_egab_adapter import _prioritize_routes

    summary = {
        "recent_history": [{"action": "a", "evidence_status": "regressed"}],
        "action_costs": {},
    }
    # Without route_memory the regressed route must still rank after untested ones.
    assert _prioritize_routes(["a", "b"], summary) == ["b", "a"]


def test_public_request_omits_cues_the_view_left_out() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id, adapter.seed, adapter.metric, adapter.direction = "t", 1, "auc", "higher"
    adapter.current, adapter.history = {"C": 1.0}, []
    request = adapter._public_summary({"recent_history": [], "best_candidate": {"C": 1.0}, "prior_available": False}, ["x"])
    for field in ("best_action", "best_route", "feedback_signal", "decision_focus", "route_memory", "search_metrics"):
        assert field not in request
    assert request["prior_available"] is False
    request = adapter._public_summary({"recent_history": [], "route_memory": [], "decision_focus": "explore_untested"}, ["x"])
    assert request["route_memory"] == [] and request["decision_focus"] == "explore_untested"


def test_proposal_schema_includes_nullable_guidance_refs() -> None:
    schema = _proposal_schema([_action_id("C", 1.0)])
    assert "guidance_refs" in schema["required"]
    assert schema["properties"]["guidance_refs"]["type"] == ["array", "null"]
