from math import isclose

import pytest

from scripts.bayesian_prior import build_bayesian_prior_fields, uniform_prior_projection


def routes() -> list[dict[str, object]]:
    return [
        {"route_id": "R1", "role": "candidate", "evidence_ids": ["E1"]},
        {"route_id": "R2", "role": "candidate", "evidence_ids": ["E2"]},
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
            "route_id": "R2",
            "task_relevance": 0.5,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": -0.5,
        },
    ]


def test_supported_route_receives_more_prior_mass() -> None:
    result = build_bayesian_prior_fields(routes(), assessments())
    compiled = result["routes"]
    assert isinstance(compiled, list)
    probabilities = {row["route_id"]: row["prior_probability"] for row in compiled}

    assert probabilities["R1"] > probabilities["R2"]
    assert isclose(sum(probabilities.values()), 1.0, abs_tol=1e-12)
    assert 0.0 <= result["prior_strength"] <= 0.8


def test_sparse_assessment_shrinks_toward_uniform() -> None:
    result = build_bayesian_prior_fields(routes(), assessments()[:1])
    compiled = result["routes"]
    assert isinstance(compiled, list)

    assert result["prior_strength"] < 0.8
    assert all(0.0 < row["prior_probability"] < 1.0 for row in compiled)


def test_unknown_evidence_or_route_is_rejected() -> None:
    broken = assessments()
    broken[0]["route_id"] = "R404"

    with pytest.raises(ValueError, match="unknown route_id"):
        build_bayesian_prior_fields(routes(), broken)


def test_evidence_must_be_declared_by_assessed_route() -> None:
    broken = assessments()
    broken[0]["evidence_id"] = "E2"

    with pytest.raises(ValueError, match="unknown evidence-to-route assessment pair"):
        build_bayesian_prior_fields(routes(), broken)


def test_duplicate_evidence_route_assessment_is_rejected() -> None:
    duplicated = assessments()
    duplicated.append(dict(duplicated[0]))

    with pytest.raises(ValueError, match="duplicate evidence-to-route assessment pair"):
        build_bayesian_prior_fields(routes(), duplicated)


def test_at_least_two_actionable_routes_are_required() -> None:
    with pytest.raises(ValueError, match="at least two actionable routes"):
        build_bayesian_prior_fields(routes()[:1], assessments()[:1])


def test_uniform_projection_preserves_routes_and_removes_information() -> None:
    prior = {
        "contract_version": "egab.bayesian_prior.v1",
        "prior_kind": "evidence_conditioned",
        "prior_strength": 0.5,
        "prior_entropy": 0.4,
        "routes": [
            {**routes()[0], "prior_log_score": 1.0, "prior_probability": 0.8},
            {**routes()[1], "prior_log_score": 0.0, "prior_probability": 0.2},
        ],
    }

    projected = uniform_prior_projection(prior)
    projected_routes = projected["routes"]
    assert isinstance(projected_routes, list)

    assert projected["prior_kind"] == "uniform"
    assert projected["prior_strength"] == 0.0
    assert [row["prior_probability"] for row in projected_routes] == [0.5, 0.5]
    assert [row["route_id"] for row in projected_routes] == ["R1", "R2"]
    assert prior["routes"][0]["prior_probability"] == 0.8
