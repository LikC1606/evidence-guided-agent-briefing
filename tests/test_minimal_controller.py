from __future__ import annotations

import json

import pytest

from scripts.minimal_controller import (
    ControllerConfig,
    choose_action,
    compact_summary,
    new_state,
    normalize_external_prior,
    run_loop,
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
    state = update_state(state, {"action": "b", "cost": 1, "score": 2, "candidate": "c2"}, config)
    assert state["best_score"] == 3
    assert state["best_candidate"] == "c1"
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
    assert [item["action"] for item in summary["recent_history"]] == ["a2", "a3", "a4"]
    assert all("private" not in item for item in summary["recent_history"])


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
