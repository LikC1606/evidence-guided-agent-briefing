#!/usr/bin/env python3
"""Paper-facing belief-loss comparison utilities for EGAB task beliefs.

These functions characterize generalized-Bayesian belief loss. They do not
imply that an arbitrary downstream research agent uses beliefs optimally.
"""

from __future__ import annotations

import math


def _finite(value: object, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError(f"{field} must be finite")
    return float(value)


def bernoulli_kl(comparator_probability: float, prior_probability: float) -> float:
    q = _finite(comparator_probability, "comparator probability")
    p = _finite(prior_probability, "prior probability")
    if not 0.0 <= q <= 1.0:
        raise ValueError("comparator probability must be in [0, 1]")
    if not 0.0 < p < 1.0:
        raise ValueError("prior probability must be in (0, 1)")
    positive = 0.0 if q == 0.0 else q * math.log(q / p)
    negative = 0.0 if q == 1.0 else (1.0 - q) * math.log((1.0 - q) / (1.0 - p))
    return positive + negative


def pac_bayes_comparison_bound(
    *,
    comparator_loss: float,
    kl_q_p0: float,
    eta: float,
    rounds: int,
    loss_constant: float = 0.125,
) -> float:
    loss = _finite(comparator_loss, "comparator_loss")
    divergence = _finite(kl_q_p0, "kl_q_p0")
    learning_rate = _finite(eta, "eta")
    constant = _finite(loss_constant, "loss_constant")
    if loss < 0:
        raise ValueError("comparator_loss must be non-negative")
    if divergence < 0:
        raise ValueError("kl_q_p0 must be non-negative")
    if learning_rate <= 0:
        raise ValueError("eta must be positive")
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0:
        raise ValueError("rounds must be a non-negative integer")
    if constant < 0:
        raise ValueError("loss_constant must be non-negative")
    return loss + divergence / learning_rate + learning_rate * rounds * constant
