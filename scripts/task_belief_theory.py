#!/usr/bin/env python3
"""Paper-facing Bayesian decision utilities for EGAB task-start beliefs.

These functions characterize generalized-Bayesian belief loss. They do not
imply that an arbitrary downstream research agent uses beliefs optimally.
"""

from __future__ import annotations

import math
from itertools import product


def _finite(value: object, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError(f"{field} must be finite")
    return float(value)


def gaussian_effect_posterior(
    *,
    prior_mean: float,
    prior_variance: float,
    observations: list[dict[str, float]],
) -> dict[str, float]:
    """Update a Normal effect prior from noisy normalized-gain observations.

    Each observation models ``g_i | theta ~ Normal(theta, variance_i)``.
    The returned posterior is the conjugate precision-weighted update used by
    the living-prior implementation for both paper effects and task results.
    """
    mean = _finite(prior_mean, "prior_mean")
    variance = _finite(prior_variance, "prior_variance")
    if variance <= 0.0:
        raise ValueError("prior_variance must be positive")
    prior_precision = 1.0 / variance
    observation_precision = 0.0
    precision_weighted_gain = 0.0
    for index, observation in enumerate(observations):
        if not isinstance(observation, dict) or set(observation) != {
            "normalized_gain",
            "variance",
        }:
            raise ValueError("effect observations must contain gain and variance")
        gain = _finite(observation["normalized_gain"], f"normalized_gain[{index}]")
        noise_variance = _finite(observation["variance"], f"variance[{index}]")
        if not -1.0 <= gain <= 1.0:
            raise ValueError("normalized gains must be in [-1, 1]")
        if noise_variance <= 0.0:
            raise ValueError("observation variances must be positive")
        precision = 1.0 / noise_variance
        observation_precision += precision
        precision_weighted_gain += precision * gain
    total_precision = prior_precision + observation_precision
    return {
        "mean": (prior_precision * mean + precision_weighted_gain)
        / total_precision,
        "variance": 1.0 / total_precision,
        "prior_precision": prior_precision,
        "observation_precision": observation_precision,
        "precision_weighted_gain": precision_weighted_gain,
    }


def open_mixture_support_bound(
    *,
    native_set_probability: float,
    knowledge_set_probability: float,
    native_base_mass: float,
) -> dict[str, float | bool]:
    """Evaluate support for any measurable native-supported hypothesis region.

    For ``q = epsilon q_native + (1-epsilon) q_knowledge`` and any region A,
    ``q(A) >= epsilon q_native(A)``. Thus a positive epsilon preserves every
    region that has positive probability under the native research agent.
    """
    native = _finite(native_set_probability, "native_set_probability")
    knowledge = _finite(knowledge_set_probability, "knowledge_set_probability")
    base_mass = _finite(native_base_mass, "native_base_mass")
    if not 0.0 < native <= 1.0:
        raise ValueError("native_set_probability must be in (0, 1]")
    if not 0.0 <= knowledge <= 1.0:
        raise ValueError("knowledge_set_probability must be in [0, 1]")
    if not 0.0 < base_mass <= 1.0:
        raise ValueError("native_base_mass must be in (0, 1]")
    lower_bound = base_mass * native
    mixture = lower_bound + (1.0 - base_mass) * knowledge
    return {
        "mixture_set_probability": mixture,
        "native_support_lower_bound": lower_bound,
        "native_support_preserved": mixture >= lower_bound > 0.0,
    }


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


def open_prior_value_identity(
    *,
    base_expected_success: float,
    mean_prior_weight: float,
    success_weight_moment: float,
) -> dict[str, float]:
    """Return the value identity for positive reweighting over an open space.

    For any hypothesis space, including an infinite one, let the native policy
    be q0 and define qK(h) proportional to q0(h) wK(h), where wK is positive.
    Then E_qK[Y] - E_q0[Y] = Cov_q0(Y, wK) / E_q0[wK].
    """
    base = _finite(base_expected_success, "base_expected_success")
    mean_weight = _finite(mean_prior_weight, "mean_prior_weight")
    weighted_success = _finite(success_weight_moment, "success_weight_moment")
    if not 0.0 <= base <= 1.0:
        raise ValueError("base_expected_success must be in [0, 1]")
    if mean_weight <= 0.0:
        raise ValueError("mean_prior_weight must be positive")
    if not 0.0 <= weighted_success <= mean_weight:
        raise ValueError("success_weight_moment must be in [0, mean_prior_weight]")
    covariance = weighted_success - base * mean_weight
    reweighted = weighted_success / mean_weight
    gain = covariance / mean_weight
    return {
        "base_expected_success": round(base, 12),
        "reweighted_expected_success": round(reweighted, 12),
        "covariance": round(covariance, 12),
        "gain": round(gain, 12),
    }


def bayesian_open_action_values(
    *,
    property_probabilities: dict[str, float],
    action_state_utilities: dict[str, dict[str, float]],
) -> dict[str, object]:
    """Evaluate open-agent actions under a latent-state prior.

    EGAB supplies P(z), while the research agent remains responsible for
    generating hypotheses and estimating their scientific utility U(h, z).
    The finite action tables accepted here are an auditable illustration of
    V_pi(h) = E_z[U(h, z)], not a controller-defined hypothesis set.
    """
    if not property_probabilities:
        raise ValueError("property_probabilities must be non-empty")
    if not action_state_utilities:
        raise ValueError("action_state_utilities must be non-empty")
    property_ids = sorted(property_probabilities)
    probabilities: list[float] = []
    for property_id in property_ids:
        probability = _finite(
            property_probabilities[property_id],
            f"property probability {property_id}",
        )
        if not 0.0 <= probability <= 1.0:
            raise ValueError("property probabilities must be in [0, 1]")
        probabilities.append(probability)
    states = list(product((0, 1), repeat=len(property_ids)))
    expected_keys = {"".join(str(bit) for bit in bits) for bits in states}
    values: dict[str, float] = {}
    for action_id in sorted(action_state_utilities):
        utilities = action_state_utilities[action_id]
        if set(utilities) != expected_keys:
            raise ValueError(
                "every action utility table must cover each latent state exactly once"
            )
        expected = 0.0
        for bits in states:
            key = "".join(str(bit) for bit in bits)
            utility = _finite(utilities[key], f"utility {action_id}/{key}")
            mass = math.prod(
                probability if bit else 1.0 - probability
                for bit, probability in zip(bits, probabilities, strict=True)
            )
            expected += mass * utility
        values[action_id] = round(expected, 12)
    best_value = max(values.values())
    selected = min(action for action, value in values.items() if value == best_value)
    return {"action_values": values, "selected_action": selected}


def conditional_bayes_action_value(
    *,
    native_property_probabilities: dict[str, float],
    evidence_property_probabilities: dict[str, float],
    action_state_utilities: dict[str, dict[str, float]],
    context_cost: float = 0.0,
    decision_approximation_error: float = 0.0,
) -> dict[str, object]:
    """Separate posterior belief shift from its task-conditional decision value.

    The action table is an audit surface for generated hypotheses, not a
    controller candidate set. Gross value compares the evidence-optimal action
    with the action selected from native beliefs, both evaluated under the
    evidence-conditioned state distribution.
    """
    if set(native_property_probabilities) != set(evidence_property_probabilities):
        raise ValueError("native and evidence probabilities must cover the same factors")
    cost = _finite(context_cost, "context_cost")
    approximation = _finite(
        decision_approximation_error, "decision_approximation_error"
    )
    if cost < 0.0 or approximation < 0.0:
        raise ValueError("context cost and decision approximation error must be non-negative")
    native = bayesian_open_action_values(
        property_probabilities=native_property_probabilities,
        action_state_utilities=action_state_utilities,
    )
    evidence = bayesian_open_action_values(
        property_probabilities=evidence_property_probabilities,
        action_state_utilities=action_state_utilities,
    )
    native_action = str(native["selected_action"])
    evidence_action = str(evidence["selected_action"])
    evidence_values = evidence["action_values"]
    assert isinstance(evidence_values, dict)
    posterior_native_action_value = float(evidence_values[native_action])
    posterior_best_value = float(evidence_values[evidence_action])
    gross_value = max(0.0, posterior_best_value - posterior_native_action_value)
    belief_shift_kl = 0.0
    for factor_id in sorted(native_property_probabilities):
        native_probability = _finite(
            native_property_probabilities[factor_id],
            f"native probability {factor_id}",
        )
        evidence_probability = _finite(
            evidence_property_probabilities[factor_id],
            f"evidence probability {factor_id}",
        )
        if not 0.0 < native_probability < 1.0:
            raise ValueError("native probabilities must be strictly inside (0, 1)")
        if not 0.0 <= evidence_probability <= 1.0:
            raise ValueError("evidence probabilities must be in [0, 1]")
        belief_shift_kl += bernoulli_kl(
            evidence_probability, native_probability
        )
    return {
        "native_selected_action": native_action,
        "evidence_selected_action": evidence_action,
        "action_changed": native_action != evidence_action,
        "belief_shift_kl": round(belief_shift_kl, 12),
        "posterior_native_action_value": round(posterior_native_action_value, 12),
        "posterior_best_action_value": round(posterior_best_value, 12),
        "gross_conditional_bayes_value": round(gross_value, 12),
        "context_cost": round(cost, 12),
        "decision_approximation_error": round(approximation, 12),
        "net_conditional_value": round(gross_value - cost - approximation, 12),
    }


def startup_prior_predictive_value(
    *,
    property_probabilities: dict[str, float],
    state_values: dict[str, float],
    exploration_probability: float = 0.2,
    open_exploration_value: float = 0.0,
) -> float:
    """Return value under the legacy independent-Bernoulli startup sampler.

    This utility is retained for historical V2 replay. Current fixed-prior EGAB
    passes the probability vector directly and uses Bayesian expected utility.
    """
    if not property_probabilities:
        raise ValueError("property_probabilities must be non-empty")
    probability = _finite(exploration_probability, "exploration_probability")
    open_value = _finite(open_exploration_value, "open_exploration_value")
    if not 0.0 <= probability < 1.0:
        raise ValueError("exploration_probability must be in [0, 1)")
    property_ids = sorted(property_probabilities)
    probabilities: list[float] = []
    for property_id in property_ids:
        value = _finite(
            property_probabilities[property_id],
            f"property probability {property_id}",
        )
        if not 0.0 <= value <= 1.0:
            raise ValueError("property probabilities must be in [0, 1]")
        probabilities.append(value)
    expected_keys = {
        "".join(str(bit) for bit in bits)
        for bits in product((0, 1), repeat=len(property_ids))
    }
    if set(state_values) != expected_keys:
        raise ValueError("state_values must cover every sampled latent state exactly once")
    prior_value = 0.0
    for bits in product((0, 1), repeat=len(property_ids)):
        key = "".join(str(bit) for bit in bits)
        state_value = _finite(state_values[key], f"state value {key}")
        mass = math.prod(
            value if bit else 1.0 - value
            for bit, value in zip(bits, probabilities, strict=True)
        )
        prior_value += mass * state_value
    return (1.0 - probability) * prior_value + probability * open_value
