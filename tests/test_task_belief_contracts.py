from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from scripts.task_belief_contracts import (
    CLAIMS_CONTRACT,
    HYPOTHESIS_CONTRACT,
    OBSERVATION_CONTRACT,
    PACKET_CONTRACT,
    STATE_CONTRACT,
    UPDATE_CONTRACT,
    canonical_sha256,
    validate_belief_observation,
    validate_belief_packet,
    validate_belief_state,
    validate_belief_update,
    validate_claims_payload,
    validate_hypothesis_registration,
)


HEX = "a" * 64
ROOT = Path(__file__).resolve().parents[1]


def test_quality_gate_fields_are_published_in_json_schemas() -> None:
    claims = json.loads(
        (ROOT / "schemas" / "task_belief_claims.schema.json").read_text()
    )
    packet = json.loads(
        (ROOT / "schemas" / "task_belief_packet.schema.json").read_text()
    )
    experiment = json.loads(
        (ROOT / "schemas" / "task_belief_experiment.schema.json").read_text()
    )
    task = json.loads(
        (ROOT / "schemas" / "task_prior_task_contract.schema.json").read_text()
    )

    claim_properties = claims["properties"]["claims"]["items"]["properties"]
    claim_required = claims["properties"]["claims"]["items"]["required"]
    packet_properties = packet["properties"]["claims"]["items"]["properties"]
    hypothesis_properties = experiment["$defs"]["hypothesis"]["properties"]
    for field in (
        "required_capabilities",
        "intervention_dimension",
        "forbidden_edit_markers",
    ):
        assert field in claim_properties
        assert field in packet_properties
    assert "intervention_dimension" in hypothesis_properties
    assert "forbidden_edit_markers" in hypothesis_properties
    assert "available_capabilities" in task["properties"]
    assert "protected_edit_markers" in task["properties"]
    assert "prior_context" in task["properties"]
    assert claim_properties["claim_role"]["enum"] == [
        "mechanism_prior",
        "procedure_guardrail",
    ]
    assert "claim_role" not in claim_required


def test_prior_reranking_contracts_are_published_in_one_small_schema() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "prior_reranking.schema.json").read_text()
    )

    assert schema["$defs"]["native_hypotheses"]["properties"][
        "contract_version"
    ]["const"] == "egab.native_hypotheses.v2"
    assert schema["$defs"]["prior_scores"]["properties"]["contract_version"][
        "const"
    ] == "egab.prior_scores.v1"
    assert schema["$defs"]["prior_selection"]["properties"][
        "prior_weight"
    ]["const"] == 0.2


def test_open_prior_policy_trace_contract_does_not_define_candidates() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "open_prior_policy_trace.schema.json").read_text()
    )

    assert schema["properties"]["contract_version"]["const"] == (
        "egab.open_prior_policy_trace.v1"
    )
    assert schema["properties"]["proposal_space"]["const"] == "open"
    assert not any(
        "candidate" in key or "selection" in key
        for key in schema["properties"]
    )


def claim(claim_id: str = "C001") -> dict[str, object]:
    return {
        "claim_id": claim_id,
        "statement": "Residual-scale imbalance is an optimization bottleneck.",
        "scope_conditions": ["PINN", "short-budget optimization"],
        "predicted_observation": "Residual normalization decreases validation L2RE.",
        "metric_direction": "decrease",
        "source_ids": ["S001"],
        "evidence_ids": ["E001"],
        "source_locators": [
            {
                "source_id": "S001",
                "evidence_id": "E001",
                "path": "sources/S001/parsed.md",
                "locator": "Optimization stiffness",
            }
        ],
        "source_reliability": 0.8,
        "evidence_weight_sum": 0.6,
        "claim_score": 0.375,
        "initial_task_applicability": 0.6,
    }


def claims_payload(count: int = 5) -> dict[str, object]:
    return {
        "contract_version": CLAIMS_CONTRACT,
        "task_id": "opt-for-pinns",
        "evidence_snapshot_sha256": HEX,
        "claim_count": count,
        "compiler": {
            "transform": "evidence_weighted_task_applicability",
            "kappa": 1.0,
            "lower_prior": 0.25,
            "upper_prior": 0.75,
        },
        "claims": [claim(f"C{index:03d}") for index in range(1, count + 1)],
    }


def state_payload() -> dict[str, object]:
    claims = claims_payload()
    return {
        "contract_version": STATE_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 0,
        "claims_sha256": canonical_sha256(claims),
        "previous_state_sha256": None,
        "claims": [
            {
                "claim_id": row["claim_id"],
                "source_reliability": row["source_reliability"],
                "task_applicability": row["initial_task_applicability"],
                "update_count": 0,
            }
            for row in claims["claims"]
        ],
    }


def hypothesis_payload() -> dict[str, object]:
    return {
        "contract_version": HYPOTHESIS_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "hypothesis_id": "H001",
        "origin": "claim_linked",
        "statement": "Normalize residual terms before optimizer selection.",
        "family": "loss-scaling",
        "primary_claim_id": "C001",
        "predicted_direction": "decrease",
        "metric_key": "validation_l2re",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["repo/method.py"],
        "isolation_reason": "Only residual normalization changes.",
    }


def observation_payload() -> dict[str, object]:
    return {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "hypothesis_id": "H001",
        "primary_claim_id": "C001",
        "metric_key": "validation_l2re",
        "metric_before": 0.8,
        "metric_after": 0.7,
        "metric_direction": "decrease",
        "noise_threshold": 0.01,
        "normalization_scale": 0.1,
        "outcome_score": 1.0,
        "execution_status": "ok",
        "attributable": True,
        "metric_revealed_during_audit": False,
        "hypothesis_sha256": HEX,
        "attribution_audit_sha256": "b" * 64,
        "evaluator_sha256": "c" * 64,
    }


def test_contract_constants_are_versioned() -> None:
    assert CLAIMS_CONTRACT == "egab.task_belief_claims.v1"
    assert STATE_CONTRACT == "egab.task_belief_state.v1"
    assert PACKET_CONTRACT == "egab.task_belief_packet.v1"
    assert HYPOTHESIS_CONTRACT == "egab.hypothesis_registration.v1"
    assert OBSERVATION_CONTRACT == "egab.belief_observation.v1"
    assert UPDATE_CONTRACT == "egab.belief_update.v1"


def test_canonical_hash_is_order_independent_and_rejects_nonfinite_values() -> None:
    assert canonical_sha256({"a": 1, "b": 2}) == canonical_sha256({"b": 2, "a": 1})
    try:
        canonical_sha256({"bad": math.nan})
    except ValueError as error:
        assert "JSON" in str(error)
    else:
        raise AssertionError("nonfinite JSON must fail")


def test_claim_requires_falsifiable_prediction_and_sources() -> None:
    payload = claims_payload()
    payload["claims"][0]["predicted_observation"] = ""
    assert validate_claims_payload(payload) == [
        "claim C001 predicted_observation must be non-empty"
    ]


def test_claim_role_is_optional_for_legacy_payloads_but_validated_when_present() -> None:
    legacy = claims_payload()
    assert validate_claims_payload(legacy) == []

    current = claims_payload()
    current["claims"][0]["claim_role"] = "procedure_guardrail"
    assert validate_claims_payload(current) == []

    invalid = claims_payload()
    invalid["claims"][0]["claim_role"] = "route"
    assert validate_claims_payload(invalid) == [
        "claim C001 claim_role must be mechanism_prior or procedure_guardrail"
    ]


def test_claim_contract_requires_five_to_ten_unique_atomic_claims() -> None:
    assert validate_claims_payload(claims_payload(4)) == ["claims must contain 5 to 10 records"]
    assert validate_claims_payload(claims_payload(11)) == ["claims must contain 5 to 10 records"]
    duplicate = claims_payload()
    duplicate["claims"][1]["claim_id"] = "C001"
    assert "duplicate claim_id C001" in validate_claims_payload(duplicate)


def test_claim_rejects_missing_scope_locator_and_invalid_probability() -> None:
    payload = claims_payload()
    row = payload["claims"][0]
    row["scope_conditions"] = []
    row["source_locators"] = []
    row["source_reliability"] = 1.1
    errors = validate_claims_payload(payload)
    assert "claim C001 scope_conditions must be a non-empty string list" in errors
    assert "claim C001 source_locators must be non-empty" in errors
    assert "claim C001 source_reliability must be finite and in [0, 1]" in errors


def test_claim_quality_gate_requires_at_least_one_capability() -> None:
    payload = claims_payload()
    payload["claims"][0].update(
        {
            "required_capabilities": [],
            "intervention_dimension": "loss_scaling",
            "forbidden_edit_markers": ["num_layers"],
        }
    )

    assert (
        "claim C001 required_capabilities must be a non-empty string list"
        in validate_claims_payload(payload)
    )


def test_claim_rejects_unsafe_locator_paths_and_extra_fields() -> None:
    payload = claims_payload()
    payload["claims"][0]["source_locators"][0]["path"] = "../hidden.json"
    payload["claims"][0]["route_probability"] = 0.9
    errors = validate_claims_payload(payload)
    assert "claim C001 locator path must be safe and relative" in errors
    assert "claim C001 has unexpected fields: route_probability" in errors


def test_state_separates_reliability_from_applicability() -> None:
    state = state_payload()
    assert validate_belief_state(state, claims_payload()) == []
    assert state["claims"][0]["source_reliability"] == 0.8
    assert state["claims"][0]["task_applicability"] == 0.6


def test_state_rejects_claim_hash_mismatch_and_reliability_rewrite() -> None:
    state = state_payload()
    state["claims_sha256"] = "d" * 64
    state["claims"][0]["source_reliability"] = 0.2
    errors = validate_belief_state(state, claims_payload())
    assert "belief state claims_sha256 mismatch" in errors
    assert "belief state rewrites source_reliability for C001" in errors


def test_hypothesis_allows_unlinked_native_but_claim_linked_requires_primary() -> None:
    linked = hypothesis_payload()
    linked["primary_claim_id"] = None
    assert "claim_linked hypothesis requires primary_claim_id" in validate_hypothesis_registration(linked)
    native = hypothesis_payload()
    native["origin"] = "native_unlinked"
    native["primary_claim_id"] = None
    assert validate_hypothesis_registration(native) == []


def test_observation_requires_metric_blind_attribution_and_matching_direction() -> None:
    observation = observation_payload()
    observation["metric_revealed_during_audit"] = True
    observation["metric_direction"] = "sideways"
    errors = validate_belief_observation(observation)
    assert "observation attribution audit must be metric-blind" in errors
    assert "observation metric_direction must be increase or decrease" in errors


def test_packet_and_update_validate_exact_contracts() -> None:
    packet = {
        "contract_version": PACKET_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "state_sha256": HEX,
        "claims_sha256": "b" * 64,
        "maximum_claims": 5,
        "claims": [],
        "control": True,
    }
    assert validate_belief_packet(packet) == []
    update = {
        "contract_version": UPDATE_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "primary_claim_id": "C001",
        "status": "updated",
        "previous_probability": 0.6,
        "outcome_score": 1.0,
        "next_probability": 0.7,
        "previous_state_sha256": HEX,
        "hypothesis_sha256": "b" * 64,
        "observation_sha256": "c" * 64,
        "next_state_sha256": "d" * 64,
    }
    assert validate_belief_update(update) == []
    extra = copy.deepcopy(update)
    extra["source_reliability"] = 0.1
    assert validate_belief_update(extra) == [
        "belief update has unexpected fields: source_reliability"
    ]


def test_packet_rejects_invalid_claim_content_and_locator() -> None:
    packet = {
        "contract_version": PACKET_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "state_sha256": HEX,
        "claims_sha256": "b" * 64,
        "maximum_claims": 5,
        "claims": [
            {
                "claim_id": "C001",
                "category": "supported",
                "statement": "",
                "scope_conditions": [],
                "task_applicability": 0.8,
                "predicted_observation": "Validation error decreases.",
                "metric_direction": "sideways",
                "source_locators": [
                    {
                        "source_id": "S001",
                        "evidence_id": "E001",
                        "path": "../hidden.json",
                        "locator": "Results",
                        "extra": True,
                    }
                ],
            }
        ],
        "control": False,
    }

    errors = validate_belief_packet(packet)

    assert "belief packet claim C001 statement must be non-empty" in errors
    assert "belief packet claim C001 scope_conditions must be a non-empty string list" in errors
    assert "belief packet claim C001 metric_direction must be increase or decrease" in errors
    assert "belief packet claim C001 source locator has invalid fields" in errors


def test_not_updated_record_allows_no_primary_claim_or_probability() -> None:
    update = {
        "contract_version": UPDATE_CONTRACT,
        "task_id": "opt-for-pinns",
        "round": 1,
        "primary_claim_id": None,
        "status": "not_updated",
        "previous_probability": None,
        "outcome_score": 0.5,
        "next_probability": None,
        "previous_state_sha256": HEX,
        "hypothesis_sha256": "b" * 64,
        "observation_sha256": "c" * 64,
        "next_state_sha256": "d" * 64,
    }
    assert validate_belief_update(update) == []
