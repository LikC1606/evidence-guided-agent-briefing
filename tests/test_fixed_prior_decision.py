from __future__ import annotations

import copy

import pytest

from scripts.fixed_prior_decision import (
    DECISION_BRIDGE_CONTRACT,
    build_factor_decision_bridge,
    validate_factor_decision_bridge,
)
from scripts.latent_scientific_prior import compile_latent_scientific_prior
from test_latent_scientific_prior import candidate, evidence, task_contract


def _valid_latent(probabilities: list[float]) -> dict[str, object]:
    latent = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(len(probabilities)), fixture_mode=True
    )
    for row, probability in zip(
        latent["properties"], probabilities, strict=True
    ):
        row["prior_probability"] = probability
        row["uncapped_prior_probability"] = probability
        row["uncertainty"] = 1.0 - abs(2.0 * probability - 1.0)
    return latent


def _rows() -> list[dict[str, object]]:
    return [
        {
            "property_id": f"Z{index:03d}",
            "utility_if_true": (
                f"Hypotheses representing conditional structure {index} have higher expected utility."
            ),
            "utility_if_false": (
                f"Added conditional structure {index} risks variance without compensating fit."
            ),
            "discriminating_observation": (
                f"Held-out residual grouping {index} changes under the structural intervention."
            ),
        }
        for index in range(1, 4)
    ]


def test_builds_open_decision_bridge_without_candidate_methods() -> None:
    latent = _valid_latent([0.7, 0.35])

    bridge = build_factor_decision_bridge(latent, _rows()[:2])

    assert bridge["contract_version"] == DECISION_BRIDGE_CONTRACT
    assert bridge["proposal_space"] == "open"
    assert bridge["candidate_set_defined"] is False
    assert bridge["factor_count"] == 2
    assert validate_factor_decision_bridge(bridge, latent_prior=latent) == []


def test_rejects_named_candidate_method_in_decision_bridge() -> None:
    latent = _valid_latent([0.7, 0.35])
    rows = _rows()[:2]
    rows[0]["utility_if_true"] = "A random forest has higher expected utility."

    with pytest.raises(ValueError, match="names a candidate method"):
        build_factor_decision_bridge(latent, rows)


def test_allows_descriptive_modal_language_but_rejects_action_directive() -> None:
    latent = _valid_latent([0.7, 0.35])
    rows = _rows()[:2]
    rows[0]["utility_if_false"] = (
        "Any remaining value must arise from a different task condition."
    )

    bridge = build_factor_decision_bridge(latent, rows)
    assert bridge["factors"][0]["utility_if_false"].endswith("task condition.")

    rows[0]["utility_if_false"] = "A downstream agent must use one selected method."
    with pytest.raises(ValueError, match="route-directive"):
        build_factor_decision_bridge(latent, rows)


def test_rejects_identical_true_and_false_utility() -> None:
    latent = _valid_latent([0.7, 0.35])
    rows = _rows()[:2]
    rows[0]["utility_if_false"] = rows[0]["utility_if_true"]

    with pytest.raises(ValueError, match="do not separate utility"):
        build_factor_decision_bridge(latent, rows)


def test_bridge_hash_binding_detects_prior_change() -> None:
    latent = _valid_latent([0.7, 0.35])
    bridge = build_factor_decision_bridge(latent, _rows()[:2])
    changed = copy.deepcopy(latent)
    changed["properties"][0]["prior_probability"] = 0.65

    assert "factor decision bridge prior hash mismatch" in validate_factor_decision_bridge(
        bridge, latent_prior=changed
    )
