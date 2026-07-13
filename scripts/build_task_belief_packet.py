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


def _select_claims(state_rows: list[dict], maximum_claims: int) -> list[tuple[str, dict]]:
    supported = sorted(
        state_rows,
        key=lambda row: (-float(row["task_applicability"]), str(row["claim_id"])),
    )[:2]
    uncertain = sorted(
        state_rows,
        key=lambda row: (abs(float(row["task_applicability"]) - 0.5), str(row["claim_id"])),
    )[:2]
    contradicted = sorted(
        state_rows,
        key=lambda row: (float(row["task_applicability"]), str(row["claim_id"])),
    )[:1]
    selected: list[tuple[str, dict]] = []
    seen: set[str] = set()
    for category, rows in (
        ("supported", supported),
        ("uncertain", uncertain),
        ("contradicted", contradicted),
    ):
        for row in rows:
            claim_id = str(row["claim_id"])
            if claim_id in seen:
                continue
            selected.append((category, row))
            seen.add(claim_id)
            if len(selected) == maximum_claims:
                return selected
    for row in sorted(state_rows, key=lambda item: str(item["claim_id"])):
        claim_id = str(row["claim_id"])
        if claim_id not in seen and len(selected) < maximum_claims:
            selected.append(("uncertain", row))
            seen.add(claim_id)
    return selected


def build_belief_packet(
    state: dict[str, object],
    claims: dict[str, object],
    *,
    maximum_claims: int = 5,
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
    selected = _select_claims(
        [row for row in state_rows if isinstance(row, dict)], maximum_claims
    )
    packet_rows = []
    for category, dynamic in selected:
        claim_id = str(dynamic["claim_id"])
        static = static_by_id[claim_id]
        statement = str(static["statement"])
        prediction = str(static["predicted_observation"])
        if IMPERATIVE_ROUTE_LANGUAGE.search(statement) or IMPERATIVE_ROUTE_LANGUAGE.search(prediction):
            raise ValueError(f"claim {claim_id} contains imperative route language")
        packet_rows.append(
            {
                "claim_id": claim_id,
                "category": category,
                "statement": statement,
                "scope_conditions": copy.deepcopy(static["scope_conditions"]),
                "task_applicability": dynamic["task_applicability"],
                "predicted_observation": prediction,
                "metric_direction": static["metric_direction"],
                "source_locators": copy.deepcopy(static["source_locators"]),
            }
        )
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
    maximum_claims: int = 5,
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
