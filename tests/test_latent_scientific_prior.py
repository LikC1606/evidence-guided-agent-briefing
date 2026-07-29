from __future__ import annotations

import copy
import math

import pytest

from scripts.latent_scientific_prior import (
    LATENT_PRIOR_CANDIDATE_CONTRACT,
    LATENT_PRIOR_CONTRACT,
    compile_latent_scientific_prior,
    validate_latent_scientific_prior,
)
from scripts.task_prior_contracts import EVIDENCE_CONTRACT, TASK_CONTRACT


def task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": "fixture-task",
        "task_objective": "Reduce validation error.",
        "benchmark": "public fixture",
        "budget": "10 rounds",
        "known_baseline": "reference method",
        "reproduction_target": "match baseline",
        "primary_metrics": ["validation_error"],
        "secondary_metrics": [],
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["evaluator"],
        "forbidden_inputs": ["hidden labels"],
        "task_visible_local_files": ["program.md"],
        "source_constraints": ["public sources"],
        "available_capabilities": ["general-python"],
        "protected_edit_markers": ["evaluator"],
    }


def evidence() -> dict[str, object]:
    return {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": [
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "paper",
                "artifact": "parsed.md",
                "sha256": "a" * 64,
            }
        ],
        "evidence": [
            {
                "evidence_id": "E001",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "The residual terms have unequal scales.",
                "quote": "residual terms have unequal scales",
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 10,
                    "character_end": 43,
                },
                "task_relation": "The public task has multiple residual terms.",
                "route_implication": "This may affect observed optimization behavior.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "high",
            },
            {
                "evidence_id": "E002",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Scale imbalance was absent in one regime.",
                "quote": "scale imbalance was absent",
                "locator": {"artifact": "parsed.md", "character_start": 50, "character_end": 76},
                "task_relation": "The regime may overlap the public task.",
                "route_implication": "This is counterevidence about task applicability.",
                "limitations": ["The regime is not identical."],
                "review_status": "accepted",
                "confidence": "medium",
            },
        ],
    }


def candidate(count: int = 1) -> dict[str, object]:
    return {
        "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
        "properties": [
            {
                "property_id": f"Z{index:03d}",
                "property_type": "mechanism",
                "proposition": "Objective-term scale imbalance is active in the task.",
                "scope_conditions": ["multi-term objective", "short optimization budget"],
                "observable_implications": [
                    "Per-term gradient magnitudes differ systematically early in training."
                ],
                "evidence_assessments": [
                    {
                        "evidence_id": "E001",
                        "relevance": 0.8,
                        "scope_match": 0.75,
                        "directional_support": 1.0,
                    },
                    {
                        "evidence_id": "E002",
                        "relevance": 0.5,
                        "scope_match": 0.5,
                        "directional_support": -0.5,
                    },
                ],
            }
            for index in range(1, count + 1)
        ],
    }


def test_compiles_probability_over_latent_property_without_routes() -> None:
    result = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(), fixture_mode=True
    )

    row = result["properties"][0]
    contribution = row["source_contributions"][0]["log_evidence_contribution"]
    expected_probability = 1.0 / (1.0 + math.exp(-contribution))
    assert result["contract_version"] == LATENT_PRIOR_CONTRACT
    assert result["prior_timing"] == "startup_frozen"
    assert result["hypothesis_space"] == "open"
    assert row["prior_probability"] == pytest.approx(expected_probability)
    assert row["independent_source_count"] == 1
    assert row["sampling_eligible"] is True
    assert row["counterevidence_ids"] == ["E002"]
    serialized = repr(result).lower()
    for forbidden in ("route_id", "priority", "first_experiment", "intervention_dimension"):
        assert forbidden not in serialized
    assert validate_latent_scientific_prior(result, fixture_mode=True) == []


def test_compiles_from_controller_only_prior_context() -> None:
    contract = task_contract()
    contract["prior_context"] = {
        "timing": "frozen_before_first_attempt",
        "visibility": "controller_prior_compilation_only",
        "descriptors": ["controller-visible reference class"],
        "exchangeability_scope": "Matching public studies.",
        "excluded_information": ["endpoint outcomes"],
    }

    result = compile_latent_scientific_prior(
        contract, evidence(), candidate(), fixture_mode=True
    )

    assert result["task_id"] == "fixture-task"
    assert validate_latent_scientific_prior(result, fixture_mode=True) == []


def test_compiles_empty_prior_when_sources_only_establish_visible_task_facts() -> None:
    result = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(0)
    )

    assert result["properties"] == []
    assert result["property_count"] == 0
    assert result["sampling_eligible_property_count"] == 0
    assert result["prior_readiness"] == "abstain"
    assert validate_latent_scientific_prior(result) == []


def test_rejects_route_directives_and_unknown_evidence() -> None:
    directive = candidate()
    directive["properties"][0]["proposition"] = "You should implement normalization."
    with pytest.raises(ValueError, match="route-directive"):
        compile_latent_scientific_prior(
            task_contract(), evidence(), directive, fixture_mode=True
        )

    unknown = candidate()
    unknown["properties"][0]["evidence_assessments"][0]["evidence_id"] = "E999"
    with pytest.raises(ValueError, match="unknown evidence E999"):
        compile_latent_scientific_prior(
            task_contract(), evidence(), unknown, fixture_mode=True
        )


def test_rejects_realized_intervention_convention_as_latent_task_state() -> None:
    payload = candidate()
    payload["properties"][0]["proposition"] = (
        "The public training RUL labels use an early-life piecewise cap."
    )

    with pytest.raises(ValueError, match="intervention convention"):
        compile_latent_scientific_prior(
            task_contract(), evidence(), payload, fixture_mode=True
        )


def test_production_prior_allows_a_compact_property_set_and_is_order_stable() -> None:
    compact = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate()
    )
    assert compact["property_count"] == 1

    forward = candidate(3)
    reverse = copy.deepcopy(forward)
    reverse["properties"].reverse()
    first = compile_latent_scientific_prior(task_contract(), evidence(), forward)
    second = compile_latent_scientific_prior(task_contract(), evidence(), reverse)
    assert first == second


def test_high_confidence_property_without_counterevidence_is_conservatively_capped() -> None:
    payload = candidate(4)
    for row in payload["properties"]:
        for assessment in row["evidence_assessments"]:
            assessment.update(
                {"relevance": 1.0, "scope_match": 1.0, "directional_support": 1.0}
            )

    result = compile_latent_scientific_prior(
        task_contract(), evidence(), payload, kappa=4.0
    )

    assert all(row["prior_probability"] == 0.7 for row in result["properties"])
    assert all(
        row["uncapped_prior_probability"] > row["prior_probability"]
        for row in result["properties"]
    )
    assert all(
        "missing_explicit_counterevidence" in row["quality_gate_cap_reasons"]
        for row in result["properties"]
    )


def test_high_confidence_property_caps_weakly_scoped_counterevidence() -> None:
    payload = candidate(4)
    for row in payload["properties"]:
        row["evidence_assessments"][0].update(
            {"relevance": 1.0, "scope_match": 1.0, "directional_support": 1.0}
        )
        row["evidence_assessments"][1].update(
            {"relevance": 0.4, "scope_match": 0.4, "directional_support": -0.5}
        )

    result = compile_latent_scientific_prior(
        task_contract(), evidence(), payload, kappa=6.0
    )

    assert all(row["prior_probability"] == 0.7 for row in result["properties"])
    assert all(
        "missing_task_relevant_counterevidence" in row["quality_gate_cap_reasons"]
        for row in result["properties"]
    )


def test_high_confidence_property_caps_missing_repository_grounding() -> None:
    snapshot = copy.deepcopy(evidence())
    snapshot["sources"].append(
        {
            "source_id": "S002",
            "status": "retained",
            "acquisition_kind": "repository",
            "artifact": "repo",
            "sha256": "b" * 64,
        }
    )
    third = copy.deepcopy(snapshot["evidence"][0])
    third.update({"evidence_id": "E003", "quote": "another supporting observation"})
    snapshot["evidence"].append(third)
    payload = candidate(4)
    for row in payload["properties"]:
        row["evidence_assessments"][0].update(
            {"relevance": 1.0, "scope_match": 1.0, "directional_support": 1.0}
        )
        row["evidence_assessments"][1].update(
            {"relevance": 0.8, "scope_match": 0.8, "directional_support": -0.5}
        )
        row["evidence_assessments"].append(
            {
                "evidence_id": "E003",
                "relevance": 1.0,
                "scope_match": 1.0,
                "directional_support": 1.0,
            }
        )

    result = compile_latent_scientific_prior(
        task_contract(), snapshot, payload, kappa=4.0
    )

    assert all(row["prior_probability"] == 0.7 for row in result["properties"])
    assert all(
        "missing_task_repository_evidence" in row["quality_gate_cap_reasons"]
        for row in result["properties"]
    )


def test_same_source_excerpts_do_not_multiply_evidence_strength() -> None:
    snapshot = copy.deepcopy(evidence())
    duplicate = copy.deepcopy(snapshot["evidence"][0])
    duplicate.update({"evidence_id": "E003", "quote": "duplicate supporting excerpt"})
    snapshot["evidence"].append(duplicate)
    one = candidate()
    one["properties"][0]["evidence_assessments"] = one["properties"][0][
        "evidence_assessments"
    ][:1]
    repeated = copy.deepcopy(one)
    repeated["properties"][0]["evidence_assessments"].append(
        {
            "evidence_id": "E003",
            "relevance": 0.8,
            "scope_match": 0.75,
            "directional_support": 1.0,
        }
    )

    first = compile_latent_scientific_prior(
        task_contract(), evidence(), one, fixture_mode=True
    )
    second = compile_latent_scientific_prior(
        task_contract(), snapshot, repeated, fixture_mode=True
    )

    assert second["properties"][0]["independent_source_count"] == 1
    assert second["properties"][0]["effective_evidence"] <= 1.0
    assert second["properties"][0]["log_evidence"] == pytest.approx(
        first["properties"][0]["log_evidence"]
    )


def test_near_neutral_probability_does_not_change_generic_sampling_semantics() -> None:
    result = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(3)
    )

    assert result["compiler"]["minimum_independent_sources_for_sampling"] == 1
    assert result["compiler"]["quality_gates_enforced"] is True
    assert result["prior_readiness"] == "ready"
    assert result["sampling_eligible_property_count"] == 3
    assert all(row["sampling_eligible"] for row in result["properties"])
    assert all(0.5 < row["prior_probability"] < 0.7 for row in result["properties"])


def test_non_neutral_single_source_property_remains_sampleable() -> None:
    result = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(3), kappa=4.0
    )

    assert result["prior_readiness"] == "ready"
    assert result["sampling_eligible_property_count"] == 3
    assert all(row["sampling_eligible"] for row in result["properties"])
