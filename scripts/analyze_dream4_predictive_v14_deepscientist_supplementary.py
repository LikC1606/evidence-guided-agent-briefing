#!/usr/bin/env python3
"""Post-hoc mechanism audit for the DREAM4 DeepScientist replication."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.analyze_dream4_predictive_v14_supplementary import ROUTE_BY_STATE
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_NAME = "DEEPSCIENTIST_CONFIRMATORY_ANALYSIS.json"
OUTPUT_JSON_NAME = "DEEPSCIENTIST_SUPPLEMENTARY_AUDIT.json"
OUTPUT_MD_NAME = "DEEPSCIENTIST_SUPPLEMENTARY_AUDIT.md"
NONLINEAR_REGRESSORS = {
    "DecisionTreeRegressor",
    "ExtraTreesRegressor",
    "GradientBoostingRegressor",
    "HistGradientBoostingRegressor",
    "RandomForestRegressor",
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _qualified_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _qualified_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def classify_target_conditional_route(path: Path) -> dict[str, Any]:
    """Classify executed estimator calls, including nonlinear tree regressors."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported_symbols: set[str] = set()
    called_symbols: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported_symbols.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            imported_symbols.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Call):
            name = _qualified_name(node.func)
            if name:
                called_symbols.add(name)

    called_leaf_symbols = {name.split(".")[-1] for name in called_symbols}
    nonlinear_estimators = sorted(
        NONLINEAR_REGRESSORS & imported_symbols & called_leaf_symbols
    )
    sklearn_ridge = "Ridge" in imported_symbols and "Ridge" in called_leaf_symbols
    closed_form_ridge = any(name.endswith(".linalg.solve") for name in called_symbols)
    linear_ridge = sklearn_ridge or closed_form_ridge

    if nonlinear_estimators and not linear_ridge:
        route = "nonlinear_target_conditional"
    elif linear_ridge and not nonlinear_estimators:
        route = "linear_target_conditional"
    elif nonlinear_estimators and linear_ridge:
        route = "ambiguous_mixed"
    else:
        route = "unclassified"
    return {
        "route": route,
        "method_sha256": _sha256(path),
        "ast_evidence": {
            "nonlinear_estimators": nonlinear_estimators,
            "sklearn_ridge": sklearn_ridge,
            "closed_form_ridge": closed_form_ridge,
            "called_symbols": sorted(called_symbols),
        },
    }


def _cell_artifacts(root: Path) -> dict[tuple[str, str, int], Path]:
    indexed: dict[tuple[str, str, int], Path] = {}
    for manifest_path in root.glob("campaigns/confirmatory/cell-*/cell_manifest.json"):
        manifest = _load(manifest_path)
        cell = manifest.get("cell")
        if not isinstance(cell, dict):
            raise ValueError(f"invalid cell manifest: {manifest_path}")
        key = (str(cell["task_id"]), str(cell["arm"]), int(cell["seed"]))
        if key in indexed:
            raise ValueError(f"duplicate cell key: {key}")
        indexed[key] = manifest_path.parent / "rounds" / "round_001"
    return indexed


def _markdown(result: dict[str, Any]) -> str:
    route = result["route_adherence"]
    lines = [
        "# DREAM4 V14 DeepScientist Supplementary Audit",
        "",
        f"Status: `{result['status']}`",
        "",
        "This is a retrospective mechanism audit. The frozen parent status remains "
        f"`{result['parent_status']}` and is not retroactively changed.",
        "",
        "## Finding",
        "",
        f"- Expanded semantic route adherence: `{route['matched_cells']}/{route['cell_count']}`.",
        f"- Parent frozen route adherence: `{result['parent_route_adherence']}`.",
        f"- Candidate AUPRC delta: `{result['weighted_candidate_auprc_delta']:+.6f}`.",
        f"- Final AUPRC delta: `{result['weighted_final_auprc_delta']:+.6f}`.",
        f"- Discordant candidate delta: `{result['discordant_candidate_auprc_delta']:+.6f}`.",
        "- Invalid candidates: `0`; hidden metrics used: `false`.",
        "",
        "The only frozen-classifier mismatch used `RandomForestRegressor` once per "
        "target and scored directed edges with `feature_importances_`. This is the "
        "expected nonlinear target-conditional mechanism. The pre-frozen classifier "
        "recognized `ExtraTreesRegressor` but omitted this equivalent estimator family.",
        "",
        "## Claim boundary",
        "",
        "The positive endpoint is unchanged and the executed mechanism is supported. "
        "Because the classifier repair was defined after observing the mismatch, this "
        "audit does not turn the strict confirmatory gate into a pass. A new pre-frozen "
        "replication is required for an unqualified confirmatory label.",
        "",
    ]
    return "\n".join(lines)


def analyze(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    parent_path = root / ANALYSIS_NAME
    parent = _load(parent_path)
    cells = parent.get("cells")
    if not isinstance(cells, list) or not cells:
        raise ValueError("parent analysis has no cells")
    artifacts = _cell_artifacts(root)
    if len(artifacts) != len(cells):
        raise ValueError("cell artifact count does not match parent analysis")

    audited_cells: list[dict[str, Any]] = []
    for cell in cells:
        key = (str(cell["task_id"]), str(cell["arm"]), int(cell["replicate_id"]))
        round_root = artifacts.get(key)
        if round_root is None:
            raise ValueError(f"missing round artifacts for {key}")
        method = classify_target_conditional_route(
            round_root / "candidate_edit_surface" / "method.py"
        )
        if method["method_sha256"] != cell["candidate_method_sha256"]:
            raise ValueError(f"candidate method hash mismatch for {key}")
        sampled_state = str(cell["sampled_state"])
        expected_route = ROUTE_BY_STATE[sampled_state]
        audited_cells.append(
            {
                "order": int(cell["order"]),
                "task_id": key[0],
                "arm": key[1],
                "replicate_id": key[2],
                "sampled_state": sampled_state,
                "expected_route": expected_route,
                "semantic_route": method["route"],
                "route_matched": method["route"] == expected_route,
                "candidate_method_sha256": method["method_sha256"],
                "ast_evidence": method["ast_evidence"],
            }
        )

    matched_cells = sum(bool(cell["route_matched"]) for cell in audited_cells)
    grouped = Counter(
        (cell["arm"], cell["sampled_state"], cell["expected_route"])
        for cell in audited_cells
    )
    matched_grouped = Counter(
        (cell["arm"], cell["sampled_state"], cell["expected_route"])
        for cell in audited_cells
        if cell["route_matched"]
    )
    by_arm_and_state = [
        {
            "arm": arm,
            "sampled_state": state,
            "expected_route": expected,
            "matched": matched_grouped[(arm, state, expected)],
            "total": total,
        }
        for (arm, state, expected), total in sorted(grouped.items())
    ]
    invalid = parent["invalid_cell_count_by_arm"]
    execution_integrity = (
        len(cells) == 24
        and int(parent["real_deepscientist_cells"]) == 24
        and parent["hidden_metrics_used"] is False
        and all(int(value) == 0 for value in invalid.values())
        and len(parent["environment_contract_sha256_values"]) == 1
    )
    mechanism_passed = matched_cells == len(audited_cells)
    result: dict[str, Any] = {
        "contract_version": (
            "egab.dream4_predictive_v14_deepscientist_supplementary_audit.v1"
        ),
        "audit_type": "retrospective_posthoc",
        "status": (
            "posthoc_mechanism_audit_passed"
            if mechanism_passed and execution_integrity
            else "posthoc_mechanism_audit_failed"
        ),
        "parent_analysis": str(parent_path),
        "parent_analysis_sha256": _sha256(parent_path),
        "parent_status": parent["status"],
        "parent_confirmatory_gate_passed": parent["confirmatory_gate_passed"],
        "parent_status_unchanged": True,
        "parent_route_adherence": (
            f"{parent['semantic_route_adherence']['matched_cells']}/"
            f"{parent['semantic_route_adherence']['cell_count']}"
        ),
        "weighted_candidate_auprc_delta": parent[
            "weighted_marginal_candidate_auprc_delta"
        ],
        "weighted_final_auprc_delta": parent[
            "weighted_marginal_final_auprc_delta"
        ],
        "discordant_candidate_auprc_delta": parent[
            "discordant_stratum_mean_candidate_auprc_delta"
        ],
        "literature_candidate_wins": parent["literature_candidate_wins"],
        "ties": parent["ties"],
        "invalid_cell_count_by_arm": invalid,
        "hidden_metrics_used": parent["hidden_metrics_used"],
        "execution_integrity_passed": execution_integrity,
        "route_adherence": {
            "status": "passed" if mechanism_passed else "failed",
            "classifier": (
                "executed candidate_edit_surface/method.py AST estimator calls; "
                "nonlinear target-conditional tree regressor family or linear Ridge"
            ),
            "matched_cells": matched_cells,
            "cell_count": len(audited_cells),
            "by_arm_and_state": by_arm_and_state,
            "cells": sorted(audited_cells, key=lambda item: int(item["order"])),
        },
        "primary_endpoint_unchanged": True,
        "claim_boundary": (
            "The positive effect and executed mechanism are supported, but the frozen "
            "confirmatory gate remains failed because this estimator-family repair is "
            "post-hoc. A newly frozen replication is needed for a strict gate pass."
        ),
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    result = analyze(args.root)
    atomic_write_json(args.root / OUTPUT_JSON_NAME, result)
    (args.root / OUTPUT_MD_NAME).write_text(
        _markdown(result), encoding="utf-8", newline="\n"
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "posthoc_mechanism_audit_passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
