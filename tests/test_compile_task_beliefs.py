from __future__ import annotations

import copy
import math

import pytest

from scripts.compile_task_beliefs import compile_task_beliefs, initial_belief_state
from scripts.task_belief_contracts import CLAIMS_CONTRACT, STATE_CONTRACT, canonical_sha256
from scripts.task_prior_contracts import EVIDENCE_CONTRACT, TASK_CONTRACT


def task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": "opt-for-pinns",
        "task_objective": "Improve PINN schedules.",
        "benchmark": "optimizer selection",
        "budget": "8 rounds",
        "known_baseline": "L-BFGS",
        "reproduction_target": "match baseline",
        "primary_metrics": ["validation_l2re"],
        "secondary_metrics": [],
        "allowed_edits": ["repo/method.py"],
        "forbidden_edits": ["evaluator"],
        "forbidden_inputs": ["hidden metrics"],
        "task_visible_local_files": ["program.md"],
        "source_constraints": ["public sources"],
        "available_capabilities": ["loss:residual-normalization"],
        "protected_edit_markers": ["num_layers", "num_neurons"],
    }


def evidence(*, confidence: str = "high") -> dict[str, object]:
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
                "claim": "Residual scales can be imbalanced.",
                "quote": "imbalanced gradient magnitudes across objectives",
                "locator": {"artifact": "parsed.md", "character_start": 10, "character_end": 58},
                "task_relation": "The task optimizes a multi-term PINN objective.",
                "route_implication": "Normalization is testable.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": confidence,
            }
        ],
    }


def candidate(count: int = 1) -> dict[str, object]:
    return {
        "contract_version": "egab.task_belief_candidate.v1",
        "claims": [
            {
                "claim_id": f"C{index:03d}",
                "claim_role": "mechanism_prior",
                "statement": "Residual-scale imbalance is an optimization bottleneck.",
                "scope_conditions": ["PINN", "short budget"],
                "predicted_observation": "Residual normalization decreases validation L2RE.",
                "metric_direction": "decrease",
                "required_capabilities": ["loss:residual-normalization"],
                "intervention_dimension": "loss_scaling",
                "forbidden_edit_markers": ["num_layers", "num_neurons"],
                "evidence_assessments": [
                    {
                        "evidence_id": "E001",
                        "relevance": 0.8,
                        "scope_match": 0.75,
                        "directional_support": 1.0,
                    }
                ],
            }
            for index in range(1, count + 1)
        ],
    }


def test_compiler_builds_conservative_claim_prior() -> None:
    result = compile_task_beliefs(task_contract(), evidence(), candidate(), fixture_mode=True)
    claim = result["claims"][0]
    weight = 0.8 * 0.8 * 0.75
    score = weight / (1.0 + weight)
    assert result["contract_version"] == CLAIMS_CONTRACT
    assert claim["claim_role"] == "mechanism_prior"
    assert claim["source_reliability"] == pytest.approx(0.8)
    assert claim["evidence_weight_sum"] == pytest.approx(weight)
    assert claim["claim_score"] == pytest.approx(score)
    assert claim["initial_task_applicability"] == pytest.approx(
        min(0.75, max(0.25, 1 / (1 + math.exp(-score))))
    )
    assert claim["required_capabilities"] == ["loss:residual-normalization"]
    assert claim["intervention_dimension"] == "loss_scaling"
    assert claim["forbidden_edit_markers"] == ["num_layers", "num_neurons"]
    assert claim["source_locators"] == [
        {
            "source_id": "S001",
            "evidence_id": "E001",
            "path": "sources/S001/parsed.md",
            "locator": "characters 10:58",
        }
    ]


def test_compiler_rejects_unknown_claim_role() -> None:
    proposal = candidate()
    proposal["claims"][0]["claim_role"] = "route"

    with pytest.raises(ValueError, match="claim_role"):
        compile_task_beliefs(
            task_contract(), evidence(), proposal, fixture_mode=True
        )


def test_compiler_requires_task_id_for_new_mode() -> None:
    contract = task_contract()
    contract.pop("task_id")
    with pytest.raises(ValueError, match="task_contract.task_id"):
        compile_task_beliefs(contract, evidence(), candidate(), fixture_mode=True)


def test_no_applicable_evidence_yields_neutral_prior() -> None:
    proposal = candidate()
    assessment = proposal["claims"][0]["evidence_assessments"][0]
    assessment["relevance"] = 0.0
    result = compile_task_beliefs(task_contract(), evidence(), proposal, fixture_mode=True)
    assert result["claims"][0]["initial_task_applicability"] == 0.5


def test_conflicting_evidence_moves_prior_toward_neutral() -> None:
    snapshot = evidence()
    opposite = copy.deepcopy(snapshot["evidence"][0])
    opposite["evidence_id"] = "E002"
    opposite["quote"] = "normalization did not improve the target"
    snapshot["evidence"].append(opposite)
    proposal = candidate()
    proposal["claims"][0]["evidence_assessments"].append(
        {
            "evidence_id": "E002",
            "relevance": 0.8,
            "scope_match": 0.75,
            "directional_support": -1.0,
        }
    )
    result = compile_task_beliefs(task_contract(), snapshot, proposal, fixture_mode=True)
    assert result["claims"][0]["claim_score"] == pytest.approx(0.0)
    assert result["claims"][0]["initial_task_applicability"] == pytest.approx(0.5)


def test_compiler_rejects_unknown_duplicate_and_nonfinite_assessments() -> None:
    unknown = candidate()
    unknown["claims"][0]["evidence_assessments"][0]["evidence_id"] = "E999"
    with pytest.raises(ValueError, match="unknown evidence E999"):
        compile_task_beliefs(task_contract(), evidence(), unknown, fixture_mode=True)
    duplicate = candidate()
    duplicate["claims"][0]["evidence_assessments"].append(
        copy.deepcopy(duplicate["claims"][0]["evidence_assessments"][0])
    )
    with pytest.raises(ValueError, match="duplicate claim-evidence pair"):
        compile_task_beliefs(task_contract(), evidence(), duplicate, fixture_mode=True)
    nonfinite = candidate()
    nonfinite["claims"][0]["evidence_assessments"][0]["scope_match"] = math.nan
    with pytest.raises(ValueError, match="scope_match"):
        compile_task_beliefs(task_contract(), evidence(), nonfinite, fixture_mode=True)


def test_compiler_enforces_production_claim_count_and_input_immutability() -> None:
    contract = task_contract()
    snapshot = evidence(confidence="medium")
    proposal = candidate(5)
    originals = copy.deepcopy((contract, snapshot, proposal))
    result = compile_task_beliefs(contract, snapshot, proposal)
    assert len(result["claims"]) == 5
    assert all(row["source_reliability"] == 0.6 for row in result["claims"])
    assert (contract, snapshot, proposal) == originals
    with pytest.raises(ValueError, match="5 to 10"):
        compile_task_beliefs(task_contract(), evidence(), candidate(1))


def test_compiler_output_is_stable_under_claim_ordering() -> None:
    forward = candidate(5)
    reverse = copy.deepcopy(forward)
    reverse["claims"].reverse()
    first = compile_task_beliefs(task_contract(), evidence(), forward)
    second = compile_task_beliefs(task_contract(), evidence(), reverse)
    assert first == second
    assert canonical_sha256(first) == canonical_sha256(second)


def test_initial_state_freezes_reliability_and_claim_hash() -> None:
    claims = compile_task_beliefs(task_contract(), evidence(), candidate(5))
    state = initial_belief_state(claims)
    assert state["contract_version"] == STATE_CONTRACT
    assert state["round"] == 0
    assert state["claims_sha256"] == canonical_sha256(claims)
    assert state["previous_state_sha256"] is None
    assert state["claims"][0] == {
        "claim_id": "C001",
        "source_reliability": 0.8,
        "task_applicability": claims["claims"][0]["initial_task_applicability"],
        "update_count": 0,
    }
