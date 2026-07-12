import copy

import pytest

from scripts.generate_route_probe_matrix import build_route_probe_matrix


def prior() -> dict[str, object]:
    return {
        "contract_version": "egab.bayesian_prior.v2",
        "routes": [
            {"route_id": "R2", "role": "fallback", "title": "Second", "prior_probability": 0.3},
            {"route_id": "R1", "role": "candidate", "title": "First", "prior_probability": 0.7},
        ],
    }


def build(**overrides):
    arguments = {
        "task_id": "fixture-task",
        "seeds": [11, 22],
        "budget": 3,
        "evaluator_sha256": "a" * 64,
        "prior_canonical_sha256": "b" * 64,
        "artifact_bundle_sha256": "c" * 64,
    }
    arguments.update(overrides)
    return build_route_probe_matrix(prior(), **arguments)


def test_matrix_has_one_isolated_zero_retry_job_per_route_and_seed() -> None:
    matrix = build()

    assert matrix["contract_version"] == "egab.route_probe_manifest.v1"
    assert matrix["task_id"] == "fixture-task"
    assert matrix["probe_budget"] == 3
    assert matrix["probe_seeds"] == [11, 22]
    assert matrix["evaluator_sha256"] == "a" * 64
    assert matrix["prior_canonical_sha256"] == "b" * 64
    assert matrix["artifact_bundle_sha256"] == "c" * 64
    assert [(job["route_id"], job["seed"]) for job in matrix["jobs"]] == [
        ("R1", 11), ("R1", 22), ("R2", 11), ("R2", 22)
    ]
    assert all(job["budget"] == 3 for job in matrix["jobs"])
    assert all(job["automatic_retry"] is False for job in matrix["jobs"])
    assert all(job["downstream_mount_allowed"] is False for job in matrix["jobs"])
    assert all(job["mounted_artifacts"] == [] for job in matrix["jobs"])
    assert matrix["probe_outputs_may_enter_prior"] is False
    assert matrix["probe_outputs_may_enter_downstream_context"] is False


def test_builder_is_deterministic_and_does_not_mutate_prior() -> None:
    payload = prior()
    original = copy.deepcopy(payload)
    kwargs = {
        "task_id": "fixture-task", "seeds": [22, 11], "budget": 1,
        "evaluator_sha256": "a" * 64, "prior_canonical_sha256": "b" * 64,
        "artifact_bundle_sha256": "c" * 64,
    }

    first = build_route_probe_matrix(payload, **kwargs)
    second = build_route_probe_matrix(payload, **kwargs)

    assert first == second
    assert payload == original
    assert first["probe_seeds"] == [11, 22]


@pytest.mark.parametrize(
    ("prior_mutation", "overrides", "expected"),
    [
        (lambda value: value.update(contract_version="egab.bayesian_prior.v1"), {}, "v2"),
        (lambda value: value.update(routes=[]), {}, "routes"),
        (lambda value: value["routes"][1].update(route_id="R2"), {}, "duplicate route_id"),
        (lambda value: None, {"seeds": [11, 11]}, "duplicate probe seeds"),
        (lambda value: None, {"seeds": []}, "probe seeds"),
        (lambda value: None, {"budget": 0}, "budget"),
        (lambda value: None, {"evaluator_sha256": "bad"}, "evaluator_sha256"),
        (lambda value: None, {"prior_canonical_sha256": "bad"}, "prior_canonical_sha256"),
        (lambda value: None, {"artifact_bundle_sha256": "bad"}, "artifact_bundle_sha256"),
    ],
)
def test_invalid_probe_contract_is_rejected(prior_mutation, overrides, expected: str) -> None:
    payload = prior()
    prior_mutation(payload)
    arguments = {
        "task_id": "fixture-task", "seeds": [11, 22], "budget": 3,
        "evaluator_sha256": "a" * 64, "prior_canonical_sha256": "b" * 64,
        "artifact_bundle_sha256": "c" * 64,
        **overrides,
    }

    with pytest.raises(ValueError, match=expected):
        build_route_probe_matrix(payload, **arguments)
