#!/usr/bin/env python3
"""Gate latent task priors on predictive agent-visible evidence."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any


USABILITY_GATE_CONTRACT = "egab.prior_usability_gate.v1"


def _log_loss(probability_true: float, state_true: bool) -> float:
    probability = min(max(float(probability_true), 1.0e-12), 1.0 - 1.0e-12)
    return -math.log(probability if state_true else 1.0 - probability)


def calibrate_binary_visible_proxy(
    *, hidden_states: Sequence[bool], proxy_states: Sequence[bool]
) -> dict[str, Any]:
    """Compare a visible binary proxy with a marginal Beta-Bernoulli prior.

    Every held-out case is predicted twice. The baseline uses all other hidden
    states; the proxy model uses only other cases with the same visible state.
    Both use Beta(1, 1) smoothing. A proxy is usable only when it improves the
    mean leave-one-case-out log loss, a strictly proper predictive score.
    """

    hidden = list(hidden_states)
    proxy = list(proxy_states)
    if len(hidden) != len(proxy) or len(hidden) < 5:
        raise ValueError("usability calibration requires at least five paired cases")
    if any(type(value) is not bool for value in [*hidden, *proxy]):
        raise TypeError("hidden and proxy states must be booleans")

    marginal_losses: list[float] = []
    conditioned_losses: list[float] = []
    predictions: list[dict[str, Any]] = []
    for index, (target, visible) in enumerate(zip(hidden, proxy, strict=True)):
        other_hidden = hidden[:index] + hidden[index + 1 :]
        other_proxy = proxy[:index] + proxy[index + 1 :]
        marginal_probability = (1.0 + sum(other_hidden)) / (2.0 + len(other_hidden))
        matched = [
            state
            for state, proxy_state in zip(other_hidden, other_proxy, strict=True)
            if proxy_state is visible
        ]
        conditioned_probability = (1.0 + sum(matched)) / (2.0 + len(matched))
        marginal_loss = _log_loss(marginal_probability, target)
        conditioned_loss = _log_loss(conditioned_probability, target)
        marginal_losses.append(marginal_loss)
        conditioned_losses.append(conditioned_loss)
        predictions.append(
            {
                "case_index": index + 1,
                "hidden_state": target,
                "visible_proxy_state": visible,
                "marginal_probability_true": marginal_probability,
                "conditioned_probability_true": conditioned_probability,
                "marginal_log_loss": marginal_loss,
                "conditioned_log_loss": conditioned_loss,
            }
        )

    marginal_mean = sum(marginal_losses) / len(marginal_losses)
    conditioned_mean = sum(conditioned_losses) / len(conditioned_losses)
    improvement = marginal_mean - conditioned_mean
    true_positive = sum(state and signal for state, signal in zip(hidden, proxy, strict=True))
    false_positive = sum(
        not state and signal for state, signal in zip(hidden, proxy, strict=True)
    )
    true_negative = sum(
        not state and not signal for state, signal in zip(hidden, proxy, strict=True)
    )
    false_negative = sum(
        state and not signal for state, signal in zip(hidden, proxy, strict=True)
    )
    proxy_counts = {state: proxy.count(state) for state in (False, True)}
    checks = {
        "both_hidden_states_present": len(set(hidden)) == 2,
        "both_proxy_states_present": len(set(proxy)) == 2,
        "at_least_two_cases_per_proxy_state": min(proxy_counts.values()) >= 2,
        "loo_log_loss_improves_over_marginal": improvement > 0.0,
    }
    return {
        "contract_version": USABILITY_GATE_CONTRACT,
        "status": "admitted" if all(checks.values()) else "abstain",
        "model": "binary_proxy_beta_bernoulli_leave_one_case_out",
        "proper_score": "mean_natural_log_loss",
        "base_prior": {"alpha": 1.0, "beta": 1.0},
        "case_count": len(hidden),
        "proxy_state_counts": {
            "false": proxy_counts[False],
            "true": proxy_counts[True],
        },
        "confusion": {
            "true_positive": true_positive,
            "false_positive": false_positive,
            "true_negative": true_negative,
            "false_negative": false_negative,
        },
        "marginal_loo_mean_log_loss": marginal_mean,
        "conditioned_loo_mean_log_loss": conditioned_mean,
        "loo_log_loss_improvement": improvement,
        "checks": checks,
        "predictions_controller_private": predictions,
    }


def agent_observable_errors(*values: str) -> list[str]:
    """Reject observables that an agent cannot evaluate from its task inputs."""

    forbidden = {
        "official ood": "official_ood",
        "hidden data": "hidden_data",
        "hidden outcome": "hidden_outcome",
        "owner-only": "owner_only",
        "owner only": "owner_only",
    }
    reasons: list[str] = []
    for value in values:
        lowered = value.casefold()
        for phrase, reason in forbidden.items():
            if phrase in lowered and reason not in reasons:
                reasons.append(reason)
    return reasons
