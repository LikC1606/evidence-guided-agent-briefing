from __future__ import annotations

from scripts.prior_usability_gate import (
    agent_observable_errors,
    calibrate_binary_visible_proxy,
)


def test_admits_a_proxy_that_improves_held_out_prediction() -> None:
    result = calibrate_binary_visible_proxy(
        hidden_states=[True, True, True, True, False, False],
        proxy_states=[True, True, True, True, False, False],
    )

    assert result["status"] == "admitted"
    assert result["loo_log_loss_improvement"] > 0.0
    assert all(result["checks"].values())


def test_abstains_when_proxy_hurts_held_out_prediction() -> None:
    result = calibrate_binary_visible_proxy(
        hidden_states=[True] * 10 + [False] * 2,
        proxy_states=[True] * 8 + [False] * 2 + [True, False],
    )

    assert result["status"] == "abstain"
    assert result["loo_log_loss_improvement"] < 0.0
    assert result["checks"]["loo_log_loss_improves_over_marginal"] is False


def test_abstains_when_one_proxy_state_has_only_one_case() -> None:
    result = calibrate_binary_visible_proxy(
        hidden_states=[True, True, True, True, False],
        proxy_states=[True, True, True, True, False],
    )

    assert result["status"] == "abstain"
    assert result["checks"]["at_least_two_cases_per_proxy_state"] is False


def test_rejects_owner_only_observable_language() -> None:
    assert agent_observable_errors(
        "The official OOD score improves.", "The owner-only outcome is negative."
    ) == ["official_ood", "owner_only"]
    assert agent_observable_errors(
        "A diagnostic on task-visible rows improves support-edge NMSE."
    ) == []
