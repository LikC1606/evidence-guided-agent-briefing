from __future__ import annotations

import pytest

from scripts.task_belief_theory import (
    bayesian_open_action_values,
    conditional_bayes_action_value,
    bernoulli_kl,
    open_prior_value_identity,
    pac_bayes_comparison_bound,
    startup_prior_predictive_value,
)


def test_better_prior_tightens_comparison_bound() -> None:
    close_kl = bernoulli_kl(0.8, 0.7)
    distant_kl = bernoulli_kl(0.8, 0.2)
    close = pac_bayes_comparison_bound(
        comparator_loss=2.0, kl_q_p0=close_kl, eta=0.5, rounds=10
    )
    distant = pac_bayes_comparison_bound(
        comparator_loss=2.0, kl_q_p0=distant_kl, eta=0.5, rounds=10
    )
    assert close_kl < distant_kl
    assert close < distant


def test_bernoulli_kl_is_zero_for_identical_beliefs() -> None:
    assert bernoulli_kl(0.6, 0.6) == pytest.approx(0.0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"comparator_loss": 1.0, "kl_q_p0": 0.2, "eta": 0.0, "rounds": 10},
        {"comparator_loss": 1.0, "kl_q_p0": 0.2, "eta": 0.5, "rounds": -1},
        {"comparator_loss": 1.0, "kl_q_p0": -0.2, "eta": 0.5, "rounds": 10},
    ],
)
def test_bound_rejects_invalid_inputs(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        pac_bayes_comparison_bound(**kwargs)


def test_kl_rejects_degenerate_prior_support() -> None:
    with pytest.raises(ValueError, match="prior probability"):
        bernoulli_kl(0.8, 0.0)
    with pytest.raises(ValueError, match="prior probability"):
        bernoulli_kl(0.8, 1.0)


def test_open_prior_value_is_covariance_gain_without_enumerating_routes() -> None:
    result = open_prior_value_identity(
        base_expected_success=0.25,
        mean_prior_weight=1.0,
        success_weight_moment=0.40,
    )

    assert result == {
        "base_expected_success": 0.25,
        "reweighted_expected_success": 0.4,
        "covariance": 0.15,
        "gain": 0.15,
    }


def test_bayesian_state_probability_is_not_treated_as_action_value() -> None:
    result = bayesian_open_action_values(
        property_probabilities={"ill_conditioning": 0.8, "rational": 0.6},
        action_state_utilities={
            "ridge": {"00": 0.05, "01": 0.05, "10": 0.10, "11": 0.10},
            "rational_library": {
                "00": 0.10,
                "01": 0.90,
                "10": 0.10,
                "11": 0.90,
            },
        },
    )

    assert result == {
        "action_values": {"rational_library": 0.58, "ridge": 0.09},
        "selected_action": "rational_library",
    }


def test_belief_shift_has_zero_bayes_value_when_action_does_not_change() -> None:
    result = conditional_bayes_action_value(
        native_property_probabilities={"Z": 0.5},
        evidence_property_probabilities={"Z": 0.8},
        action_state_utilities={
            "same_robust_action": {"0": 0.6, "1": 0.6},
            "weaker_action": {"0": 0.4, "1": 0.5},
        },
    )

    assert result["belief_shift_kl"] > 0.0
    assert result["action_changed"] is False
    assert result["gross_conditional_bayes_value"] == 0.0


def test_net_conditional_value_subtracts_context_and_decision_cost() -> None:
    result = conditional_bayes_action_value(
        native_property_probabilities={"Z": 0.4},
        evidence_property_probabilities={"Z": 0.8},
        action_state_utilities={
            "state_false_mechanism": {"0": 0.9, "1": 0.1},
            "state_true_mechanism": {"0": 0.1, "1": 0.9},
        },
        context_cost=0.1,
        decision_approximation_error=0.05,
    )

    assert result["action_changed"] is True
    assert result["gross_conditional_bayes_value"] == pytest.approx(0.48)
    assert result["net_conditional_value"] == pytest.approx(0.33)


def test_legacy_startup_value_matches_bernoulli_sampler_and_open_mixture() -> None:
    values = {"00": 0.1, "01": 0.2, "10": 0.7, "11": 0.8}

    correct = startup_prior_predictive_value(
        property_probabilities={"Z001": 0.8, "Z002": 0.2},
        state_values=values,
        exploration_probability=0.2,
        open_exploration_value=0.25,
    )
    unweighted = startup_prior_predictive_value(
        property_probabilities={"Z001": 0.5, "Z002": 0.5},
        state_values=values,
        exploration_probability=0.2,
        open_exploration_value=0.25,
    )

    assert correct == pytest.approx(0.53)
    assert unweighted == pytest.approx(0.41)
    assert correct - unweighted == pytest.approx(0.12)
