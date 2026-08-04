from __future__ import annotations

import copy

import pytest

from scripts.multiv1_prior import (
    MULTIV1_CANDIDATE_CONTRACT,
    MULTIV1_PORTFOLIO_CONTRACT,
    compile_multiv1_prior_portfolio,
    render_multiv1_prior_markdown,
    validate_multiv1_candidate,
    validate_multiv1_portfolio,
)
from scripts.task_prior_contracts import EVIDENCE_CONTRACT, TASK_CONTRACT


def task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": "multiv1-fixture",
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
                "claim": "Scale imbalance can occur.",
                "quote": "scale imbalance can occur",
                "locator": {"artifact": "parsed.md", "character_start": 0, "character_end": 24},
                "task_relation": "The task has multiple terms.",
                "route_implication": "The observation may affect task interpretation.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "high",
            },
            {
                "evidence_id": "E002",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "The effect varies by regime.",
                "quote": "the effect varies by regime",
                "locator": {"artifact": "parsed.md", "character_start": 25, "character_end": 53},
                "task_relation": "The task regime may be uncertain.",
                "route_implication": "The observation supports retaining uncertainty.",
                "limitations": ["The fixture is not the target benchmark."],
                "review_status": "accepted",
                "confidence": "medium",
            },
        ],
    }


def property_row(
    property_id: str,
    evidence_id: str = "E001",
    observable: str | None = None,
) -> dict[str, object]:
    return {
        "property_id": property_id,
        "property_type": "mechanism",
        "proposition": f"Latent condition {property_id} is active in the task.",
        "scope_conditions": ["public task regime"],
        "observable_implications": [
            observable or f"Public diagnostic {property_id} changes under the condition."
        ],
        "evidence_assessments": [
            {
                "evidence_id": evidence_id,
                "relevance": 0.8,
                "scope_match": 0.75,
                "directional_support": 0.6,
            }
        ],
    }


def candidate() -> dict[str, object]:
    return {
        "contract_version": MULTIV1_CANDIDATE_CONTRACT,
        "task_id": "multiv1-fixture",
        "uncertainties": ["The two mechanisms may overlap."],
        "candidates": [
            {
                "prior_id": "P001",
                "title": "Mechanism A",
                "rationale": "One source-grounded framing.",
                "uncertainties": [],
                "properties": [property_row("Z001")],
            },
            {
                "prior_id": "P002",
                "title": "Mechanism B",
                "rationale": "A distinct source-grounded framing.",
                "uncertainties": ["Scope transfer is uncertain."],
                "properties": [property_row("Z002", "E002")],
            },
        ],
    }


def test_multiv1_compiles_distinct_prior_candidates() -> None:
    portfolio = compile_multiv1_prior_portfolio(
        task_contract(), evidence(), candidate(), fixture_mode=True
    )

    assert portfolio["contract_version"] == MULTIV1_PORTFOLIO_CONTRACT
    assert portfolio["candidate_count"] == 2
    assert portfolio["admissible_candidate_count"] == 2
    assert portfolio["prior_readiness"] == "ready"
    assert validate_multiv1_portfolio(portfolio, evidence_snapshot=evidence()) == []
    rendered = render_multiv1_prior_markdown(portfolio)
    assert "EGAB MULTIV1 Multi-Prior Portfolio" in rendered
    assert "Mechanism A" in rendered and "Mechanism B" in rendered
    assert "mandatory action" in rendered
    assert "never as model, feature, prediction, or ensemble weights" in rendered
    assert "Preserve the best valid incumbent" in rendered


def test_multiv1_rejects_one_candidate() -> None:
    payload = candidate()
    payload["candidates"] = payload["candidates"][:1]
    errors = validate_multiv1_candidate(payload)
    assert errors
    assert "2 to 5" in errors[0]


def test_multiv1_rejects_duplicate_property_portfolios() -> None:
    payload = candidate()
    duplicate = copy.deepcopy(payload["candidates"][0])
    duplicate["prior_id"] = "P003"
    payload["candidates"].append(duplicate)
    errors = validate_multiv1_candidate(payload)
    assert errors == ["MULTIV1 candidates must have distinct property portfolios"]


def test_multiv1_rejects_candidates_without_separating_observations() -> None:
    payload = candidate()
    shared = "The same public diagnostic changes under either condition."
    payload["candidates"][0]["properties"][0]["observable_implications"] = [shared]
    payload["candidates"][1]["properties"][0]["observable_implications"] = [shared]
    errors = validate_multiv1_candidate(payload)
    assert errors == [
        "candidate P001 needs at least one decision-separating observable implication"
    ]


def test_multiv1_rejects_single_candidate_portfolio_at_compile_time() -> None:
    payload = candidate()
    payload["candidates"] = payload["candidates"][:1]
    with pytest.raises(ValueError, match="2 to 5"):
        compile_multiv1_prior_portfolio(
            task_contract(), evidence(), payload, fixture_mode=True
        )
