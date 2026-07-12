import copy
import math

import pytest

from scripts.theory_aligned_prior import (
    build_theory_aligned_prior_fields,
    permuted_prior_projection,
)


def routes() -> list[dict[str, object]]:
    return [
        {
            "route_id": "R1",
            "role": "candidate",
            "description": "Use the physics-informed route",
            "evidence_ids": ["E1", "E2"],
        },
        {
            "route_id": "R2",
            "role": "fallback",
            "description": "Use the generic optimization route",
            "evidence_ids": ["E3", "E4"],
        },
    ]


def assessments() -> list[dict[str, object]]:
    return [
        {
            "evidence_id": "E1",
            "route_id": "R1",
            "task_relevance": 1.0,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": 1.0,
        },
        {
            "evidence_id": "E2",
            "route_id": "R1",
            "task_relevance": 1.0,
            "source_reliability": 0.5,
            "applicability": 1.0,
            "directional_support": -1.0,
        },
        {
            "evidence_id": "E3",
            "route_id": "R2",
            "task_relevance": 1.0,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": -0.5,
        },
        {
            "evidence_id": "E4",
            "route_id": "R2",
            "task_relevance": 1.0,
            "source_reliability": 0.5,
            "applicability": 1.0,
            "directional_support": -0.5,
        },
    ]


def test_transform_separates_reliability_from_direction() -> None:
    result = build_theory_aligned_prior_fields(routes(), assessments())
    by_id = {row["route_id"]: row for row in result["routes"]}

    assert by_id["R1"]["reliability_weight_sum"] == pytest.approx(1.5)
    assert by_id["R1"]["weighted_directional_sum"] == pytest.approx(0.5)
    assert by_id["R1"]["route_log_evidence"] == pytest.approx(0.2)
    assert by_id["R1"]["prior_probability"] > by_id["R2"]["prior_probability"]
    assert sum(row["prior_probability"] for row in result["routes"]) == pytest.approx(1.0)
    assert result["prior_transform"] == {
        "name": "reliability_weighted_gibbs_with_uniform_shrinkage",
        "neutral_pseudocount": 1.0,
        "temperature": 1.0,
        "effective_evidence_target": 2.0,
        "maximum_strength": 0.8,
    }


def test_empty_evidence_is_uniform_with_zero_strength() -> None:
    result = build_theory_aligned_prior_fields(routes(), [])

    assert result["prior_strength"] == 0.0
    assert result["coverage"] == 0.0
    assert [row["prior_probability"] for row in result["routes"]] == [0.5, 0.5]


def test_sparse_evidence_has_less_strength_than_complete_evidence() -> None:
    sparse = build_theory_aligned_prior_fields(routes(), assessments()[:1])
    complete = build_theory_aligned_prior_fields(routes(), assessments())

    assert 0.0 < sparse["prior_strength"] < complete["prior_strength"]


def test_conflict_reduces_agreement_and_strength() -> None:
    agreed_rows = assessments()
    agreed_rows[1]["directional_support"] = 1.0
    conflicting = build_theory_aligned_prior_fields(routes(), assessments())
    agreed = build_theory_aligned_prior_fields(routes(), agreed_rows)

    assert conflicting["agreement"] < agreed["agreement"]
    assert conflicting["prior_strength"] < agreed["prior_strength"]


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda rows: rows.append(copy.deepcopy(rows[0])), "duplicate evidence-to-route"),
        (lambda rows: rows[0].update(route_id="R404"), "unknown route_id"),
        (lambda rows: rows[0].update(evidence_id="E404"), "unknown evidence-to-route"),
    ],
)
def test_invalid_assessment_pairs_are_rejected(mutation, message: str) -> None:
    rows = assessments()
    mutation(rows)

    with pytest.raises(ValueError, match=message):
        build_theory_aligned_prior_fields(routes(), rows)


def test_transform_does_not_mutate_inputs() -> None:
    route_rows = routes()
    assessment_rows = assessments()
    original_routes = copy.deepcopy(route_rows)
    original_assessments = copy.deepcopy(assessment_rows)

    build_theory_aligned_prior_fields(route_rows, assessment_rows)

    assert route_rows == original_routes
    assert assessment_rows == original_assessments


def test_permutation_is_deterministic_and_preserves_prior_invariants() -> None:
    prior = build_theory_aligned_prior_fields(routes(), assessments())
    first = permuted_prior_projection(prior, permutation_seed=17)
    second = permuted_prior_projection(prior, permutation_seed=17)

    assert first == second
    assert first["permutation_seed"] == 17
    assert set(first["permutation_mapping"]) == {"R1", "R2"}
    assert sorted(row["prior_probability"] for row in first["routes"]) == pytest.approx(
        sorted(row["prior_probability"] for row in prior["routes"])
    )
    assert first["prior_entropy"] == pytest.approx(prior["prior_entropy"])
    assert first["prior_strength"] == prior["prior_strength"]
    assert [row["description"] for row in first["routes"]] == [
        row["description"] for row in prior["routes"]
    ]
    original_top = max(prior["routes"], key=lambda row: row["prior_probability"])["route_id"]
    permuted_top = max(first["routes"], key=lambda row: row["prior_probability"])["route_id"]
    assert permuted_top != original_top
    assert math.isclose(
        sum(row["prior_probability"] for row in first["routes"]), 1.0, abs_tol=1e-12
    )
    assert prior.get("permutation_seed") is None
