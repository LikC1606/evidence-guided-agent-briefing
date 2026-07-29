from __future__ import annotations

from scripts.analyze_gas_drift_fixed_prior_hidden import _next_action


def test_next_action_requests_deepscientist_replication_when_not_yet_run() -> None:
    assert _next_action({"frameworks": ["autoresearch"]}) == (
        "run_predeclared_deepscientist_replication_without_exposing_hidden_outputs"
    )


def test_next_action_stops_hidden_reuse_after_deepscientist_replication() -> None:
    assert _next_action({"frameworks": ["deepscientist"]}) == (
        "stop_same_task_hidden_reuse_and_move_to_an_independent_predeclared_benchmark"
    )
