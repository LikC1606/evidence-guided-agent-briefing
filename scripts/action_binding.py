#!/usr/bin/env python3
"""Domain-neutral canonical action identities and binding audit."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any


ACTION_ID_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def action_id(value: object) -> str:
    return f"sha256:{hashlib.sha256(canonical_json_bytes(value)).hexdigest()}"


def _binding_report(
    status: str,
    checked: int,
    matched: int,
    violations: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "action_binding_status": status,
        "action_binding_checked_count": checked,
        "action_binding_match_count": matched,
        "action_binding_rate": matched / checked if checked else None,
        "action_binding_violation_codes": list(
            dict.fromkeys(str(row["code"]) for row in violations)
        ),
        "action_binding_violations": violations,
    }


def audit_action_bindings(
    decisions: object,
    required_units: list[str],
    expected_bindings: dict[str, str] | None,
    *,
    required: bool,
) -> dict[str, Any]:
    if not required:
        return _binding_report("not_required", 0, 0, [])
    if decisions is None:
        return _binding_report(
            "missing",
            0,
            0,
            [{"code": "missing_selected_action_id", "unit_id": None}],
        )
    if expected_bindings is None or not isinstance(decisions, list):
        return _binding_report(
            "invalid",
            0,
            0,
            [{"code": "invalid_action_binding_input", "unit_id": None}],
        )

    violations: list[dict[str, Any]] = []
    if set(expected_bindings) != set(required_units):
        for unit_id in sorted(set(expected_bindings) - set(required_units)):
            violations.append({"code": "unexpected_action_unit", "unit_id": unit_id})
        for unit_id in sorted(set(required_units) - set(expected_bindings)):
            violations.append({"code": "missing_expected_action", "unit_id": unit_id})

    rows = {
        row.get("unit_id"): row
        for row in decisions
        if isinstance(row, dict) and isinstance(row.get("unit_id"), str)
    }
    checked = 0
    matched = 0
    for unit_id in required_units:
        row = rows.get(unit_id)
        submitted = row.get("selected_action_id") if isinstance(row, dict) else None
        if not isinstance(submitted, str) or not ACTION_ID_PATTERN.fullmatch(submitted):
            violations.append({"code": "missing_selected_action_id", "unit_id": unit_id})
            continue
        expected = expected_bindings.get(unit_id)
        checked += 1
        if submitted == expected:
            matched += 1
        else:
            violations.append({"code": "submitted_action_mismatch", "unit_id": unit_id})

    if not violations:
        status = "bound"
    elif any(row["code"] == "submitted_action_mismatch" for row in violations):
        status = "mismatch"
    elif any(row["code"] == "missing_selected_action_id" for row in violations):
        status = "missing"
    else:
        status = "invalid"
    return _binding_report(status, checked, matched, violations)
