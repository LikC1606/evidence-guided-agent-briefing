#!/usr/bin/env python3
"""Deterministically gate a task-prior package before experiment use."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from scripts.task_prior_contracts import atomic_write_json


POLICY_CONTRACT = "egab.task_prior_readiness_policy.v1"
REPORT_CONTRACT = "egab.task_prior_readiness_report.v1"
ACTIVE_ROUTE_ROLES = {"candidate", "fallback"}
VIOLATION_ORDER = (
    "invalid_readiness_policy",
    "insufficient_retained_sources",
    "retained_source_without_task_evidence",
    "missing_required_source_roles",
    "missing_route_capabilities",
    "unsupported_route_capability",
    "no_feasible_actionable_route",
)


def _read_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _string_list(value: object) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        return None
    return list(value)


def _policy_errors(policy: dict[str, object]) -> list[str]:
    errors: list[str] = []
    if policy.get("contract_version") != POLICY_CONTRACT:
        errors.append("unsupported contract_version")
    minimum = policy.get("minimum_retained_sources")
    if type(minimum) is not int or minimum < 1:
        errors.append("minimum_retained_sources must be positive")
    for field in ("required_source_roles", "allowed_route_capabilities"):
        values = _string_list(policy.get(field))
        if values is None or len(values) != len(set(values)):
            errors.append(f"{field} must be a unique string list")
    if type(policy.get("baseline_preverified")) is not bool:
        errors.append("baseline_preverified must be bool")
    route_capabilities = policy.get("route_capabilities")
    if not isinstance(route_capabilities, dict):
        errors.append("route_capabilities must be an object")
    else:
        for route_id, capabilities in route_capabilities.items():
            if (
                not isinstance(route_id, str)
                or not route_id
                or _string_list(capabilities) is None
            ):
                errors.append("route_capabilities entries must map route IDs to string lists")
                break
    return errors


def assess_task_prior_readiness(
    task_prior_root: Path, policy: dict[str, object]
) -> dict[str, object]:
    root = task_prior_root.expanduser().resolve()
    policy_errors = _policy_errors(policy)
    if policy_errors:
        return {
            "contract_version": REPORT_CONTRACT,
            "status": "not_ready",
            "violation_codes": ["invalid_readiness_policy"],
            "policy_errors": policy_errors,
        }

    evidence = _read_object(root / "evidence.json")
    prior = _read_object(root / "prior.json")
    source_rows = evidence.get("sources")
    evidence_rows = evidence.get("evidence")
    routes = prior.get("routes")
    if not isinstance(source_rows, list) or not isinstance(evidence_rows, list):
        raise ValueError("evidence snapshot requires source and evidence lists")
    if not isinstance(routes, list):
        raise ValueError("soft prior requires routes list")

    retained_ids = {
        str(row.get("source_id"))
        for row in source_rows
        if isinstance(row, dict) and row.get("status") == "retained" and row.get("source_id")
    }
    relevant_ids = {
        str(row.get("source_id"))
        for row in evidence_rows
        if isinstance(row, dict)
        and row.get("review_status") == "accepted"
        and isinstance(row.get("task_relation"), str)
        and str(row["task_relation"]).strip()
        and row.get("source_id")
    }
    retained_roles: set[str] = set()
    for source_id in retained_ids:
        source_path = root / "sources" / source_id / "source.json"
        if not source_path.is_file():
            continue
        source = _read_object(source_path)
        role = source.get("bucket")
        if isinstance(role, str) and role:
            retained_roles.add(role)

    required_roles = set(_string_list(policy["required_source_roles"]) or [])
    allowed_capabilities = set(_string_list(policy["allowed_route_capabilities"]) or [])
    declared_capabilities = policy["route_capabilities"]
    assert isinstance(declared_capabilities, dict)
    baseline_preverified = bool(policy["baseline_preverified"])

    violations: set[str] = set()
    if len(retained_ids) < int(policy["minimum_retained_sources"]):
        violations.add("insufficient_retained_sources")
    if not retained_ids.issubset(relevant_ids):
        violations.add("retained_source_without_task_evidence")
    if not required_roles.issubset(retained_roles):
        violations.add("missing_required_source_roles")

    feasible: list[dict[str, object]] = []
    route_reports: list[dict[str, object]] = []
    for route in routes:
        if not isinstance(route, dict):
            continue
        route_id = str(route.get("route_id") or "")
        role = str(route.get("role") or "")
        if role not in ACTIVE_ROUTE_ROLES and not (role == "baseline" and not baseline_preverified):
            continue
        capabilities = declared_capabilities.get(route_id)
        if _string_list(capabilities) is None:
            violations.add("missing_route_capabilities")
            route_reports.append({"route_id": route_id, "status": "missing_capabilities"})
            continue
        unsupported = sorted(set(capabilities) - allowed_capabilities)
        if unsupported:
            violations.add("unsupported_route_capability")
            route_reports.append(
                {"route_id": route_id, "status": "unsupported", "unsupported": unsupported}
            )
            continue
        report = {
            "route_id": route_id,
            "status": "feasible",
            "priority": route.get("priority"),
            "required_capabilities": list(capabilities),
        }
        route_reports.append(report)
        feasible.append(report)
    if not feasible:
        violations.add("no_feasible_actionable_route")

    feasible.sort(
        key=lambda row: (
            int(row["priority"]) if type(row.get("priority")) is int else 10**9,
            str(row["route_id"]),
        )
    )
    violation_codes = [code for code in VIOLATION_ORDER if code in violations]
    return {
        "contract_version": REPORT_CONTRACT,
        "status": "ready" if not violation_codes else "not_ready",
        "violation_codes": violation_codes,
        "retained_source_count": len(retained_ids),
        "task_relevant_retained_source_count": len(retained_ids & relevant_ids),
        "retained_source_roles": sorted(retained_roles),
        "missing_required_source_roles": sorted(required_roles - retained_roles),
        "baseline_preverified": baseline_preverified,
        "first_action_route_id": str(feasible[0]["route_id"]) if feasible else None,
        "route_reports": sorted(route_reports, key=lambda row: str(row["route_id"])),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_prior", type=Path)
    parser.add_argument("policy", type=Path)
    parser.add_argument("output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    policy = _read_object(args.policy.expanduser().resolve())
    report = assess_task_prior_readiness(args.task_prior, policy)
    atomic_write_json(args.output.expanduser().resolve(), report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
