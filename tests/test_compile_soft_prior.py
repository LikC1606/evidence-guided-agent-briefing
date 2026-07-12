import copy
import math

import pytest

from scripts.compile_soft_prior import (
    compile_bayesian_prior,
    compile_soft_prior,
    compile_theory_aligned_prior,
    render_prior_markdown,
)
from scripts.task_prior_contracts import (
    validate_bayesian_prior,
    validate_bayesian_prior_v2,
)


def task_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_objective": "Improve score",
        "benchmark": "fixture",
        "primary_metrics": ["score"],
        "secondary_metrics": [],
        "allowed_edits": ["model.py"],
        "forbidden_edits": ["evaluator.py"],
        "budget": "fixed",
        "known_baseline": "official baseline",
        "reproduction_target": "match within tolerance",
        "task_visible_local_files": ["model.py"],
        "source_constraints": ["public sources"],
        "forbidden_inputs": ["current-run endpoints", "hidden evaluator state"],
    }


def evidence_snapshot() -> dict[str, object]:
    return {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": [
            {
                "source_id": "S1",
                "status": "retained",
                "sha256": "a" * 64,
                "artifact": "parsed.md",
            }
        ],
        "evidence": [
            {
                "evidence_id": "E-1",
                "source_id": "S1",
                "evidence_kind": "fact",
                "claim": "Feature scaling improves score in the reported setting.",
                "quote": "Feature scaling improves score.",
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": 31,
                },
                "task_relation": "Direct",
                "route_implication": "Route one",
                "limitations": ["The source uses another backbone."],
                "confidence": "high",
                "review_status": "accepted",
            },
            {
                "evidence_id": "E-2",
                "source_id": "S1",
                "evidence_kind": "inference",
                "claim": "The effect may transfer to this task.",
                "quote": "",
                "locator": {"artifact": "parsed.md"},
                "task_relation": "Indirect",
                "route_implication": "Route two",
                "limitations": ["Transfer is unverified."],
                "confidence": "medium",
                "review_status": "accepted",
            },
        ],
    }


def route(route_id: str, priority: int, role: str, evidence_ids: list[str]) -> dict[str, object]:
    return {
        "route_id": route_id,
        "role": role,
        "title": f"Route {route_id}",
        "priority": priority,
        "hypothesis": f"{route_id} improves the score.",
        "mechanism": f"{route_id} changes one bounded mechanism.",
        "evidence_ids": evidence_ids,
        "assumptions": ["The editable surface exists."],
        "first_experiment": {
            "change": f"Apply {route_id} only",
            "fixed_conditions": ["seed", "budget"],
            "metrics": ["score"],
        },
        "success_signal": "Score improves over baseline.",
        "failure_signal": "Score is unchanged or worse.",
        "pivot": "Revert and test the next mechanism-distinct route.",
        "estimated_cost": "low",
        "confidence": "medium",
        "advisory": True,
    }


def test_compile_preserves_multiple_routes_without_global_mandate() -> None:
    evidence = evidence_snapshot()
    candidate = {
        "task_objective": "Improve score",
        "routes": [
            route("R2", 2, "candidate", ["E-2"]),
            route("R1", 1, "baseline", ["E-1"]),
        ],
        "uncertainties": ["Transfer is uncertain."],
    }

    prior = compile_soft_prior(task_contract(), evidence, candidate)
    markdown = render_prior_markdown(prior, evidence)

    assert [row["route_id"] for row in prior["routes"]] == ["R1", "R2"]
    assert "This prior is advisory" in markdown
    assert "must use R1" not in markdown.lower()
    assert "`E-1`" in markdown and "`E-2`" in markdown
    facts = markdown.split("## Evidence-Backed Facts", 1)[1].split(
        "## Task-Specific Inferences and Proposals", 1
    )[0]
    assert "Feature scaling improves score in the reported setting." in facts
    assert "The effect may transfer to this task." not in facts


def test_compile_rejects_route_with_unresolved_evidence() -> None:
    candidate = {
        "routes": [route("R1", 1, "candidate", ["E-404"])],
        "uncertainties": [],
    }
    with pytest.raises(ValueError, match="unresolved evidence"):
        compile_soft_prior(task_contract(), evidence_snapshot(), candidate)


def test_compile_allows_conservative_empty_portfolio() -> None:
    candidate = {
        "routes": [],
        "uncertainties": ["No retained evidence supports an implementation route."],
    }
    prior = compile_soft_prior(task_contract(), evidence_snapshot(), candidate)
    markdown = render_prior_markdown(prior, evidence_snapshot())
    assert prior["routes"] == []
    assert "No evidence-supported route was compiled." in markdown
    assert "No retained evidence supports an implementation route." in markdown


def test_render_rejects_evidence_snapshot_different_from_compiled_prior() -> None:
    evidence = evidence_snapshot()
    prior = compile_soft_prior(
        task_contract(),
        evidence,
        {"routes": [route("R1", 1, "baseline", ["E-1"])], "uncertainties": []},
    )
    changed = {**evidence, "sources": [{**evidence["sources"][0], "sha256": "b" * 64}]}
    with pytest.raises(ValueError, match="evidence snapshot hash mismatch"):
        render_prior_markdown(prior, changed)


def bayesian_candidate() -> dict[str, object]:
    return {
        "routes": [
            route("R1", 1, "candidate", ["E-1"]),
            route("R2", 2, "fallback", ["E-2"]),
        ],
        "route_evidence_assessments": [
            {
                "evidence_id": "E-1",
                "route_id": "R1",
                "task_relevance": 1.0,
                "source_reliability": 1.0,
                "applicability": 1.0,
                "directional_support": 1.0,
            },
            {
                "evidence_id": "E-2",
                "route_id": "R2",
                "task_relevance": 0.6,
                "source_reliability": 0.8,
                "applicability": 0.5,
                "directional_support": -0.5,
            },
        ],
        "uncertainties": ["Transfer remains uncertain."],
    }


def test_compile_bayesian_prior_normalizes_and_renders_probabilities() -> None:
    evidence = evidence_snapshot()

    prior = compile_bayesian_prior(task_contract(), evidence, bayesian_candidate())
    markdown = render_prior_markdown(prior, evidence)

    assert prior["contract_version"] == "egab.bayesian_prior.v1"
    assert prior["prior_kind"] == "evidence_conditioned"
    assert sum(row["prior_probability"] for row in prior["routes"]) == pytest.approx(1.0)
    assert [row["role"] for row in prior["routes"]] == ["candidate", "fallback"]
    assert "Prior kind: `evidence_conditioned`" in markdown
    assert "Prior probability:" in markdown
    assert "Generated once before task-local execution" in markdown


def test_compile_bayesian_prior_rejects_unresolved_evidence() -> None:
    candidate = bayesian_candidate()
    candidate["routes"][0]["evidence_ids"] = ["E-404"]
    candidate["route_evidence_assessments"][0]["evidence_id"] = "E-404"

    with pytest.raises(ValueError, match="unresolved evidence"):
        compile_bayesian_prior(task_contract(), evidence_snapshot(), candidate)


def test_compile_theory_aligned_prior_exposes_transform_and_intermediates() -> None:
    evidence = evidence_snapshot()

    prior = compile_theory_aligned_prior(task_contract(), evidence, bayesian_candidate())
    markdown = render_prior_markdown(prior, evidence)

    assert prior["contract_version"] == "egab.bayesian_prior.v2"
    assert (
        prior["prior_transform"]["name"]
        == "reliability_weighted_gibbs_with_uniform_shrinkage"
    )
    assert prior["evidence_snapshot_sha256"]
    assert all("effective_evidence" in row for row in prior["routes"])
    assert "Raw Gibbs probability:" in markdown
    assert "Final prior probability:" in markdown


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        (lambda prior: prior["routes"][0].pop("effective_evidence"), "effective_evidence"),
        (
            lambda prior: prior["routes"][0].__setitem__("effective_evidence", math.inf),
            "effective_evidence",
        ),
        (lambda prior: prior["routes"][0].__setitem__("prior_probability", 0.1), "sum to one"),
        (lambda prior: prior.__setitem__("evidence_snapshot_sha256", "bad"), "sha256"),
    ],
)
def test_validate_theory_aligned_prior_rejects_invalid_contract(
    mutation, expected: str
) -> None:
    prior = compile_theory_aligned_prior(
        task_contract(), evidence_snapshot(), bayesian_candidate()
    )
    broken = copy.deepcopy(prior)
    mutation(broken)

    errors = validate_bayesian_prior_v2(broken, {"E-1", "E-2"})

    assert any(expected in error for error in errors)


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        (lambda prior: prior["routes"][0].__setitem__("prior_probability", math.inf), "finite"),
        (lambda prior: prior["routes"][0].__setitem__("prior_probability", 0.25), "sum to one"),
        (lambda prior: prior.__setitem__("prior_strength", 1.1), "prior_strength"),
    ],
)
def test_validate_bayesian_prior_rejects_invalid_probability_contract(
    mutation, expected: str
) -> None:
    prior = compile_bayesian_prior(task_contract(), evidence_snapshot(), bayesian_candidate())
    broken = copy.deepcopy(prior)
    mutation(broken)

    errors = validate_bayesian_prior(broken, {"E-1", "E-2"})

    assert any(expected in error for error in errors)
