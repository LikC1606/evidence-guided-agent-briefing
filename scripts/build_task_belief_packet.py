#!/usr/bin/env python3
"""Build bounded, non-imperative task-belief packets."""

from __future__ import annotations

import copy
import re

from scripts.task_belief_contracts import (
    PACKET_CONTRACT,
    canonical_sha256,
    validate_belief_packet,
    validate_belief_state,
    validate_claims_payload,
)


IMPERATIVE_ROUTE_LANGUAGE = re.compile(
    r"\bmust use\b|\bonly try\b|\bdo not explore\b",
    re.IGNORECASE,
)
EMPTY_SHA256 = "0" * 64


def _claim_category(probability: float) -> str:
    if probability > 0.5:
        return "supported"
    if probability < 0.5:
        return "contradicted"
    return "uncertain"


def _select_claims(
    state_rows: list[dict],
    static_by_id: dict[str, dict],
    maximum_claims: int,
    available_capabilities: set[str] | None,
) -> list[tuple[str, dict]]:
    eligible = []
    for row in state_rows:
        claim_id = str(row["claim_id"])
        static = static_by_id[claim_id]
        required = set(str(item) for item in static.get("required_capabilities", []))
        if available_capabilities is not None and not required <= available_capabilities:
            continue
        eligible.append(row)
    ranked = sorted(
        eligible,
        key=lambda row: (-float(row["task_applicability"]), str(row["claim_id"])),
    )
    selected: list[dict] = []
    seen_dimensions: set[str] = set()
    for row in ranked:
        static = static_by_id[str(row["claim_id"])]
        dimension = str(static.get("intervention_dimension") or row["claim_id"])
        if dimension in seen_dimensions:
            continue
        selected.append(row)
        seen_dimensions.add(dimension)
        if len(selected) == maximum_claims:
            break
    if len(selected) < maximum_claims:
        selected_ids = {str(row["claim_id"]) for row in selected}
        selected.extend(
            row
            for row in ranked
            if str(row["claim_id"]) not in selected_ids
        )
    return [
        (_claim_category(float(row["task_applicability"])), row)
        for row in selected[:maximum_claims]
    ]


def build_belief_packet(
    state: dict[str, object],
    claims: dict[str, object],
    *,
    maximum_claims: int = 2,
    available_capabilities: list[str] | tuple[str, ...] | None = None,
    fixture_mode: bool = False,
) -> dict[str, object]:
    claim_errors = validate_claims_payload(claims, fixture_mode=fixture_mode)
    state_errors = validate_belief_state(state, claims, fixture_mode=fixture_mode)
    if claim_errors or state_errors:
        raise ValueError("; ".join([*claim_errors, *state_errors]))
    if isinstance(maximum_claims, bool) or not isinstance(maximum_claims, int) or not 1 <= maximum_claims <= 5:
        raise ValueError("maximum_claims must be an integer in [1, 5]")
    static_rows = claims["claims"]
    state_rows = state["claims"]
    assert isinstance(static_rows, list) and isinstance(state_rows, list)
    static_by_id = {
        str(row["claim_id"]): row
        for row in static_rows
        if isinstance(row, dict)
    }
    capability_set = None
    if available_capabilities is not None:
        if not isinstance(available_capabilities, (list, tuple)) or not all(
            isinstance(item, str) and item.strip() for item in available_capabilities
        ):
            raise ValueError("available_capabilities must be a string list")
        capability_set = {item.strip() for item in available_capabilities}
    selected = _select_claims(
        [
            row
            for row in state_rows
            if isinstance(row, dict)
            and static_by_id[str(row["claim_id"])].get(
                "claim_role", "mechanism_prior"
            )
            == "mechanism_prior"
        ],
        static_by_id,
        maximum_claims,
        capability_set,
    )
    mechanism_claims_exist = any(
        row.get("claim_role", "mechanism_prior") == "mechanism_prior"
        for row in static_by_id.values()
    )
    if not selected and mechanism_claims_exist:
        raise ValueError("no feasible claims for the available task capabilities")
    packet_rows = []
    for category, dynamic in selected:
        claim_id = str(dynamic["claim_id"])
        static = static_by_id[claim_id]
        statement = str(static["statement"])
        prediction = str(static["predicted_observation"])
        if IMPERATIVE_ROUTE_LANGUAGE.search(statement) or IMPERATIVE_ROUTE_LANGUAGE.search(prediction):
            raise ValueError(f"claim {claim_id} contains imperative route language")
        packet_row = {
            "claim_id": claim_id,
            "category": category,
            "statement": statement,
            "scope_conditions": copy.deepcopy(static["scope_conditions"]),
            "task_applicability": dynamic["task_applicability"],
            "predicted_observation": prediction,
            "metric_direction": static["metric_direction"],
            "source_locators": copy.deepcopy(static["source_locators"]),
        }
        if all(
            field in static
            for field in (
                "required_capabilities",
                "intervention_dimension",
                "forbidden_edit_markers",
            )
        ):
            packet_row.update(
                {
                    "required_capabilities": copy.deepcopy(
                        static["required_capabilities"]
                    ),
                    "intervention_dimension": static["intervention_dimension"],
                    "forbidden_edit_markers": copy.deepcopy(
                        static["forbidden_edit_markers"]
                    ),
                }
            )
        packet_rows.append(packet_row)
    packet: dict[str, object] = {
        "contract_version": PACKET_CONTRACT,
        "task_id": state["task_id"],
        "round": int(state["round"]) + 1,
        "state_sha256": canonical_sha256(state),
        "claims_sha256": canonical_sha256(claims),
        "maximum_claims": maximum_claims,
        "claims": packet_rows,
        "control": False,
    }
    errors = validate_belief_packet(packet)
    if errors:
        raise ValueError("; ".join(errors))
    return packet


def build_control_packet(
    task_id: str,
    round_index: int,
    *,
    maximum_claims: int = 2,
) -> dict[str, object]:
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if isinstance(round_index, bool) or not isinstance(round_index, int) or round_index < 1:
        raise ValueError("round_index must be positive")
    packet: dict[str, object] = {
        "contract_version": PACKET_CONTRACT,
        "task_id": task_id.strip(),
        "round": round_index,
        "state_sha256": EMPTY_SHA256,
        "claims_sha256": EMPTY_SHA256,
        "maximum_claims": maximum_claims,
        "claims": [],
        "control": True,
    }
    errors = validate_belief_packet(packet)
    if errors:
        raise ValueError("; ".join(errors))
    return packet


def render_belief_packet_markdown(packet: dict[str, object]) -> str:
    errors = validate_belief_packet(packet)
    if errors:
        raise ValueError("; ".join(errors))
    lines = ["# Task Belief Packet", ""]
    if packet["control"]:
        lines.append("No external task beliefs are provided in this condition.")
        return "\n".join(lines) + "\n"
    if not packet["claims"]:
        lines.append("No mechanism prior is mounted; the startup prior abstains.")
        return "\n".join(lines) + "\n"
    lines.append("The following source-grounded beliefs are advisory evidence for hypothesis review.")
    lines.append("")
    for row in packet["claims"]:
        assert isinstance(row, dict)
        lines.extend(
            [
                f"## {row['claim_id']} [{row['category']}]",
                "",
                str(row["statement"]),
                "",
                f"- Task applicability: {float(row['task_applicability']):.6f}",
                f"- Predicted observation: {row['predicted_observation']}",
                f"- Metric direction: {row['metric_direction']}",
                f"- Scope: {', '.join(str(item) for item in row['scope_conditions'])}",
            ]
        )
        for locator in row["source_locators"]:
            lines.append(
                f"- Source: {locator['evidence_id']} at {locator['path']} ({locator['locator']})"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
