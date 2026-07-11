#!/usr/bin/env python3
"""Describe symbolic actions and check evidence-route compatibility."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    from route_action_constraints import (
        ROUTE_ACTION_CONTRACT,
        audit_route_actions,
    )
    from symbolic_action_binding import extract_action_bindings
    from symbolic_strategy_contract import validate_strategy
else:
    from scripts.route_action_constraints import (
        ROUTE_ACTION_CONTRACT,
        audit_route_actions,
    )
    from scripts.symbolic_action_binding import extract_action_bindings
    from scripts.symbolic_strategy_contract import validate_strategy


SYMBOLIC_TAG_ADAPTER_ID = "external_symbolic.strategy-tags.v1"
FAMILIES = (
    "linear",
    "polynomial",
    "product",
    "ratio",
    "rational",
    "exp_log",
    "trigonometric",
    "separable",
    "ode_polynomial",
)
STRUCTURES = (
    "additive",
    "multiplicative",
    "separable_product",
    "separable_ratio",
    "composed_unary",
    "low_order_dynamics",
)
TRANSFORMS = ("identity", "sqrt", "log", "exp", "sin", "cos", "abs")


def action_vocabulary() -> set[str]:
    return {
        *(f"family:{value}" for value in FAMILIES),
        *(f"structure:{value}" for value in STRUCTURES),
        *(f"transform:{value}" for value in TRANSFORMS),
        "terms:small",
        "terms:large",
        "interactions:none",
        "interactions:present",
        "fit_constants:false",
        "fit_constants:true",
    }


def describe_actions(
    strategy: object, formula_ids: list[str]
) -> dict[str, set[str]]:
    if not isinstance(strategy, dict):
        raise ValueError("strategy must be an object")
    errors = validate_strategy(strategy, formula_ids)
    if errors:
        raise ValueError("; ".join(errors))
    rows = {row["formula_id"]: row for row in strategy["formula_strategies"]}
    descriptions: dict[str, set[str]] = {}
    vocabulary = action_vocabulary()
    for formula_id in formula_ids:
        row = rows[formula_id]
        tags = {
            f"family:{row['family']}",
            f"structure:{row['structure']}",
            *(f"transform:{value}" for value in row["unary_transforms"]),
            "terms:small" if row["max_terms"] <= 4 else "terms:large",
            "interactions:present"
            if row["interactions"]
            else "interactions:none",
            f"fit_constants:{str(row['fit_constants']).lower()}",
        }
        unknown = tags - vocabulary
        if unknown:
            raise ValueError("unknown symbolic action tag")
        descriptions[formula_id] = tags
    return descriptions


def _mentioned_families(text: str) -> list[str]:
    return [
        value
        for value in FAMILIES
        if re.search(rf"(?<![a-z0-9_]){re.escape(value)}(?![a-z0-9_])", text)
    ]


def compile_route_constraints(
    route: dict[str, object],
) -> dict[str, object] | None:
    route_text = route.get("route")
    if not isinstance(route_text, str):
        return None
    lowered = route_text.lower()
    families = _mentioned_families(lowered)
    if not families:
        return None

    required_all = ["terms:small"] if "small term budget" in lowered else []
    deferred: set[str] = set()
    for match in re.finditer(r"\buse\s+([a-z_]+)\s+only\s+when\b", lowered):
        name = match.group(1)
        if name in FAMILIES:
            deferred.add(f"family:{name}")
    if "before" in lowered:
        after_before = lowered.split("before", 1)[1]
        deferred.update(f"family:{name}" for name in _mentioned_families(after_before))

    constraints: dict[str, object] = {
        "contract_version": ROUTE_ACTION_CONTRACT,
        "adapter_id": SYMBOLIC_TAG_ADAPTER_ID,
        "require_any": [f"family:{value}" for value in families],
        "require_all": required_all,
        "forbid": [],
        "exception_required_for_any": [
            f"family:{value}"
            for value in FAMILIES
            if f"family:{value}" in deferred
        ],
    }
    emitted = {
        tag
        for field in (
            "require_any",
            "require_all",
            "forbid",
            "exception_required_for_any",
        )
        for tag in constraints[field]
    }
    if not emitted <= action_vocabulary():
        raise ValueError("unknown symbolic action tag")
    return constraints


def _validate_policy_adapter(policy: object) -> None:
    if not isinstance(policy, dict):
        raise ValueError("policy IR must be an object")
    routes = policy.get("route_clusters")
    if not isinstance(routes, list):
        raise ValueError("policy route clusters must be a list")
    for row in routes:
        constraints = row.get("action_constraints") if isinstance(row, dict) else None
        if constraints is None:
            continue
        if (
            not isinstance(constraints, dict)
            or constraints.get("adapter_id") != SYMBOLIC_TAG_ADAPTER_ID
        ):
            raise ValueError("route action adapter does not match symbolic helper")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", type=Path, required=True)
    parser.add_argument("--public-manifest", type=Path, required=True)
    parser.add_argument("--policy-ir", type=Path, required=True)
    parser.add_argument("--decision-trace", type=Path, required=True)
    args = parser.parse_args(argv)

    strategy = json.loads(args.strategy.read_text(encoding="utf-8"))
    manifest = json.loads(args.public_manifest.read_text(encoding="utf-8"))
    policy = json.loads(args.policy_ir.read_text(encoding="utf-8"))
    trace = json.loads(args.decision_trace.read_text(encoding="utf-8"))
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    _validate_policy_adapter(policy)
    action_ids = extract_action_bindings(strategy, formula_ids)
    action_tags = describe_actions(strategy, formula_ids)
    decisions = trace.get("decisions") if isinstance(trace, dict) else None
    report = audit_route_actions(
        decisions,
        formula_ids,
        policy,
        action_tags,
        required=True,
    )
    print(
        json.dumps(
            {
                "action_ids": action_ids,
                "action_tags": {
                    unit_id: sorted(tags) for unit_id, tags in action_tags.items()
                },
                "route_action_report": report,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
