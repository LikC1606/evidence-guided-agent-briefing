from __future__ import annotations

import pytest

from scripts.fixed_task_prior import (
    DECISION_FACTOR_PRIOR_CONTRACT,
    FACTOR_PRIOR_CONTRACT,
    assignment_specificity_diagnostics,
    build_task_start_prior,
    factor_text_sha256,
    prior_actionability_diagnostics,
    validate_task_start_prior,
)
from scripts.fixed_prior_decision import build_factor_decision_bridge
from test_fixed_prior_decision import _rows, _valid_latent


def _latent_prior(probabilities: list[float]) -> dict[str, object]:
    return {
        "contract_version": "egab.latent_scientific_prior.v2",
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": "a" * 64,
        "prior_timing": "startup_frozen",
        "hypothesis_space": "open",
        "latent_variable_semantics": "property_active_in_task",
        "compiler": {"model": "fixture"},
        "property_count": len(probabilities),
        "sampling_eligible_property_count": len(probabilities),
        "prior_readiness": "ready",
        "properties": [
            {
                "property_id": f"P{index:03d}",
                "property_type": "mechanism",
                "proposition": f"Mechanism {index} is active in this task.",
                "scope_conditions": ["The public task contract matches."],
                "observable_implications": [f"Observation {index} changes."],
                "source_ids": [f"S{index:03d}", f"S{index + 10:03d}"],
                "evidence_ids": [f"E{index:03d}"],
                "counterevidence_ids": [f"C{index:03d}"],
                "source_locators": [
                    {
                        "source_id": f"S{index:03d}",
                        "evidence_id": f"E{index:03d}",
                        "path": f"sources/S{index:03d}/parsed.md",
                        "locator": "characters 0:20",
                    }
                ],
                "source_reliability": 0.8,
                "source_contributions": [],
                "independent_source_count": 2,
                "effective_evidence": 1.0,
                "log_evidence": 0.5,
                "uncapped_prior_probability": probability,
                "prior_probability": probability,
                "quality_gate_cap_reasons": [],
                "uncertainty": 1.0 - abs(2.0 * probability - 1.0),
                "sampling_eligible": True,
            }
            for index, probability in enumerate(probabilities, start=1)
        ],
    }


def test_fixed_prior_projections_keep_factor_text_across_probability_controls() -> None:
    source = _latent_prior([0.7, 0.35, 0.52])

    uniform = build_task_start_prior(source, probability_mode="uniform")
    literature = build_task_start_prior(source, probability_mode="literature")
    permuted = build_task_start_prior(source, probability_mode="permuted")

    assert uniform["contract_version"] == FACTOR_PRIOR_CONTRACT
    assert literature["prior_timing"] == "task_start_frozen"
    assert literature["proposal_space"] == "open"
    assert literature["prior_readiness"] == "ready"
    assert literature["informative_factor_count"] == 2
    assert uniform["prior_readiness"] == "abstain"
    assert uniform["informative_factor_count"] == 0
    assert all(not row["informative"] for row in uniform["factors"])
    assert validate_task_start_prior(uniform) == []
    assert validate_task_start_prior(literature) == []
    assert validate_task_start_prior(permuted) == []
    assert factor_text_sha256(uniform) == factor_text_sha256(literature)
    assert factor_text_sha256(literature) == factor_text_sha256(permuted)
    assert [row["probability_true"] for row in uniform["factors"]] == [0.5] * 3
    assert [row["probability_true"] for row in literature["factors"]] == [
        0.7,
        0.35,
        0.52,
    ]
    assert [row["probability_true"] for row in permuted["factors"]] == [
        0.35,
        0.52,
        0.7,
    ]
    assert prior_actionability_diagnostics(literature)["status"] == "ready"
    for prior in (uniform, literature, permuted):
        assert all(
            row["probability_true"] + row["probability_false"] == 1.0
            for row in prior["factors"]
        )


def test_one_factor_can_support_main_probability_effect_but_not_permutation() -> None:
    prior = build_task_start_prior(
        _latent_prior([0.66]), probability_mode="literature"
    )

    assert prior["informative_factor_count"] == 1
    assert prior["prior_readiness"] == "ready"
    assert prior_actionability_diagnostics(prior)["status"] == "ready"
    specificity = assignment_specificity_diagnostics(prior)
    assert specificity["status"] == "abstain"
    assert "fewer_than_two_factors" in specificity["reasons"]
    assert validate_task_start_prior(prior) == []


def test_probability_effect_can_be_actionable_when_all_factors_are_on_one_side() -> None:
    prior = build_task_start_prior(
        _latent_prior([0.6047, 0.6845, 0.6168, 0.6773]),
        probability_mode="literature",
    )

    diagnostics = prior_actionability_diagnostics(prior)

    assert diagnostics["status"] == "ready"
    assert diagnostics["reasons"] == []
    assert diagnostics["crosses_neutral"] is False
    assert diagnostics["probability_spread"] < 0.15
    assert diagnostics["expected_state_disagreement_count"] > 0.5


def test_probability_effect_abstains_when_every_factor_is_too_neutral() -> None:
    prior = build_task_start_prior(
        _latent_prior([0.56, 0.56, 0.56, 0.56]),
        probability_mode="literature",
    )

    diagnostics = prior_actionability_diagnostics(prior)

    assert diagnostics["status"] == "abstain"
    assert diagnostics["expected_state_disagreement_count"] == pytest.approx(0.24)
    assert (
        "maximum_factor_distance_below_actionability_threshold"
        in diagnostics["reasons"]
    )


def test_fixed_prior_clips_false_certainty_and_requires_independent_sources() -> None:
    source = _latent_prior([0.95, 0.05, 0.7])
    source["properties"][2]["independent_source_count"] = 1

    prior = build_task_start_prior(source, probability_mode="literature")

    assert [row["probability_true"] for row in prior["factors"]] == [0.8, 0.2, 0.7]
    assert [row["informative"] for row in prior["factors"]] == [True, True, False]
    assert prior["informative_factor_count"] == 2
    assert prior["prior_readiness"] == "ready"


def test_permuted_prior_preserves_rounded_probability_multiset() -> None:
    source = _latent_prior(
        [0.6030158197981234, 0.5868367793844321, 0.5000000000000001]
    )

    literature = build_task_start_prior(source, probability_mode="literature")
    permuted = build_task_start_prior(source, probability_mode="permuted")
    literature_values = [
        row["probability_true"] for row in literature["factors"]
    ]
    permuted_values = [row["probability_true"] for row in permuted["factors"]]

    assert sorted(permuted_values) == sorted(literature_values)
    assert permuted_values != literature_values


def test_decision_prior_binds_algorithm_agnostic_state_utilities() -> None:
    source = _valid_latent([0.7, 0.35])
    bridge = build_factor_decision_bridge(source, _rows()[:2])

    prior = build_task_start_prior(
        source,
        probability_mode="literature",
        decision_bridge=bridge,
    )

    assert prior["contract_version"] == DECISION_FACTOR_PRIOR_CONTRACT
    assert len(prior["decision_bridge_sha256"]) == 64
    assert prior["factors"][0]["utility_if_true"]
    assert prior["factors"][0]["utility_if_false"]
    assert prior["factors"][0]["discriminating_observation"]
    assert validate_task_start_prior(prior) == []
