from __future__ import annotations

import copy

import pytest

from scripts.build_task_belief_packet import (
    build_belief_packet,
    build_control_packet,
    render_belief_packet_markdown,
)
from scripts.task_belief_contracts import canonical_sha256, validate_belief_packet
from test_task_belief_contracts import claims_payload


def state_with_probabilities(probabilities: list[float]) -> tuple[dict, dict]:
    claims = claims_payload(len(probabilities))
    state = {
        "contract_version": "egab.task_belief_state.v1",
        "task_id": claims["task_id"],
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
    for row, probability in zip(state["claims"], probabilities, strict=True):
        row["task_applicability"] = probability
    return state, claims


def test_packet_defaults_to_two_highest_probability_claims() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.51, 0.49, 0.2, 0.1])

    packet = build_belief_packet(state, claims)

    assert [row["category"] for row in packet["claims"]] == [
        "supported",
        "supported",
    ]
    assert [row["claim_id"] for row in packet["claims"]] == [
        "C001",
        "C002",
    ]
    assert len({row["claim_id"] for row in packet["claims"]}) == 2
    assert packet["round"] == 1
    assert packet["state_sha256"] == canonical_sha256(state)
    assert packet["claims_sha256"] == canonical_sha256(claims)
    assert validate_belief_packet(packet) == []


def test_packet_handles_fewer_than_five_fixture_claims_without_duplicates() -> None:
    state, claims = state_with_probabilities([0.7, 0.5, 0.2])
    packet = build_belief_packet(state, claims, maximum_claims=5, fixture_mode=True)
    assert len(packet["claims"]) == 3
    assert len({row["claim_id"] for row in packet["claims"]}) == 3


def test_packet_selects_mechanism_priors_over_higher_scored_procedure_claims() -> None:
    state, claims = state_with_probabilities([0.99, 0.9, 0.8, 0.7, 0.6])
    claims["claims"][0]["claim_role"] = "procedure_guardrail"
    claims["claims"][1]["claim_role"] = "mechanism_prior"
    claims["claims"][2]["claim_role"] = "mechanism_prior"
    state["claims_sha256"] = canonical_sha256(claims)

    packet = build_belief_packet(state, claims, maximum_claims=2)

    assert [row["claim_id"] for row in packet["claims"]] == ["C002", "C003"]


def test_procedure_only_packet_explicitly_abstains_without_becoming_control() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.7, 0.6, 0.55])
    for row in claims["claims"]:
        row["claim_role"] = "procedure_guardrail"
    state["claims_sha256"] = canonical_sha256(claims)

    packet = build_belief_packet(state, claims)

    assert packet["claims"] == []
    assert packet["control"] is False
    assert validate_belief_packet(packet) == []


def test_packet_selects_two_feasible_dimension_diverse_claims() -> None:
    state, claims = state_with_probabilities([0.9, 0.85, 0.8, 0.7, 0.6])
    metadata = [
        (["optimizer:adam-lbfgs-switch"], "optimizer_switch_timing"),
        (["optimizer:nncg"], "terminal_optimizer_family"),
        (["optimizer:adam-lbfgs-switch"], "optimizer_switch_timing"),
        (["optimizer:adam-lbfgs-switch"], "optimizer_family_staging"),
        (["architecture:capacity"], "architecture_capacity"),
    ]
    for row, (required, dimension) in zip(
        claims["claims"], metadata, strict=True
    ):
        row["required_capabilities"] = required
        row["intervention_dimension"] = dimension
        row["forbidden_edit_markers"] = ["num_layers", "num_neurons"]
    state["claims_sha256"] = canonical_sha256(claims)

    packet = build_belief_packet(
        state,
        claims,
        maximum_claims=2,
        available_capabilities=["optimizer:adam-lbfgs-switch"],
    )

    assert packet["maximum_claims"] == 2
    assert [row["claim_id"] for row in packet["claims"]] == ["C001", "C004"]
    assert packet["claims"][0]["intervention_dimension"] == "optimizer_switch_timing"
    assert packet["claims"][0]["forbidden_edit_markers"] == [
        "num_layers",
        "num_neurons",
    ]


def test_treatment_packet_rejects_when_no_claim_is_feasible() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.7, 0.6, 0.55])
    for index, row in enumerate(claims["claims"], start=1):
        row["required_capabilities"] = [f"missing:capability-{index}"]
        row["intervention_dimension"] = f"dimension_{index}"
        row["forbidden_edit_markers"] = ["num_layers"]
    state["claims_sha256"] = canonical_sha256(claims)

    with pytest.raises(ValueError, match="no feasible claims"):
        build_belief_packet(
            state,
            claims,
            available_capabilities=["available:other"],
        )


def test_packet_is_deterministic_and_does_not_mutate_inputs() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.51, 0.49, 0.2])
    originals = copy.deepcopy((state, claims))
    first = build_belief_packet(state, claims)
    second = build_belief_packet(state, claims)
    assert first == second
    assert (state, claims) == originals


def test_packet_rejects_imperative_route_language() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.51, 0.49, 0.2])
    claims["claims"][0]["statement"] = "You must use optimizer X."
    state["claims_sha256"] = canonical_sha256(claims)
    with pytest.raises(ValueError, match="imperative route language"):
        build_belief_packet(state, claims)


def test_control_packet_is_schema_matched_and_treatment_empty() -> None:
    packet = build_control_packet("opt-for-pinns", 1)
    assert packet["claims"] == []
    assert packet["maximum_claims"] == 2
    assert packet["control"] is True
    assert validate_belief_packet(packet) == []


def test_markdown_is_advisory_and_contains_source_locator() -> None:
    state, claims = state_with_probabilities([0.9, 0.8, 0.51, 0.49, 0.2])
    markdown = render_belief_packet_markdown(build_belief_packet(state, claims))
    assert "C001" in markdown
    assert "sources/S001/parsed.md" in markdown
    lowered = markdown.lower()
    assert "must use" not in lowered
    assert "only try" not in lowered
