from __future__ import annotations

import copy

import pytest

from scripts.latent_scientific_prior import compile_latent_scientific_prior
from scripts.reference_class_predictive_prior import predictive_factor_text_sha256
from scripts.startup_belief import (
    build_egab_lite_startup_belief,
    sample_predictive_state,
    sample_startup_belief,
    validate_predictive_state_card,
    validate_startup_belief,
)
from test_latent_scientific_prior import candidate, evidence, task_contract


def _prior(count: int = 1) -> dict[str, object]:
    return compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(count), kappa=4.0, fixture_mode=True
    )


def test_correct_and_unweighted_use_common_random_numbers() -> None:
    prior = _prior()
    prior["properties"][0]["prior_probability"] = 0.8
    correct = sample_startup_belief(
        task_id="fixture-task", arm="CORRECT", seed=3, latent_prior=prior
    )
    unweighted = sample_startup_belief(
        task_id="fixture-task", arm="UNWEIGHTED", seed=3, latent_prior=prior
    )

    assert correct["exploration_draw"] == unweighted["exploration_draw"]
    assert correct["properties"][0]["draw"] == unweighted["properties"][0]["draw"]
    assert correct["properties"][0]["prior_probability"] == 0.8
    assert unweighted["properties"][0]["prior_probability"] == 0.5
    assert correct["active_property_ids"] == ["Z001"]
    assert unweighted["active_property_ids"] == []


def test_predictive_state_exposes_operational_boundary_without_probability() -> None:
    boundary = {
        "supported_structure": ["target-wise conditional prediction"],
        "required_invariants": ["preserve directed source attribution"],
        "unsupported_substitutions": ["unjustified residual direction proxy"],
    }
    prior = {
        "contract_version": "egab.predictive_prior_card.v1",
        "task_id": "fixture-task",
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "reference_class_predictive_state",
        "probability_mode": "literature",
        "factor_count": 1,
        "factor_text_sha256": "a" * 64,
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Does conditional structure matter?",
                "state_true": "Conditional structure matters.",
                "state_false": "Conditional structure does not matter.",
                "observable_if_true": "The conditional diagnostic improves.",
                "observable_if_false": "The conditional diagnostic does not improve.",
                "scope_conditions": ["Matched fixture protocol."],
                "operational_boundary": boundary,
                "reference_count": 5,
                "probability_true": 1.0,
                "probability_false": 0.0,
                "credible_interval": {
                    "level": 0.9,
                    "lower": 0.7,
                    "upper": 1.0,
                    "method": "beta_equal_tail",
                },
                "source_refs": [
                    {
                        "source_id": f"S{index:03d}",
                        "evidence_id": f"E{index:03d}",
                        "locator": {"artifact": "parsed.md"},
                    }
                    for index in range(1, 6)
                ],
            }
        ],
    }
    prior["factor_text_sha256"] = predictive_factor_text_sha256(prior["factors"])

    card, _ = sample_predictive_state(
        task_id="fixture-task", seed=7, predictive_prior=prior
    )

    assert card["factors"][0]["operational_boundary"] == boundary
    assert validate_predictive_state_card(card) == []
    assert "probability_true" not in card["factors"][0]


def test_permuted_weights_change_activation_without_changing_semantics() -> None:
    correct_prior = _prior(2)
    correct_prior["properties"][0]["prior_probability"] = 0.2
    correct_prior["properties"][1]["prior_probability"] = 0.8
    permuted_prior = copy.deepcopy(correct_prior)
    permuted_prior["properties"][0]["prior_probability"] = 0.8
    permuted_prior["properties"][1]["prior_probability"] = 0.2

    correct = sample_startup_belief(
        task_id="fixture-task", arm="CORRECT", seed=4, latent_prior=correct_prior
    )
    permuted = sample_startup_belief(
        task_id="fixture-task", arm="PERMUTED", seed=4, latent_prior=permuted_prior
    )

    assert [row["draw"] for row in correct["properties"]] == [
        row["draw"] for row in permuted["properties"]
    ]
    assert [row["proposition"] for row in correct["properties"]] == [
        row["proposition"] for row in permuted["properties"]
    ]
    assert correct["active_property_ids"] != permuted["active_property_ids"]


def test_open_exploration_preserves_the_open_hypothesis_space() -> None:
    belief = sample_startup_belief(
        task_id="fixture-task", arm="CORRECT", seed=1, latent_prior=_prior()
    )

    assert belief["open_exploration"] is True
    assert belief["active_property_ids"] == []
    assert belief["proposal_space"] == "open"
    assert validate_startup_belief(belief) == []


def test_native_belief_contains_no_prior_properties() -> None:
    belief = sample_startup_belief(
        task_id="fixture-task", arm="NATIVE", seed=9, latent_prior=None
    )

    assert belief["properties"] == []
    assert belief["prior_sha256"] is None
    assert validate_startup_belief(belief) == []


def test_egab_lite_exposes_only_eligible_properties_from_the_frozen_card() -> None:
    prior = _prior(3)
    prior["properties"][1]["sampling_eligible"] = False
    prior["sampling_eligible_property_count"] = 2
    prior["prior_readiness"] = "ready"

    first = build_egab_lite_startup_belief(
        task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
    )
    second = build_egab_lite_startup_belief(
        task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
    )
    control = build_egab_lite_startup_belief(
        task_id="fixture-task", arm="EVIDENCE_ONLY", latent_prior=None
    )

    assert first == second
    assert first["proposal_space"] == "open"
    assert first["conditioning_mode"] == "full_frozen_probability_card"
    assert first["property_count"] == 2
    assert [row["property_id"] for row in first["properties"]] == [
        "Z001",
        "Z003",
    ]
    assert all("prior_probability" in row for row in first["properties"])
    assert all(row["supporting_evidence"] for row in first["properties"])
    assert all(row["counterevidence"] for row in first["properties"])
    assert control["properties"] == []
    assert control["property_count"] == 0
    assert control["prior_sha256"] is None


def test_egab_lite_abstains_when_no_property_is_sampling_eligible() -> None:
    prior = _prior(3)
    for row in prior["properties"]:
        row["sampling_eligible"] = False
    prior["sampling_eligible_property_count"] = 0
    prior["prior_readiness"] = "abstain"

    with pytest.raises(ValueError, match="no sampling-eligible properties"):
        build_egab_lite_startup_belief(
            task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
        )


def test_egab_lite_abstains_on_only_near_neutral_properties() -> None:
    prior = _prior(3)
    for row in prior["properties"]:
        row["prior_probability"] = 0.55

    with pytest.raises(ValueError, match="no sampling-eligible properties"):
        build_egab_lite_startup_belief(
            task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
        )


def test_egab_lite_includes_a_property_exactly_at_the_information_threshold() -> None:
    prior = _prior(3)
    for row in prior["properties"]:
        row["prior_probability"] = 0.55
    prior["properties"][0]["prior_probability"] = 0.6

    belief = build_egab_lite_startup_belief(
        task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
    )

    assert [row["property_id"] for row in belief["properties"]] == ["Z001"]


def test_egab_lite_allows_an_explicit_empty_counterevidence_list() -> None:
    prior = _prior(3)
    prior["properties"][0]["counterevidence_ids"] = []

    belief = build_egab_lite_startup_belief(
        task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
    )

    assert belief["properties"][0]["supporting_evidence"]
    assert belief["properties"][0]["counterevidence"] == []


def test_egab_lite_rejects_route_directives_in_a_precompiled_prior() -> None:
    prior = _prior(3)
    for row in prior["properties"]:
        row["sampling_eligible"] = False
    prior["sampling_eligible_property_count"] = 0
    prior["prior_readiness"] = "abstain"
    prior["properties"][0]["proposition"] = "You should implement normalization first."

    with pytest.raises(ValueError, match="route-directive"):
        build_egab_lite_startup_belief(
            task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
        )


def test_egab_lite_rejects_algorithm_specific_properties() -> None:
    prior = _prior(3)
    for row in prior["properties"]:
        row["sampling_eligible"] = False
    prior["sampling_eligible_property_count"] = 0
    prior["prior_readiness"] = "abstain"
    prior["properties"][0]["proposition"] = (
        "Logistic regression is the strongest method for this task."
    )

    with pytest.raises(ValueError, match="algorithm-specific"):
        build_egab_lite_startup_belief(
            task_id="fixture-task", arm="EGAB_LITE", latent_prior=prior
        )
