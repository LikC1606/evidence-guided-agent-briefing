from __future__ import annotations

import math

from scripts.task_belief_theory import (
    gaussian_effect_posterior,
    open_mixture_support_bound,
)


def test_gaussian_effect_posterior_matches_precision_weighted_system_update() -> None:
    posterior = gaussian_effect_posterior(
        prior_mean=0.36,
        prior_variance=0.008,
        observations=[{"normalized_gain": -0.2, "variance": 0.02}],
    )

    assert math.isclose(posterior["mean"], 0.2)
    assert math.isclose(posterior["variance"], 1.0 / 175.0)
    assert math.isclose(posterior["observation_precision"], 50.0)


def test_positive_native_mass_preserves_every_native_supported_region() -> None:
    result = open_mixture_support_bound(
        native_set_probability=0.01,
        knowledge_set_probability=0.0,
        native_base_mass=0.2,
    )

    assert math.isclose(result["mixture_set_probability"], 0.002)
    assert math.isclose(result["native_support_lower_bound"], 0.002)
    assert result["native_support_preserved"] is True
