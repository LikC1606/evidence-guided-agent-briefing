#!/usr/bin/env python3
"""Compute preregistered frozen-prior alignment diagnostics."""

from __future__ import annotations

import math


def _probability(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must contain finite values in [0, 1]")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise ValueError(f"{field} must contain finite values in [0, 1]")
    return number


def expected_early_auc(success_probability: float, horizon: int) -> float:
    probability = _probability(success_probability, "success_probability")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    return sum(
        1.0 - (1.0 - probability) ** step
        for step in range(1, horizon + 1)
    ) / horizon


def theory_alignment(
    prior_probabilities: dict[str, float],
    route_outcomes: dict[str, float],
    *,
    early_horizon: int,
) -> dict[str, float | int]:
    route_ids = sorted(prior_probabilities)
    if not route_ids or route_ids != sorted(route_outcomes):
        raise ValueError("prior and outcome route sets must match")
    probabilities = {
        route_id: _probability(prior_probabilities[route_id], "prior probabilities")
        for route_id in route_ids
    }
    outcomes = {
        route_id: _probability(route_outcomes[route_id], "route outcomes")
        for route_id in route_ids
    }
    if not math.isclose(sum(probabilities.values()), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("prior probabilities must sum to one")
    uniform_probability = 1.0 / len(route_ids)
    r_dot_q = sum(outcomes[route_id] * probabilities[route_id] for route_id in route_ids)
    r_dot_u = sum(outcomes[route_id] * uniform_probability for route_id in route_ids)
    alignment = r_dot_q - r_dot_u
    predicted = expected_early_auc(r_dot_q, early_horizon)
    uniform = expected_early_auc(r_dot_u, early_horizon)
    sign = 0 if math.isclose(alignment, 0.0, abs_tol=1e-15) else (1 if alignment > 0 else -1)
    return {
        "alignment": alignment,
        "r_dot_q": r_dot_q,
        "r_dot_u": r_dot_u,
        "predicted_early_auc": predicted,
        "uniform_predicted_early_auc": uniform,
        "predicted_early_auc_lift": predicted - uniform,
        "predicted_lift_sign": sign,
    }
