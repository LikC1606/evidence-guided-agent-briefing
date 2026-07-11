#!/usr/bin/env python3
"""Audit opaque action tags against executable route constraints."""

from __future__ import annotations

from typing import Any


ROUTE_ACTION_CONTRACT = "egab.route_action_constraints.v1"
CONSTRAINT_FIELDS = (
    "require_any",
    "require_all",
    "forbid",
    "exception_required_for_any",
)


def _violation(
    code: str,
    *,
    unit_id: str | None = None,
    route_id: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "code": code,
        "unit_id": unit_id,
        "route_id": route_id,
    }
    if tags is not None:
        row["tags"] = tags
    return row


def _report(
    status: str,
    *,
    checked: int = 0,
    compatible: int = 0,
    exceptions: int = 0,
    violations: list[dict[str, Any]] | None = None,
    records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    findings = violations or []
    return {
        "route_action_status": status,
        "route_action_checked_count": checked,
        "route_action_compatible_count": compatible,
        "route_action_exception_count": exceptions,
        "route_action_compatibility_rate": compatible / checked if checked else None,
        "route_action_violation_codes": list(
            dict.fromkeys(str(row["code"]) for row in findings)
        ),
        "route_action_violations": findings,
        "route_action_records": records or [],
    }


def _string_set(value: object) -> set[str] | None:
    if (
        not isinstance(value, list)
        or not all(isinstance(item, str) and item for item in value)
        or len(value) != len(set(value))
    ):
        return None
    return set(value)


def _valid_exception(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    rule_ids = _string_set(value.get("rule_ids"))
    evidence_ids = _string_set(value.get("evidence_ids"))
    rationale = value.get("rationale")
    return bool(
        rule_ids
        and evidence_ids
        and isinstance(rationale, str)
        and rationale.strip()
    )


def _selectable_routes(
    policy_ir: dict[str, object],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    routes = policy_ir.get("route_clusters")
    if not isinstance(routes, list):
        return {}, [_violation("invalid_action_constraints")]

    selectable: dict[str, dict[str, Any]] = {}
    adapters: set[str] = set()
    findings: list[dict[str, Any]] = []
    for row in routes:
        if not isinstance(row, dict) or "action_constraints" not in row:
            continue
        route_id = row.get("route_id")
        constraints = row.get("action_constraints")
        if (
            not isinstance(route_id, str)
            or not route_id
            or route_id in selectable
            or not isinstance(constraints, dict)
            or constraints.get("contract_version") != ROUTE_ACTION_CONTRACT
        ):
            findings.append(
                _violation(
                    "invalid_action_constraints",
                    route_id=route_id if isinstance(route_id, str) else None,
                )
            )
            continue
        adapter_id = constraints.get("adapter_id")
        if not isinstance(adapter_id, str) or not adapter_id:
            findings.append(
                _violation("invalid_action_constraints", route_id=route_id)
            )
            continue
        adapters.add(adapter_id)

        parsed: dict[str, set[str]] = {}
        for field in CONSTRAINT_FIELDS:
            values = _string_set(constraints.get(field))
            if values is None:
                findings.append(
                    _violation("invalid_action_constraints", route_id=route_id)
                )
                break
            parsed[field] = values
        else:
            allowed = parsed["require_any"] | parsed["require_all"]
            if (
                parsed["forbid"] & allowed
                or not parsed["exception_required_for_any"] <= allowed
            ):
                findings.append(
                    _violation("invalid_action_constraints", route_id=route_id)
                )
                continue
            selectable[route_id] = {
                "adapter_id": adapter_id,
                **parsed,
            }

    if len(adapters) > 1:
        findings.append(_violation("invalid_action_constraints"))
    return selectable, findings


def validate_route_action_policy(
    policy_ir: object,
) -> tuple[set[str], list[dict[str, Any]]]:
    if not isinstance(policy_ir, dict):
        return set(), [_violation("invalid_action_constraints")]
    selectable, findings = _selectable_routes(policy_ir)
    return set(selectable), findings


def audit_route_actions(
    decisions: object,
    required_units: list[str],
    policy_ir: dict[str, object] | None,
    action_tags: dict[str, set[str]] | None,
    *,
    required: bool,
) -> dict[str, object]:
    if not required:
        return _report("not_required")
    if (
        not isinstance(decisions, list)
        or not isinstance(policy_ir, dict)
        or not isinstance(action_tags, dict)
    ):
        return _report(
            "invalid", violations=[_violation("invalid_route_action_input")]
        )

    selectable, findings = _selectable_routes(policy_ir)
    if findings:
        return _report("invalid", violations=findings)

    rows: dict[str, dict[str, Any]] = {}
    for row in decisions:
        if isinstance(row, dict) and isinstance(row.get("unit_id"), str):
            rows.setdefault(str(row["unit_id"]), row)

    checked = 0
    compatible = 0
    exception_count = 0
    records: list[dict[str, Any]] = []
    for unit_id in required_units:
        row = rows.get(unit_id)
        if row is None:
            findings.append(_violation("missing_decision_unit", unit_id=unit_id))
            continue

        selected = row.get("selected_route_id")
        if row.get("action") == "abstain" and selected is None:
            records.append(
                {
                    "unit_id": unit_id,
                    "route_id": None,
                    "status": "abstained",
                    "action_tags": [],
                    "exception_used": False,
                    "violation_codes": [],
                }
            )
            continue
        if not isinstance(selected, str) or not selected:
            findings.append(
                _violation("missing_selected_route", unit_id=unit_id)
            )
            continue
        constraints = selectable.get(selected)
        if constraints is None:
            findings.append(
                _violation(
                    "unselectable_route", unit_id=unit_id, route_id=selected
                )
            )
            continue

        tags = action_tags.get(unit_id)
        if not isinstance(tags, set) or not all(
            isinstance(tag, str) and tag for tag in tags
        ):
            findings.append(
                _violation(
                    "missing_action_tags", unit_id=unit_id, route_id=selected
                )
            )
            continue

        checked += 1
        before = len(findings)
        require_any = constraints["require_any"]
        require_all = constraints["require_all"]
        forbidden = constraints["forbid"]
        deferred = constraints["exception_required_for_any"]
        if require_any and not tags & require_any:
            findings.append(
                _violation(
                    "missing_required_action_tag",
                    unit_id=unit_id,
                    route_id=selected,
                    tags=sorted(require_any),
                )
            )
        missing_all = require_all - tags
        if missing_all:
            findings.append(
                _violation(
                    "missing_required_action_tags",
                    unit_id=unit_id,
                    route_id=selected,
                    tags=sorted(missing_all),
                )
            )
        present_forbidden = forbidden & tags
        if present_forbidden:
            findings.append(
                _violation(
                    "forbidden_action_tag",
                    unit_id=unit_id,
                    route_id=selected,
                    tags=sorted(present_forbidden),
                )
            )

        exception_used = False
        if tags & deferred:
            if _valid_exception(row.get("exception")):
                exception_used = True
                exception_count += 1
            else:
                findings.append(
                    _violation(
                        "route_action_exception_required",
                        unit_id=unit_id,
                        route_id=selected,
                        tags=sorted(tags & deferred),
                    )
                )

        unit_findings = findings[before:]
        if not unit_findings:
            compatible += 1
        records.append(
            {
                "unit_id": unit_id,
                "route_id": selected,
                "status": "compatible" if not unit_findings else "noncompliant",
                "action_tags": sorted(tags),
                "exception_used": exception_used,
                "violation_codes": [str(item["code"]) for item in unit_findings],
            }
        )

    codes = {str(row["code"]) for row in findings}
    if "invalid_action_constraints" in codes or "invalid_route_action_input" in codes:
        status = "invalid"
    elif codes & {
        "missing_decision_unit",
        "missing_action_tags",
        "missing_selected_route",
    }:
        status = "missing"
    elif codes & {
        "unselectable_route",
        "missing_required_action_tag",
        "missing_required_action_tags",
        "forbidden_action_tag",
    }:
        status = "incompatible"
    elif "route_action_exception_required" in codes:
        status = "exception_required"
    else:
        status = "compatible"
    return _report(
        status,
        checked=checked,
        compatible=compatible,
        exceptions=exception_count,
        violations=findings,
        records=records,
    )
