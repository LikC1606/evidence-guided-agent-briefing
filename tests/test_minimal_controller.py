from __future__ import annotations

import json

import pytest

from scripts.minimal_controller import (
    ControllerConfig,
    choose_action,
    compact_summary,
    external_prior_hash,
    new_state,
    normalize_external_prior,
    run_loop,
    transform_public_summary,
    update_state,
)
from scripts.run_minimal_controller import main as run_minimal_main


def test_external_prior_is_validated_and_copied_into_public_state() -> None:
    prior = {
        "guidance": ["Test one cheap route, then pivot if its score is worse."],
        "sources": ["https://example.org/paper"],
    }
    state = new_state(ControllerConfig(budget=1), external_prior=prior)
    prior["guidance"][0] = "mutated after initialization"

    summary = compact_summary(state)
    assert summary["external_prior"]["guidance"] == [
        "Test one cheap route, then pivot if its score is worse."
    ]
    summary["external_prior"]["guidance"][0] = "mutated proposal view"
    assert state["external_prior"]["guidance"][0].startswith("Test one cheap route")


@pytest.mark.parametrize(
    "prior",
    [
        {},
        {"guidance": [], "sources": ["https://example.org"]},
        {"guidance": ["route"] * 5, "sources": ["https://example.org"]},
        {"guidance": ["route"], "sources": ["http://example.org"]},
        {"guidance": ["route"], "sources": []},
    ],
)
def test_external_prior_rejects_unbounded_or_untraceable_input(prior) -> None:
    with pytest.raises(ValueError):
        normalize_external_prior(prior)


def test_external_prior_can_be_frozen_with_a_payload_hash() -> None:
    prior = {
        "guidance": ["Try the cheapest falsifiable route first."],
        "sources": ["https://example.org/paper"],
        "source_snapshot_hash": "sha256:" + "a" * 64,
    }
    digest = external_prior_hash(prior)
    assert digest is not None
    frozen = dict(prior, prior_hash=digest)
    assert normalize_external_prior(frozen)["prior_hash"] == digest
    with pytest.raises(ValueError):
        normalize_external_prior(dict(prior, prior_hash="sha256:" + "b" * 64))


def test_external_prior_route_hints_bind_guidance_and_hash() -> None:
    prior = {
        "guidance": ["Try the calibrated route first."],
        "sources": ["https://example.org/paper"],
        "route_hints": [{"action": "set:C=1", "guidance_index": 0}],
    }
    digest = external_prior_hash(prior)
    frozen = dict(prior, prior_hash=digest)
    normalized = normalize_external_prior(frozen)
    assert normalized["route_hints"] == [
        {"action": "set:C=1", "guidance_index": 0}
    ]
    with pytest.raises(ValueError):
        normalize_external_prior(
            dict(prior, route_hints=[{"action": "set:C=1", "guidance_index": 1}])
        )


def test_external_prior_v2_requires_read_action_bound_evidence() -> None:
    prior = {
        "contract_version": "egab.external_prior.v2",
        "guidance": ["Use the full model before the speed-oriented mini variant."],
        "sources": ["https://example.org/repository"],
        "evidence": [
            {
                "evidence_id": "E001",
                "guidance_index": 0,
                "source_index": 0,
                "locator": "README # arch_type",
                "quote": "By default, use the full model.",
                "read_status": "read",
            }
        ],
        "route_hints": [
            {
                "action": "set:arch_type=full",
                "guidance_index": 0,
                "evidence_ids": ["E001"],
                "confidence": "high",
            }
        ],
        "search_audit": {
            "provider_mode": "auto",
            "providers_used": ["anysearch"],
            "provider_errors": [],
            "read_source_count": 1,
        },
    }
    assert normalize_external_prior(prior)["route_hints"][0]["evidence_ids"] == ["E001"]
    unread = json.loads(json.dumps(prior))
    unread["evidence"][0]["read_status"] = "unread_lead"
    with pytest.raises(ValueError, match="read_status"):
        normalize_external_prior(unread)


def test_small_public_gain_is_tentative_and_does_not_replace_incumbent() -> None:
    seen = []

    def propose(summary, actions):
        seen.append(summary)
        return {"next_action": actions[0]}

    scores = iter([80.4, 81.2])
    state = run_loop(
        ControllerConfig(budget=2, minimum_evidence_gain=0.5),
        ["dropout-05", "dropout-03"],
        propose,
        lambda action, cost: {
            "action": action,
            "cost": cost,
            "score": next(scores),
            "candidate": action,
        },
        initial_result={"score": 80.0, "candidate": "baseline"},
        summary_view="legacy",
    )
    assert state["history"][0]["evidence_status"] == "tentative_improvement"
    assert state["history"][0]["improved"] is False
    assert seen[1]["decision_focus"] == "explore_without_composition"
    assert state["best_score"] == 81.2
    assert state["best_candidate"] == "dropout-03"


def test_trace_records_prior_visibility_and_proposal_metadata() -> None:
    prior = {
        "guidance": ["Try one route and pivot when public feedback disagrees."],
        "sources": ["https://example.org/paper"],
    }

    state = run_loop(
        ControllerConfig(budget=1),
        {"route-a": 1},
        lambda _summary, _actions: {
            "next_action": "route-a",
            "reason": "the prior ranks this untested route first",
            "route": "linear-route",
            "prior_used": True,
            "revisit": False,
        },
        lambda action, cost: {
            "action": action,
            "cost": cost,
            "score": 1,
            "candidate": "candidate",
        },
        task_id="trace-task",
        external_prior=prior,
        run_context="minimal-egab",
    )

    event = state["history"][0]
    assert state["external_prior_hash"] == external_prior_hash(prior)
    assert state["best_action"] == "route-a"
    assert state["best_route"] == "linear-route"
    assert event["prior_visible"] is True
    assert event["prior_used"] is True
    assert event["proposal_route"] == "linear-route"
    assert event["selected_route"] == "route-a"
    assert event["revisit"] is False


def test_prior_is_shown_at_cold_start_then_public_feedback_leads() -> None:
    prior = {
        "guidance": ["Try the cheapest route first."],
        "sources": ["https://example.org/paper"],
    }
    summaries = []
    scores = iter([0.5, 0.8])

    def propose(summary, actions):
        summaries.append(summary)
        return {"next_action": actions[0], "reason": "follow public state"}

    def execute(action, cost):
        return {"action": action, "cost": cost, "score": next(scores), "candidate": action}

    run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        propose,
        execute,
        external_prior=prior,
        initial_result={"score": 1.0, "candidate": "baseline"},
        summary_view="legacy",
    )

    assert summaries[0]["prior_exposed"] is True
    assert summaries[0]["external_prior"] == prior
    assert summaries[1]["prior_exposed"] is False
    assert summaries[1]["external_prior"] is None
    assert summaries[1]["external_prior_hash"] == summaries[0]["external_prior_hash"]
    assert summaries[0]["feedback_signal"]["status"] == "cold_start"
    assert summaries[1]["feedback_signal"]["status"] == "regressed"
    assert summaries[1]["feedback_signal"]["pivot_recommended"] is True
    assert summaries[0]["decision_focus"] == "explore_prior"
    assert summaries[1]["decision_focus"] == "test_nearby_sibling"


def test_choose_action_rejects_repeat_without_fallback() -> None:
    state = new_state(ControllerConfig(budget=3), task_id="x")
    state["last_action"] = "slow"
    state["budget_remaining"] = 2
    action, metadata = choose_action(
        {"next_action": "slow", "reason": "retry the last edit"},
        state,
        {"slow": 2, "fast": 1},
    )
    assert action is None
    assert metadata == "immediate_repeat"


def test_choose_action_rejects_invalid_proposal() -> None:
    state = new_state(ControllerConfig(budget=2))
    state["last_action"] = "only"
    action, metadata = choose_action({}, state, {"only": 1})
    assert action is None
    assert metadata == "invalid_action"


def test_update_state_keeps_best_until_budget_exhaustion() -> None:
    config = ControllerConfig(budget=3, quality_threshold=10)
    state = new_state(config)
    state = update_state(state, {"action": "a", "cost": 1, "score": 3, "candidate": "c1"}, config)
    assert state["best_action"] == "a"
    assert state["best_route"] == "a"
    assert state["incumbent_anchor"]["action"] == "a"
    assert state["incumbent_anchor"]["score"] == 3
    state = update_state(state, {"action": "b", "cost": 1, "score": 2, "candidate": "c2"}, config)
    assert state["best_score"] == 3
    assert state["best_candidate"] == "c1"
    assert state["best_action"] == "a"
    assert state["best_route"] == "a"
    assert state["incumbent_anchor"]["action"] == "a"
    assert state["current_score"] == 2
    assert state["history"][-1]["objective_delta_from_incumbent"] == -1
    assert state["stop_reason"] is None
    state = update_state(state, {"action": "c", "cost": 1, "score": 1, "candidate": "c3"}, config)
    assert state["stop_reason"] == "budget_exhausted"
    assert state["history"][-1]["best_score"] == 3
    assert state["history"][-1]["stop_reason"] == "budget_exhausted"


def test_cost_to_success_and_lower_direction() -> None:
    config = ControllerConfig(budget="3", quality_threshold="0.5", direction="lower")
    state = new_state(config)
    state = update_state(
        state, {"action": "try", "cost": 1, "score": 0.4, "candidate": "best"}, config
    )
    assert state["stop_reason"] is None
    assert state["cost_to_success"] == 1.0
    assert compact_summary(state)["current_objective_delta"] == 0


def test_actions_rejects_a_single_string() -> None:
    try:
        new_state(ControllerConfig(budget=1))
        run_loop(ControllerConfig(budget=1), "improve", lambda *_: {}, lambda *_: {})
    except ValueError as error:
        assert "mapping or sequence" in str(error)
    else:
        raise AssertionError("a string must not be split into character actions")


def test_run_loop_stops_after_proposal_error() -> None:
    config = ControllerConfig(budget=3, quality_threshold=5)
    calls = {"propose": 0, "execute": 0}

    def propose(summary, valid_actions):
        calls["propose"] += 1
        raise RuntimeError("bad reflection")

    def execute(action, cost):
        calls["execute"] += 1
        return {"action": action, "cost": cost, "score": 5, "candidate": "best"}

    state = run_loop(config, {"improve": 1}, propose, execute)
    assert state["stop_reason"] == "proposal_error"
    assert state["best_candidate"] is None
    assert state["history"] == []
    assert calls == {"propose": 1, "execute": 0}


def test_compact_summary_does_not_expose_full_history() -> None:
    state = new_state(ControllerConfig(budget=2))
    state["history"] = [{"round": 1, "private": "raw"}]
    summary = compact_summary(state)
    assert "history" not in summary
    assert summary["budget_remaining"] == 2.0


def test_compact_summary_exposes_short_public_trajectory() -> None:
    state = new_state(ControllerConfig(budget=4))
    state["history"] = [
        {
            "round": i,
            "action": f"a{i}",
            "score": i,
            "improved": i == 1,
            "best_score": i,
            "feedback": f"score={i}",
            "private": "hidden",
        }
        for i in range(1, 5)
    ]
    summary = compact_summary(state)
    assert summary["actions_used"] == 4
    # a1 produced the incumbent, so it stays in the window with the two latest.
    assert [item["action"] for item in summary["recent_history"]] == ["a1", "a3", "a4"]
    assert [item["incumbent_event"] for item in summary["recent_history"]] == [True, False, False]
    assert all("private" not in item for item in summary["recent_history"])
    # Diagnostic views keep the plain latest three, so retention cannot leak an outcome.
    state["feedback_observation_mode"] = "masked"
    masked = compact_summary(state)
    assert [item["action"] for item in masked["recent_history"]] == ["a2", "a3", "a4"]
    assert not any(item["incumbent_event"] for item in masked["recent_history"])


def test_window_is_plain_latest_three_when_incumbent_is_inside_or_absent() -> None:
    state = new_state(ControllerConfig(budget=4))
    state["history"] = [{"round": i, "action": f"a{i}", "improved": i == 3} for i in range(1, 5)]
    assert [item["action"] for item in compact_summary(state)["recent_history"]] == ["a2", "a3", "a4"]
    state["history"] = [{"round": i, "action": f"a{i}", "improved": False} for i in range(1, 5)]
    assert [item["action"] for item in compact_summary(state)["recent_history"]] == ["a2", "a3", "a4"]


def test_prior_is_withdrawn_after_unsupported_bound_actions() -> None:
    from scripts.minimal_controller import _prior_metrics, _prior_status

    prior = {"guidance": ["g0", "g1", "g2"], "sources": ["https://example.org/p"]}
    regressed = lambda r, ref: {"round": r, "action": f"a{r}", "evidence_status": "regressed", "guidance_refs": [ref]}
    one = [regressed(1, 0)]
    two = [regressed(1, 0), regressed(2, 1)]
    assert [x["status"] for x in _prior_status(prior, one, 2)] == ["contradicted", "untested", "untested"]
    assert {x["status"] for x in _prior_status(prior, two, 2)} == {"withdrawn"}
    # No cap keeps the old settlement.
    assert [x["status"] for x in _prior_status(prior, two)] == ["contradicted", "contradicted", "untested"]
    # A supported item keeps the prior in play.
    supported = [regressed(1, 0), {"round": 2, "action": "a2", "evidence_status": "improved", "guidance_refs": [1]}]
    assert [x["status"] for x in _prior_status(prior, supported, 2)] == ["contradicted", "supported", "untested"]
    metrics = _prior_metrics(prior, two + [regressed(3, 2)], 2)
    assert metrics["guidance_withdrawn"] == 3
    assert metrics["contradicted_guidance_repeats"] == 1


def test_repeatable_action_and_stop_at_threshold() -> None:
    scores = iter([0.0, 0.0, 1.0, 1.0])
    calls = []

    def execute(action, cost):
        calls.append(action)
        return {"action": action, "cost": cost, "score": next(scores), "candidate": len(calls)}

    config = ControllerConfig(budget=4, quality_threshold=1.0, allow_repeat_actions=True, stop_at_threshold=True)
    state = run_loop(config, ["revise"], lambda s, a: {"next_action": "revise"}, execute,
                     initial_result={"score": 0.0, "candidate": 0})
    # One action repeats every round and the run stops at the first success.
    assert calls == ["revise", "revise", "revise"]
    assert state["stop_reason"] == "quality_reached"
    assert state["cost_to_success"] == 3.0
    # Defaults keep the old behavior: a single action cannot repeat.
    old = run_loop(ControllerConfig(budget=4), ["revise"], lambda s, a: {"next_action": "revise"},
                   lambda a, c: {"action": a, "cost": c, "score": 0.0, "candidate": 1},
                   initial_result={"score": 0.0, "candidate": 0})
    assert old["stop_reason"] == "no_affordable_action" and len(old["history"]) == 1


def test_stop_at_threshold_when_baseline_already_meets_it() -> None:
    state = run_loop(ControllerConfig(budget=3, quality_threshold=1.0, stop_at_threshold=True), ["a"],
                     lambda s, a: {"next_action": "a"},
                     lambda a, c: {"action": a, "cost": c, "score": 1.0, "candidate": 1},
                     initial_result={"score": 1.0, "candidate": 0})
    assert state["stop_reason"] == "quality_reached" and state["history"] == []


def test_controller_config_rejects_bad_prior_cap() -> None:
    import pytest

    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            ControllerConfig(budget=1, max_unsupported_prior_actions=bad)
    assert ControllerConfig(budget=1, max_unsupported_prior_actions=2).max_unsupported_prior_actions == 2


def test_compact_summary_exposes_bounded_route_memory() -> None:
    state = new_state(ControllerConfig(budget=3))
    state["history"] = [
        {
            "round": 1,
            "action": "failed-route",
            "score": 0,
            "objective_delta_from_incumbent": -1,
            "improved": False,
        },
        {
            "round": 2,
            "action": "good-route",
            "score": 2,
            "objective_delta_from_incumbent": 2,
            "improved": True,
        },
    ]
    memory = compact_summary(state)["route_memory"]
    by_action = {item["action"]: item for item in memory}
    assert by_action["failed-route"]["status"] == "regressed"
    assert by_action["good-route"]["status"] == "improved"
    assert by_action["failed-route"]["count"] == 1


def test_compact_summary_exposes_affordable_action_costs() -> None:
    state = new_state(ControllerConfig(budget=3))
    summary = compact_summary(
        state,
        available_actions={"cheap": 0.5, "expensive": 2.0},
    )
    assert summary["action_costs"] == {"cheap": 0.5, "expensive": 2.0}


def test_feedback_observation_transform_is_deterministic_and_non_mutating() -> None:
    summary = {
        "current_score": 0.4,
        "best_score": 0.7,
        "current_objective_delta": -0.3,
        "best_action": "route-a",
        "best_route": "route-a",
        "feedback_signal": {
            "status": "regressed",
            "pivot_recommended": True,
            "last_action": "route-b",
            "objective_delta": -0.3,
        },
        "route_memory": [
            {"action": "route-a", "status": "improved", "last_delta": 0.2, "count": 1},
            {"action": "route-b", "status": "regressed", "last_delta": -0.3, "count": 1},
        ],
        "recent_history": [
            {
                "round": 1,
                "action": "route-a",
                "score": 0.7,
                "objective_delta_from_incumbent": 0.2,
                "improved": True,
                "observed_improved": True,
                "evidence_status": "improved",
                "feedback": "good",
                "failure": False,
            },
            {
                "round": 2,
                "action": "route-b",
                "score": 0.4,
                "objective_delta_from_incumbent": -0.3,
                "improved": False,
                "observed_improved": False,
                "evidence_status": "regressed",
                "feedback": "bad",
                "failure": False,
            },
        ],
        "search_metrics": {
            "actions": 2,
            "unique_actions": 2,
            "repeat_action_count": 0,
            "improvement_count": 1,
            "regression_count": 1,
            "failure_count": 0,
            "pivot_count": 1,
        },
    }
    original = json.loads(json.dumps(summary))
    first = transform_public_summary(summary, mode="randomized", seed=11, round_index=2)
    second = transform_public_summary(summary, mode="randomized", seed=11, round_index=2)
    assert first == second
    assert summary == original
    assert first["feedback_signal"] != summary["feedback_signal"] or first["route_memory"] != summary["route_memory"]
    original_packets = {
        (item["score"], item["objective_delta_from_incumbent"], item["feedback"])
        for item in summary["recent_history"]
    }
    randomized_packets = {
        (item["score"], item["objective_delta_from_incumbent"], item["feedback"])
        for item in first["recent_history"]
    }
    assert randomized_packets == original_packets
    assert first["current_score"] is None
    assert first["best_score"] is None
    assert first["incumbent_anchor"] is None


def test_randomized_feedback_keeps_true_controller_state() -> None:
    seen = []
    scores = iter([0.2, 0.1])

    def propose(summary, actions):
        seen.append(summary)
        return {"next_action": actions[0]}

    def execute(action, cost):
        score = next(scores)
        return {"action": action, "cost": cost, "score": score, "candidate": action}

    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        propose,
        execute,
        initial_result={"score": 0.3, "candidate": "baseline"},
        feedback_observation_mode="randomized",
        feedback_observation_seed=5,
        summary_view="legacy",
    )
    assert state["feedback_observation_mode"] == "randomized"
    assert state["best_score"] == 0.3
    assert state["current_score"] == 0.1
    assert [event["score"] for event in state["history"]] == [0.2, 0.1]
    assert all(event["feedback_observation_mode"] == "randomized" for event in state["history"])
    assert seen[0]["feedback_signal"]["status"] == "cold_start"
    assert seen[1]["feedback_signal"]["status"] in {"improved", "neutral", "regressed", "failed"}
    assert seen[1]["route_memory"][0]["status"] is None
    assert seen[1]["recent_history"][0]["score"] is None
    assert seen[1]["recent_history"][0]["objective_delta_from_incumbent"] is None
    assert seen[1]["recent_history"][0]["observed_improved"] is None
    assert seen[1]["recent_history"][0]["evidence_status"] is None


def test_masked_feedback_hides_outcomes_but_does_not_change_budget_or_actions() -> None:
    seen = []

    def propose(summary, actions):
        seen.append(summary)
        return {"next_action": actions[0]}

    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        propose,
        lambda action, cost: {"action": action, "cost": cost, "score": 1, "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
        feedback_observation_mode="masked",
        summary_view="legacy",
    )
    assert len(state["history"]) == 2
    assert state["budget_remaining"] == 0
    assert seen[1]["best_score"] is None
    assert seen[1]["current_score"] is None
    assert seen[1]["feedback_signal"]["status"] == "masked"
    assert all(item["status"] == "masked" for item in seen[1]["route_memory"])
    assert seen[1]["recent_history"][0]["observed_improved"] is None
    assert seen[1]["recent_history"][0]["evidence_status"] is None


def test_search_metrics_capture_repeats_and_pivots() -> None:
    scores = iter([0.5, 0.4, 0.6])
    actions = iter(["a", "b", "c"])

    def propose(_summary, _actions):
        return {"next_action": next(actions), "reason": "try next route"}

    def execute(action, cost):
        return {"action": action, "cost": cost, "score": next(scores), "candidate": action}

    state = run_loop(ControllerConfig(budget=3), ["a", "b", "c"], propose, execute,
                     initial_result={"score": 0.5, "candidate": "baseline"})
    assert state["search_metrics"] == {
        "actions": 3,
        "unique_actions": 3,
        "repeat_action_count": 0,
        "improvement_count": 1,
        "tentative_improvement_count": 0,
        "regression_count": 1,
        "failure_count": 0,
        "pivot_count": 1,
        "prior_used_count": 0,
        "revisit_count": 0,
    }


def test_full_budget_allows_delayed_recovery() -> None:
    scores = iter([9, 8, 11])

    def propose(_summary, actions):
        return {"next_action": actions[0]}

    def execute(action, cost):
        score = next(scores)
        return {
            "action": action,
            "cost": cost,
            "score": score,
            "candidate": f"candidate-{score}",
        }

    state = run_loop(
        ControllerConfig(budget=3),
        ["a", "b", "c"],
        propose,
        execute,
        initial_result={"score": 10, "candidate": "baseline"},
    )

    assert [event["score"] for event in state["history"]] == [9, 8, 11]
    assert state["history"][1]["stop_reason"] is None
    assert state["best_score"] == 11
    assert state["best_candidate"] == "candidate-11"
    assert state["history"][-1]["objective_delta_from_incumbent"] == 1
    assert compact_summary(state)["current_objective_delta"] == 0
    assert state["stop_reason"] == "budget_exhausted"


def test_zero_budget_stops_without_proposing_or_executing() -> None:
    def unexpected_call(*args):
        raise AssertionError("zero-budget run must not call the agent")

    state = run_loop(ControllerConfig(budget=0), ["improve"], unexpected_call, unexpected_call)
    assert state["stop_reason"] == "budget_exhausted"
    assert state["history"] == []


def test_initial_result_is_kept_when_every_action_is_worse() -> None:
    state = run_loop(
        ControllerConfig(budget=2, quality_threshold=5),
        ["a", "b"],
        lambda _summary, actions: {"next_action": actions[0]},
        lambda action, _cost: {"score": 0, "candidate": f"worse-{action}"},
        initial_result={"score": 5, "candidate": "baseline", "feedback": "ready"},
    )
    assert state["best_candidate"] == "baseline"
    assert state["current_candidate"] == "worse-b"
    assert state["cost_to_success"] == 0.0
    assert state["budget_remaining"] == 0.0
    assert len(state["history"]) == 2
    assert state["stop_reason"] == "budget_exhausted"


def test_run_loop_rejects_executor_action_mismatch() -> None:
    def propose(summary, valid_actions):
        return {"next_action": "a"}

    def execute(action, cost):
        return {"action": "b", "score": 1}

    try:
        run_loop(ControllerConfig(budget=2), {"a": 1, "b": 1}, propose, execute)
    except ValueError as error:
        assert "expected 'a'" in str(error)
    else:
        raise AssertionError("executor action mismatch must fail loudly")


def test_replay_runner_writes_auditable_state(tmp_path, capsys) -> None:
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "result.json"
    input_path.write_text(
        json.dumps(
            {
                "task_id": "demo",
                "valid_actions": {"improve": 1},
                "config": {"budget": 1, "quality_threshold": 5},
                "external_prior": {
                    "guidance": ["Try the cheapest falsifiable change first."],
                    "sources": ["https://example.org/prior"],
                },
                "steps": [
                    {
                        "proposal": {"next_action": "improve"},
                        "result": {"score": 5, "candidate": "best"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert run_minimal_main([str(input_path), "--output", str(output_path)]) == 0
    state = json.loads(output_path.read_text(encoding="utf-8"))
    assert state["best_candidate"] == "best"
    assert state["stop_reason"] == "budget_exhausted"
    assert state["history"][0]["best_score"] == 5
    assert state["external_prior"]["sources"] == ["https://example.org/prior"]
    assert json.loads(capsys.readouterr().out) == state


def test_replay_runner_marks_exhausted_steps(tmp_path, capsys) -> None:
    input_path = tmp_path / "input.json"
    input_path.write_text(
        json.dumps(
            {
                "valid_actions": {"improve": 1},
                "config": {"budget": 2},
                "steps": [],
            }
        ),
        encoding="utf-8",
    )
    assert run_minimal_main([str(input_path)]) == 0
    state = json.loads(capsys.readouterr().out)
    assert state["stop_reason"] == "scripted_steps_exhausted"
    assert state["history"] == []


def test_belief_update_is_exposed_and_audited() -> None:
    seen = []

    def propose(summary, actions):
        seen.append(summary)
        if not summary["unresolved_hypotheses"]:
            return {
                "next_action": actions[0],
                "reason": "keep conditional interaction unresolved",
                "target_hypotheses": [],
                "predicted_separation": 0.2,
                "belief_update": {
                    "supported": [],
                    "weakened": [],
                    "unresolved": [{
                        "hypothesis_id": "conditional-effect",
                        "description": "effect depends on context",
                        "evidence": "single-factor result is insufficient",
                    }],
                },
            }
        return {
            "next_action": actions[0],
            "reason": "test the unresolved hypothesis",
            "target_hypotheses": ["conditional-effect"],
            "predicted_separation": 0.9,
            "belief_update": {"supported": [], "weakened": [], "unresolved": []},
        }

    state = run_loop(
        ControllerConfig(budget=2),
        ["probe-a", "probe-b"],
        propose,
        lambda action, cost: {"action": action, "cost": cost, "score": 1, "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
    )
    assert seen[1]["unresolved_hypotheses"] == ["conditional-effect"]
    assert state["unresolved_hypotheses"] == ["conditional-effect"]
    assert state["history"][1]["action_targets_unresolved"] is True


def test_invalid_belief_update_stops_before_execution() -> None:
    calls = {"execute": 0}

    def execute(action, cost):
        calls["execute"] += 1
        return {"action": action, "cost": cost, "score": 1, "candidate": action}

    state = run_loop(
        ControllerConfig(budget=1),
        ["probe"],
        lambda _summary, _actions: {"next_action": "probe", "belief_update": {"unknown": []}},
        execute,
        initial_result={"score": 0, "candidate": "baseline"},
    )
    assert state["stop_reason"] == "proposal_error" or calls["execute"] == 0


def _support(hypothesis_id: str) -> dict:
    return {"supported": [{"hypothesis_id": hypothesis_id}], "weakened": [], "unresolved": []}


def test_belief_update_is_gated_on_the_outcome_the_proposer_observed() -> None:
    # Round 1 improves; round 2 proposes "supported" based on that gain, then
    # its own action regresses. The update must still be accepted.
    scores = iter([2, 1])
    proposals = iter([
        {"next_action": "a", "belief_update": _support("h-cold")},
        {"next_action": "b", "belief_update": _support("h-a")},
    ])
    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        lambda _summary, _actions: next(proposals),
        lambda action, cost: {"action": action, "cost": cost, "score": next(scores), "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
    )
    first, second = state["history"]
    # Cold start: no intervention observed yet, so support is refused.
    assert first["belief_basis_status"] == "cold_start"
    assert first["belief_update"]["supported"] == []
    assert second["belief_basis_round"] == 1
    assert second["belief_basis_status"] == "improved"
    assert [item["hypothesis_id"] for item in second["belief_update"]["supported"]] == ["h-a"]
    assert {item["hypothesis_id"] for item in state["belief_ledger"]} == {"h-a"}


def test_belief_support_is_refused_after_an_observed_regression() -> None:
    scores = iter([-1, 5])
    proposals = iter([
        {"next_action": "a"},
        {"next_action": "b", "belief_update": _support("h-a")},
    ])
    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        lambda _summary, _actions: next(proposals),
        lambda action, cost: {"action": action, "cost": cost, "score": next(scores), "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
    )
    # The second action improved, but the update was written after a regression.
    assert state["history"][1]["belief_basis_status"] == "regressed"
    assert state["history"][1]["belief_update"]["supported"] == []
    assert state["belief_ledger"] == []


def test_executor_active_candidate_drives_the_visible_current_state() -> None:
    def execute(action, cost):
        # Evaluate the edit, but keep editing from the baseline incumbent.
        return {"action": action, "cost": cost, "score": -1, "candidate": f"edit-{action}", "active_candidate": "baseline", "active_score": 0}

    seen = []
    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        lambda summary, actions: seen.append(summary) or {"next_action": actions[0]},
        execute,
        initial_result={"score": 0, "candidate": "baseline"},
    )
    assert seen[1]["current_candidate"] == "baseline"
    assert seen[1]["current_score"] == 0
    assert state["history"][0]["candidate"] == "edit-a"
    assert state["history"][0]["active_candidate"] == "baseline"
    assert state["best_candidate"] == "baseline"


def test_active_candidate_requires_active_score() -> None:
    state = new_state(ControllerConfig(budget=1))
    with pytest.raises(ValueError, match="active_score"):
        update_state(state, {"action": "a", "cost": 1, "score": 1, "candidate": "x", "active_candidate": "y"}, ControllerConfig(budget=1))


def test_ledger_truncation_keeps_recent_weakened_hypotheses() -> None:
    from scripts.minimal_controller import MAX_BELIEF_ITEMS, _apply_belief_update

    ledger = []
    for index in range(MAX_BELIEF_ITEMS):
        ledger, _ = _apply_belief_update(ledger, {"unresolved": [f"old-{index}"]}, 1)
    ledger, _ = _apply_belief_update(ledger, {"weakened": ["contradicted"]}, 2)
    ids = {item["hypothesis_id"] for item in ledger}
    assert len(ledger) == MAX_BELIEF_ITEMS
    assert "contradicted" in ids
    assert next(item for item in ledger if item["hypothesis_id"] == "contradicted")["status"] == "weakened"


def _execute_ok(action, cost):
    return {"action": action, "cost": cost, "score": 1, "candidate": action}


def test_failed_proposal_is_retried_and_recorded() -> None:
    outputs = iter([RuntimeError("bad json"), {"next_action": "missing"}, {"next_action": "a"}])

    def propose(_summary, _actions):
        item = next(outputs)
        if isinstance(item, Exception):
            raise item
        return item

    state = run_loop(ControllerConfig(budget=1), ["a", "b"], propose, _execute_ok, max_proposal_attempts=3)
    assert state["stop_reason"] == "budget_exhausted"
    assert state["history"][0]["proposal_attempts"] == 3
    assert [item["reason"] for item in state["history"][0]["proposal_failures"]] == ["proposal_error", "invalid_action"]
    assert state["history"][0]["fallback_used"] is False
    assert state["budget_spent"] == 1.0


def test_fallback_spends_the_budget_when_every_attempt_fails() -> None:
    state = run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        lambda _summary, _actions: {"_stop": "proposal_error"},
        _execute_ok,
        max_proposal_attempts=2,
        fallback_propose=lambda _summary, actions: {"next_action": actions[0]},
    )
    assert state["stop_reason"] == "budget_exhausted"
    assert state["budget_spent"] == 2.0
    assert state["fallback_count"] == 2
    assert len(state["proposal_failures"]) == 4
    assert all(event["fallback_used"] for event in state["history"])


def test_terminal_stop_is_not_retried_or_replaced() -> None:
    calls = {"propose": 0}

    def propose(_summary, _actions):
        calls["propose"] += 1
        return {"_stop": "no_state_changing_action"}

    state = run_loop(
        ControllerConfig(budget=2),
        ["a"],
        propose,
        _execute_ok,
        max_proposal_attempts=3,
        fallback_propose=lambda _summary, actions: {"next_action": actions[0]},
    )
    assert calls["propose"] == 1
    assert state["stop_reason"] == "no_state_changing_action"
    assert state["history"] == []
    assert state["budget_spent"] == 0.0


def test_max_proposal_attempts_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_proposal_attempts"):
        run_loop(ControllerConfig(budget=1), ["a"], lambda *_: {}, _execute_ok, max_proposal_attempts=0)


_STATUS_PRIOR = {
    "guidance": ["Try route a first.", "Then try route b."],
    "sources": ["https://example.org/paper"],
    "route_hints": [{"action": "a", "guidance_index": 0}],
}


def _run_with_prior(scores, proposals, **kwargs):
    scores, proposals, seen = iter(scores), iter(proposals), []
    state = run_loop(
        ControllerConfig(budget=kwargs.pop("budget", 2)),
        ["a", "b", "c"],
        lambda summary, _actions: seen.append(summary) or next(proposals),
        lambda action, cost: {"action": action, "cost": cost, "score": next(scores), "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
        external_prior=_STATUS_PRIOR,
        **kwargs,
    )
    return state, seen


def test_prior_status_stays_visible_after_cold_start() -> None:
    state, seen = _run_with_prior([-1, 1], [{"next_action": "a"}, {"next_action": "b", "guidance_refs": [1, 7]}])
    # Round 0 shows the full prior; round 1 hides it but keeps per-item status.
    assert seen[0]["external_prior"] is not None
    assert [item["status"] for item in seen[0]["prior_status"]] == ["untested", "untested"]
    assert seen[1]["external_prior"] is None
    assert seen[1]["prior_status"][0]["status"] == "contradicted"
    assert seen[1]["prior_status"][0]["tested_actions"] == ["a"]
    # Route hints bind "a"; proposer refs bind "b" and drop the out-of-range 7.
    assert state["history"][0]["guidance_refs"] == [0]
    assert state["history"][1]["guidance_refs"] == [1]
    assert state["prior_metrics"]["guidance_supported"] == 1
    assert state["prior_metrics"]["guidance_contradicted"] == 1


def test_contradicted_guidance_repeats_are_counted() -> None:
    state, _ = _run_with_prior([-1, -2], [{"next_action": "a"}, {"next_action": "b", "guidance_refs": [0]}])
    assert state["prior_metrics"]["contradicted_guidance_repeats"] == 1


def test_prior_status_is_hidden_by_feedback_diagnostics() -> None:
    _, masked = _run_with_prior([-1, 1], [{"next_action": "a"}, {"next_action": "b"}], feedback_observation_mode="masked")
    assert masked[1]["prior_status"][0]["status"] == "masked"
    assert masked[1]["prior_status"][0]["last_delta"] is None
    assert masked[1]["prior_status"][1]["status"] == "untested"
    _, shuffled = _run_with_prior([-1, 1], [{"next_action": "a"}, {"next_action": "b"}], feedback_observation_mode="randomized")
    # One tested item cannot be permuted, so its outcome is withheld.
    assert shuffled[1]["prior_status"][0]["status"] is None


def test_prior_status_is_absent_without_a_prior() -> None:
    summary = compact_summary(new_state(ControllerConfig(budget=1)))
    assert summary["prior_status"] is None


def test_coverage_bonus_is_not_repaid_for_an_already_targeted_hypothesis() -> None:
    state = new_state(ControllerConfig(budget=3))
    state["unresolved_hypotheses"] = ["h"]
    state["history"] = [{"round": 1, "action": "x", "target_hypotheses": ["h"]}]
    proposal = {"proposals": [
        {"next_action": "a", "target_hypotheses": ["h"], "predicted_separation": 0.1},
        {"next_action": "b", "target_hypotheses": [], "predicted_separation": 0.5},
    ]}
    action, _ = choose_action(proposal, state, ["a", "b"])
    assert action == "b"


def _seen_summaries(**kwargs):
    seen, scores = [], iter([-1, 1])
    run_loop(
        ControllerConfig(budget=2),
        ["a", "b"],
        lambda summary, actions: seen.append(summary) or {"next_action": actions[0]},
        lambda action, cost: {"action": action, "cost": cost, "score": next(scores), "candidate": action},
        initial_result={"score": 0, "candidate": "baseline"},
        external_prior=_STATUS_PRIOR,
        **kwargs,
    )
    return seen


def test_compact_view_drops_duplicates_audit_fields_and_cues() -> None:
    from scripts.minimal_controller import COMPACT_HISTORY_FIELDS, COMPACT_SUMMARY_FIELDS

    view = _seen_summaries()[1]
    # Uniform action costs carry no choice information and are dropped.
    assert set(view) == set(COMPACT_SUMMARY_FIELDS) - {"action_costs"}
    for field in ("best_action", "best_route", "feedback_signal", "decision_focus", "route_memory",
                  "search_metrics", "external_prior_hash", "belief_hash", "feedback_observation_mode",
                  "feedback_observation_seed", "prior_visible"):
        assert field not in view
    assert set(view["recent_history"][0]) <= set(COMPACT_HISTORY_FIELDS)
    assert view["recent_history"][0]["evidence_status"] == "regressed"


def test_compact_view_drops_repeated_text_but_keeps_masked_nulls() -> None:
    from scripts.minimal_controller import MAX_COMPACT_REASON_CHARS, proposer_view

    long_reason = "r" * 1000
    summary = {
        "action_costs": {"a": 1.0, "b": 2.0},
        "incumbent_anchor": {"round": 1, "action": "a", "score": 1, "proposal_reason": long_reason},
        "recent_history": [
            {"round": 1, "action": "a", "score": 1, "proposal_reason": long_reason, "incumbent_event": True,
             "failure": None, "target_hypotheses": [], "guidance_refs": []},
            {"round": 2, "action": "b", "score": None, "evidence_status": None, "incumbent_event": False},
        ],
        "prior_status": [
            {"guidance_index": 0, "guidance": "wrong", "status": "contradicted", "hint_actions": []},
            {"guidance_index": 1, "guidance": "open", "status": "untested", "hint_actions": [{"action": "b"}]},
        ],
    }
    view = proposer_view(summary)
    first, second = view["recent_history"]
    assert len(first["proposal_reason"]) == MAX_COMPACT_REASON_CHARS
    for dropped in ("failure", "target_hypotheses", "guidance_refs"):
        assert dropped not in first
    assert "incumbent_event" not in second
    # Masked outcomes stay explicit nulls.
    assert second["score"] is None and second["evidence_status"] is None
    # The incumbent's reason is on its window event, so the anchor drops it.
    assert "proposal_reason" not in view["incumbent_anchor"]
    contradicted, untested = view["prior_status"]
    assert "guidance" not in contradicted and "hint_actions" not in contradicted
    assert untested["guidance"] == "open" and untested["hint_actions"] == [{"action": "b"}]
    # Non-uniform costs stay.
    assert view["action_costs"] == {"a": 1.0, "b": 2.0}


def test_summary_cues_are_independent_ablation_switches() -> None:
    view = _seen_summaries(summary_cues=["route_memory"])[1]
    assert "route_memory" in view
    assert "decision_focus" not in view and "search_metrics" not in view
    view = _seen_summaries(summary_cues=["decision_focus"])[1]
    assert view["decision_focus"] == "test_nearby_sibling"
    assert view["feedback_signal"]["status"] == "regressed"
    assert "route_memory" not in view


def test_legacy_view_matches_the_full_summary() -> None:
    legacy = _seen_summaries(summary_view="legacy")[1]
    assert {"best_action", "feedback_signal", "decision_focus", "route_memory", "external_prior_hash"} <= set(legacy)


def test_masked_compact_view_leaks_no_outcome() -> None:
    view = _seen_summaries(feedback_observation_mode="masked")[1]
    assert view["current_score"] is None and view["best_score"] is None
    assert view["incumbent_anchor"] is None
    assert view["recent_history"][0]["score"] is None
    assert view["recent_history"][0]["evidence_status"] is None
    assert view["prior_status"][0]["status"] == "masked"
    assert view["best_candidate"] is None


def test_randomized_view_hides_best_candidate() -> None:
    view = _seen_summaries(feedback_observation_mode="randomized")[1]
    assert view["best_candidate"] is None
    # current_candidate is the edit parent (an action fact), so it stays.
    assert view["current_candidate"] == "a"


def test_invalid_summary_view_or_cue_fails_before_any_call() -> None:
    def unexpected(*_args):
        raise AssertionError("must fail before proposing")

    with pytest.raises(ValueError, match="summary_view"):
        run_loop(ControllerConfig(budget=1), ["a"], unexpected, unexpected, summary_view="full")
    with pytest.raises(ValueError, match="unknown summary cues"):
        run_loop(ControllerConfig(budget=1), ["a"], unexpected, unexpected, summary_cues=["belief"])
