from __future__ import annotations

import json

from scripts.minimal_controller import (
    ControllerConfig,
    choose_action,
    compact_summary,
    new_state,
    run_loop,
    update_state,
)
from scripts.run_minimal_controller import main as run_minimal_main


def test_choose_action_prefers_improvement_per_cost_and_rejects_repeat() -> None:
    state = new_state(ControllerConfig(budget=3), task_id="x")
    state["last_action"] = "slow"
    state["budget_remaining"] = 2
    action, metadata = choose_action(
        [
            {"next_action": "slow", "expected_improvement": 100},
            {"next_action": "fast", "expected_improvement": 1},
        ],
        state,
        {"slow": 2, "fast": 1},
    )
    assert action == "fast"
    assert metadata["fallback"] is False
    assert any("repeat" in item for item in metadata["proposal_errors"])


def test_choose_action_preserves_proposal_order_when_priorities_tie() -> None:
    state = new_state(ControllerConfig(budget=2))
    action, _ = choose_action(
        [
            {"next_action": "first", "expected_improvement": 1},
            {"next_action": "second", "expected_improvement": 1},
        ],
        state,
        {"first": 1, "second": 1},
    )
    assert action == "first"


def test_choose_action_stops_when_only_repeat_is_affordable() -> None:
    state = new_state(ControllerConfig(budget=2))
    state["last_action"] = "only"
    action, metadata = choose_action({}, state, {"only": 1})
    assert action is None
    assert metadata["fallback"] is True


def test_update_state_keeps_best_and_stops_on_patience() -> None:
    config = ControllerConfig(budget=3, patience=2, quality_threshold=10)
    state = new_state(config)
    state = update_state(state, {"action": "a", "cost": 1, "score": 3, "candidate": "c1"}, config)
    state = update_state(state, {"action": "b", "cost": 1, "score": 2, "candidate": "c2"}, config)
    assert state["best_score"] == 3
    assert state["best_candidate"] == "c1"
    assert state["stop_reason"] is None
    state = update_state(state, {"action": "c", "cost": 1, "score": 1, "candidate": "c3"}, config)
    assert state["stop_reason"] == "patience"
    assert state["history"][-1]["best_score"] == 3
    assert state["history"][-1]["stop_reason"] == "patience"
    assert state["wasted_actions"] == 2


def test_cost_to_success_and_lower_direction() -> None:
    config = ControllerConfig(budget="3", quality_threshold="0.5", direction="lower")
    state = new_state(config)
    state = update_state(
        state, {"action": "try", "cost": 1, "score": 0.4, "candidate": "best"}, config
    )
    assert state["stop_reason"] == "quality_threshold"
    assert state["cost_to_success"] == 1.0
    assert state["wasted_actions"] == 0


def test_actions_rejects_a_single_string() -> None:
    try:
        new_state(ControllerConfig(budget=1))
        run_loop(ControllerConfig(budget=1), "improve", lambda *_: {}, lambda *_: {})
    except ValueError as error:
        assert "mapping or sequence" in str(error)
    else:
        raise AssertionError("a string must not be split into character actions")


def test_run_loop_falls_back_after_reflection_error_and_stops_at_quality() -> None:
    config = ControllerConfig(budget=3, patience=2, quality_threshold=5)
    calls = {"propose": 0, "execute": 0}

    def propose(summary, valid_actions):
        calls["propose"] += 1
        if calls["propose"] == 1:
            raise RuntimeError("bad reflection")
        return {"next_action": "improve", "expected_improvement": 1}

    def execute(action, cost):
        calls["execute"] += 1
        return {"action": action, "cost": cost, "score": 5, "candidate": "best"}

    state = run_loop(config, {"improve": 1}, propose, execute)
    assert state["stop_reason"] == "quality_threshold"
    assert state["best_candidate"] == "best"
    assert "reflection_error" in state["history"][0]["action_meta"]["proposal_errors"][0]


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
    assert summary["evaluated_actions"] == ["a1", "a2", "a3", "a4"]
    assert [item["action"] for item in summary["recent_history"]] == ["a2", "a3", "a4"]
    assert all("private" not in item for item in summary["recent_history"])


def test_patience_has_a_minimum_exploration_warmup() -> None:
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
        ControllerConfig(budget=3, patience=1, min_rounds_before_patience=3),
        ["a", "b", "c"],
        propose,
        execute,
        initial_result={"score": 10, "candidate": "baseline"},
    )

    assert [event["score"] for event in state["history"]] == [9, 8, 11]
    assert state["history"][1]["stop_reason"] is None
    assert state["best_score"] == 11
    assert state["best_candidate"] == "candidate-11"
    assert state["no_improvement_rounds"] == 0
    assert state["stop_reason"] == "budget_exhausted"


def test_zero_budget_stops_without_proposing_or_executing() -> None:
    def unexpected_call(*args):
        raise AssertionError("zero-budget run must not call the agent")

    state = run_loop(ControllerConfig(budget=0), ["improve"], unexpected_call, unexpected_call)
    assert state["stop_reason"] == "budget_exhausted"
    assert state["history"] == []


def test_initial_result_is_kept_without_spending_budget() -> None:
    state = run_loop(
        ControllerConfig(budget=2, quality_threshold=5),
        ["improve"],
        lambda *_: {"next_action": "improve"},
        lambda *_: {"score": 0},
        initial_result={"score": 5, "candidate": "baseline", "feedback": "ready"},
    )
    assert state["best_candidate"] == "baseline"
    assert state["cost_to_success"] == 0.0
    assert state["budget_remaining"] == 2.0
    assert state["history"] == []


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
                "steps": [
                    {
                        "proposal": {"next_action": "improve", "expected_improvement": 1},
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
    assert state["stop_reason"] == "quality_threshold"
    assert state["history"][0]["best_score"] == 5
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
