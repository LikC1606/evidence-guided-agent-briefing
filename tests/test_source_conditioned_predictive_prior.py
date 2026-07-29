from __future__ import annotations

import pytest

from scripts.reference_class_predictive_prior import (
    SOURCE_CONDITIONED_PROBABILITY_MODEL,
    build_predictive_prior_card,
    compile_reference_class_predictive_prior,
    validate_predictive_prior_card,
    validate_reference_class_predictive_prior,
)
from scripts.source_conditioned_predictive_prior import (
    INTERVAL_METHOD,
    condition_predictive_prior,
    posterior_probability,
    validate_source_conditioning_audit,
)
from test_reference_class_predictive_prior import _reference


def _observation() -> list[dict[str, object]]:
    return [
        {
            "factor_id": "P001",
            "source_id": "S999",
            "evidence_id": "E999",
            "observation": "supports_true",
            "source_scope": "official documentation for the frozen target source",
            "sensitivity_lower_bound": 0.9,
            "false_positive_upper_bound": 0.1,
        }
    ]


def test_bounded_source_likelihood_ratio_updates_prior_odds() -> None:
    assert posterior_probability(0.3, 9.0) == pytest.approx(27 / 34)
    assert posterior_probability(0.3, 1.0) == pytest.approx(0.3)


def test_conditions_compiled_prior_without_changing_open_factor_semantics() -> None:
    base = compile_reference_class_predictive_prior(_reference())

    conditioned, audit = condition_predictive_prior(
        base, observations=_observation()
    )

    expected = posterior_probability(base["factors"][0]["probability_true"], 9.0)
    assert conditioned["probability_model"] == SOURCE_CONDITIONED_PROBABILITY_MODEL
    assert conditioned["proposal_space"] == "open"
    assert conditioned["factors"][0]["question"] == base["factors"][0]["question"]
    assert conditioned["factors"][0]["source_refs"] == base["factors"][0]["source_refs"]
    assert conditioned["factors"][0]["probability_true"] == pytest.approx(expected)
    assert conditioned["factors"][0]["credible_interval"]["method"] == INTERVAL_METHOD
    assert validate_reference_class_predictive_prior(conditioned) == []
    assert validate_source_conditioning_audit(audit) == []
    assert audit["source_observation_count"] == 1
    assert audit["agent_visibility"] == (
        "controller_only_probability_and_source_observation"
    )

    card = build_predictive_prior_card(
        conditioned, probability_mode="literature"
    )
    assert card["factors"][0]["probability_true"] == pytest.approx(expected)
    assert validate_predictive_prior_card(card) == []


def test_rejects_reconditioning_and_non_positive_likelihood_ratio() -> None:
    base = compile_reference_class_predictive_prior(_reference())
    conditioned, _ = condition_predictive_prior(base, observations=_observation())

    with pytest.raises(ValueError, match="cannot be conditioned twice"):
        condition_predictive_prior(conditioned, observations=_observation())
    with pytest.raises(ValueError, match="finite and positive"):
        posterior_probability(0.3, 0.0)
