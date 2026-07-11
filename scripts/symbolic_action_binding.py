#!/usr/bin/env python3
"""Compute public action identities for symbolic strategy rows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    from action_binding import action_id
    from symbolic_strategy_contract import validate_strategy
else:
    from scripts.action_binding import action_id
    from scripts.symbolic_strategy_contract import validate_strategy


ACTION_FIELDS = (
    "family",
    "structure",
    "unary_transforms",
    "interactions",
    "max_terms",
    "fit_constants",
)
ADAPTER_ID = "external_symbolic.strategy-row.v1"


def normalize_symbolic_action(row: dict[str, Any]) -> dict[str, Any]:
    action = {name: row[name] for name in ACTION_FIELDS}
    action["unary_transforms"] = sorted(action["unary_transforms"])
    action["interactions"] = sorted(
        [sorted(pair) for pair in action["interactions"]]
    )
    return action


def extract_action_bindings(
    strategy: object, formula_ids: list[str]
) -> dict[str, str]:
    if not isinstance(strategy, dict):
        raise ValueError("strategy must be an object")
    errors = validate_strategy(strategy, formula_ids)
    if errors:
        raise ValueError("; ".join(errors))
    rows = {row["formula_id"]: row for row in strategy["formula_strategies"]}
    return {
        formula_id: action_id(normalize_symbolic_action(rows[formula_id]))
        for formula_id in formula_ids
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", type=Path, required=True)
    parser.add_argument("--public-manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    strategy = json.loads(args.strategy.read_text(encoding="utf-8"))
    manifest = json.loads(args.public_manifest.read_text(encoding="utf-8"))
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    print(json.dumps(extract_action_bindings(strategy, formula_ids), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
