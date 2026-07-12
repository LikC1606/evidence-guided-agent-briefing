import pytest

from scripts.compile_soft_prior import compile_soft_prior, render_prior_markdown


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
