from __future__ import annotations

import pytest

from scripts.task_belief_theory import bernoulli_kl, pac_bayes_comparison_bound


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
