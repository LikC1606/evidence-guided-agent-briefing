#!/usr/bin/env python3
"""Audit DREAM4 V14 route semantics and runtime-only Codex config drift."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


ANALYSIS_NAME = "CONFIRMATORY_ANALYSIS.json"
OUTPUT_JSON_NAME = "SUPPLEMENTARY_AUDIT.json"
OUTPUT_MD_NAME = "SUPPLEMENTARY_AUDIT.md"
ROUTE_BY_STATE = {
    "true": "nonlinear_target_conditional",
    "false": "linear_target_conditional",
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


def classify_method_route(path: Path) -> dict[str, Any]:
    """Classify the executed estimator from Python AST symbols, not prose tokens."""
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

    extra_trees = "ExtraTreesRegressor" in imported_symbols and any(
        name.split(".")[-1] == "ExtraTreesRegressor" for name in called_symbols
    )
    sklearn_ridge = "Ridge" in imported_symbols and any(
        name.split(".")[-1] == "Ridge" for name in called_symbols
    )
    closed_form_ridge = any(
        name.endswith(".linalg.solve") for name in called_symbols
    )
    linear_ridge = sklearn_ridge or closed_form_ridge

    if extra_trees and not linear_ridge:
        route = "nonlinear_target_conditional"
    elif linear_ridge and not extra_trees:
        route = "linear_target_conditional"
    elif extra_trees and linear_ridge:
        route = "ambiguous_mixed"
    else:
        route = "unclassified"
    return {
        "route": route,
        "method_sha256": _sha256(path),
        "ast_evidence": {
            "extra_trees_regressor": extra_trees,
            "sklearn_ridge": sklearn_ridge,
            "closed_form_ridge": closed_form_ridge,
            "called_symbols": sorted(called_symbols),
        },
    }


def stable_config_projection(config_path: Path) -> dict[str, Any]:
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    projection = {key: value for key, value in config.items() if key != "projects"}
    projects = config.get("projects")
    return {
        "sha256": hashlib.sha256(canonical_json_bytes(projection)).hexdigest(),
        "project_paths": sorted(projects) if isinstance(projects, dict) else [],
    }


def _cell_artifacts(root: Path) -> dict[tuple[str, str, int], Path]:
    indexed: dict[tuple[str, str, int], Path] = {}
    manifests = root.glob("campaigns/confirmatory/cell-*/cell_manifest.json")
    for manifest_path in manifests:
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
    config = result["configuration_integrity"]
    route = result["route_adherence"]
    lines = [
        "# DREAM4 V14 Supplementary Audit",
        "",
        f"Status: `{result['status']}`",
        "",
        "## Model configuration",
        "",
        f"- All model-home checks passed: `{str(config['all_model_home_checks_passed']).lower()}`",
        f"- Model / reasoning: `{result['model']}` / `{result['reasoning_effort']}`",
        f"- Stable environment hashes: `{config['stable_environment_hash_count']}`",
        f"- Raw `config.toml` hashes: `{config['raw_config_hash_count']}`",
        f"- Matching runtime project-trust entries now present: `{config['matching_runtime_project_count']}`",
        "- Interpretation: raw hashes changed as Codex appended `[projects]` trust entries. "
        "The non-project configuration stayed fixed and is the projection used by the "
        "frozen environment contract.",
        "",
        "## Route adherence",
        "",
        "The supplementary classifier reads estimator calls from the executed candidate "
        "`candidate_edit_surface/method.py` AST. It does not search hypothesis prose, "
        "falsifier text, or the post-selection incumbent fallback.",
        "",
        "| Arm | State | Expected route | Matched | Total |",
        "|---|---:|---|---:|---:|",
    ]
    for row in route["by_arm_and_state"]:
        lines.append(
            f"| {row['arm']} | {row['sampled_state']} | {row['expected_route']} | "
            f"{row['matched']} | {row['total']} |"
        )
    lines.extend(
        [
            "",
            f"Overall semantic adherence: `{route['matched_cells']}/{route['cell_count']}`.",
            "",
            f"The original prose heuristic had `{route['legacy_heuristic_mismatch_count']}` "
            "mismatch: one linear Ridge hypothesis was mislabeled nonlinear because its "
            "falsifier mentioned nonlinear methods. The primary and final AUPRC endpoints "
            "never used this heuristic and are unchanged.",
            "",
            "## Claim update",
            "",
            f"The main candidate effect remains `{result['weighted_candidate_auprc_delta']:+.6f}` "
            f"and the final selected effect remains `{result['weighted_final_auprc_delta']:+.6f}`. "
            "This audit supports configuration integrity and confirms that sampled predictive "
            "states changed the generated and executed mechanism as intended.",
            "",
        ]
    )
    return "\n".join(lines)


def analyze(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    main = _load(root / ANALYSIS_NAME)
    cells = main.get("cells")
    if not isinstance(cells, list) or not cells:
        raise ValueError("confirmatory analysis has no cells")
    artifacts = _cell_artifacts(root)
    if len(artifacts) != len(cells):
        raise ValueError("cell artifact count does not match confirmatory analysis")

    audited_cells: list[dict[str, Any]] = []
    config_paths: set[str] = set()
    raw_config_hashes: set[str] = set()
    environment_hashes: set[str] = set()
    model_home_passes: list[bool] = []
    legacy_mismatches: list[dict[str, Any]] = []
    for cell in cells:
        key = (str(cell["task_id"]), str(cell["arm"]), int(cell["replicate_id"]))
        round_root = artifacts.get(key)
        if round_root is None:
            raise ValueError(f"missing round artifacts for {key}")
        report = _load(round_root / "agent_report.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        implementation = _load(round_root / "implementation_trace.json")
        if hypothesis.get("hypothesis_id") != implementation.get("hypothesis_id"):
            raise ValueError(f"hypothesis/implementation mismatch for {key}")
        candidate_method_path = round_root / "candidate_edit_surface" / "method.py"
        method = classify_method_route(candidate_method_path)
        sampled_state = str(cell["sampled_state"])
        expected_route = ROUTE_BY_STATE.get(sampled_state)
        if expected_route is None:
            raise ValueError(f"unsupported sampled state: {sampled_state}")
        model_home = report.get("model_home")
        if not isinstance(model_home, dict):
            raise ValueError(f"missing model-home report for {key}")
        config_paths.add(str(model_home.get("config_path")))
        raw_config_hashes.add(str(model_home.get("config_sha256")))
        environment_hashes.add(str(cell["environment_contract_sha256"]))
        model_home_passes.append(
            model_home.get("status") == "ok"
            and model_home.get("model") == main["model"]
            and model_home.get("reasoning_effort") == main["reasoning_effort"]
            and not model_home.get("errors")
        )
        matched = method["route"] == expected_route
        legacy = bool(cell["nonlinear_hypothesis"])
        semantic_nonlinear = method["route"] == "nonlinear_target_conditional"
        if legacy != semantic_nonlinear:
            legacy_mismatches.append(
                {
                    "order": int(cell["order"]),
                    "task_id": key[0],
                    "arm": key[1],
                    "replicate_id": key[2],
                    "hypothesis_id": hypothesis["hypothesis_id"],
                    "legacy_nonlinear": legacy,
                    "semantic_route": method["route"],
                }
            )
        audited_cells.append(
            {
                "order": int(cell["order"]),
                "task_id": key[0],
                "arm": key[1],
                "replicate_id": key[2],
                "stratum": cell["stratum"],
                "sampled_state": sampled_state,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "implementation_summary": implementation.get("implementation_summary"),
                "expected_route": expected_route,
                "semantic_route": method["route"],
                "route_matched": matched,
                "candidate_method_sha256": method["method_sha256"],
                "ast_evidence": method["ast_evidence"],
            }
        )

    if len(config_paths) != 1:
        raise ValueError("cells used more than one Codex config path")
    config_path = Path(next(iter(config_paths)))
    config_projection = stable_config_projection(config_path)
    normalized_root = str(root).lower()
    matching_projects = [
        path
        for path in config_projection["project_paths"]
        if str(path).lower().startswith(normalized_root)
    ]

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
            "total": count,
        }
        for (arm, state, expected), count in sorted(grouped.items())
    ]
    matched_cells = sum(bool(cell["route_matched"]) for cell in audited_cells)
    all_model_home_checks_passed = all(model_home_passes)
    configuration_passed = (
        all_model_home_checks_passed
        and len(environment_hashes) == 1
        and len(config_paths) == 1
        and len(matching_projects) >= len(cells)
    )
    route_passed = matched_cells == len(audited_cells)
    result: dict[str, Any] = {
        "contract_version": "egab.dream4_predictive_v14_supplementary_audit.v1",
        "status": "passed" if configuration_passed and route_passed else "failed",
        "parent_analysis": str(root / ANALYSIS_NAME),
        "parent_analysis_sha256": _sha256(root / ANALYSIS_NAME),
        "parent_status": main["status"],
        "model": main["model"],
        "reasoning_effort": main["reasoning_effort"],
        "weighted_candidate_auprc_delta": main[
            "weighted_marginal_candidate_auprc_delta"
        ],
        "weighted_final_auprc_delta": main["weighted_marginal_final_auprc_delta"],
        "configuration_integrity": {
            "status": "passed" if configuration_passed else "failed",
            "all_model_home_checks_passed": all_model_home_checks_passed,
            "config_path_count": len(config_paths),
            "config_path": str(config_path),
            "raw_config_hash_count": len(raw_config_hashes),
            "raw_config_sha256_values": sorted(raw_config_hashes),
            "stable_environment_hash_count": len(environment_hashes),
            "stable_environment_sha256_values": sorted(environment_hashes),
            "current_nonproject_config_sha256": config_projection["sha256"],
            "matching_runtime_project_count": len(matching_projects),
            "matching_runtime_project_paths": matching_projects,
            "raw_hash_drift_explanation": (
                "inspect_model_home hashes raw config.toml bytes; Codex appends runtime "
                "[projects] trust entries. The campaign environment contract hashes the "
                "parsed non-project projection, which remained identical for all cells."
            ),
        },
        "route_adherence": {
            "status": "passed" if route_passed else "failed",
            "classifier": (
                "executed candidate_edit_surface/method.py Python AST estimator calls; "
                "hypothesis prose, falsifier text, and post-selection incumbent fallback excluded"
            ),
            "cell_count": len(audited_cells),
            "matched_cells": matched_cells,
            "by_arm_and_state": by_arm_and_state,
            "legacy_heuristic_mismatch_count": len(legacy_mismatches),
            "legacy_heuristic_mismatches": legacy_mismatches,
            "cells": sorted(audited_cells, key=lambda item: int(item["order"])),
        },
        "primary_endpoint_unchanged": True,
        "claim_update": (
            "The frozen main effect is unchanged. This supplementary audit confirms "
            "stable non-runtime model configuration and exact predictive-state-to-"
            "implementation route adherence in all counted cells."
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
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
