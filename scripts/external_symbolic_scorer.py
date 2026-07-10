#!/usr/bin/env python3
"""Private hidden scorer for frozen symbolic submissions."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import sympy

from scripts.external_symbolic_executor import (
    ast_complexity,
    evaluate_expression,
    load_public_frame,
    normalized_mse,
    parse_safe_expression,
)


INVALID_NMSE_PENALTY = 1_000_000.0


def _private_path(private_root: Path, relative_path: str) -> Path:
    candidate = (private_root / relative_path).resolve()
    try:
        candidate.relative_to(private_root)
    except ValueError as error:
        raise ValueError("answer key path escapes private root") from error
    return candidate


def _load_labels(path: Path) -> tuple[list[str], np.ndarray]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or set(rows[0]) != {"row_id", "y"}:
        raise ValueError(f"invalid hidden label file: {path}")
    labels = np.asarray([float(row["y"]) for row in rows], dtype=float)
    if not np.all(np.isfinite(labels)):
        raise ValueError(f"hidden label file contains non-finite values: {path}")
    return [row["row_id"] for row in rows], labels


def _candidate_map(submission: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], set[str]]:
    candidates = submission.get("candidates") if isinstance(submission, dict) else None
    if not isinstance(candidates, list):
        return {}, set()
    by_id: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, dict) or not isinstance(candidate.get("formula_id"), str):
            continue
        formula_id = candidate["formula_id"]
        if formula_id in by_id:
            duplicates.add(formula_id)
            continue
        by_id[formula_id] = candidate
    return by_id, duplicates


def _is_exact(expression: str, true_expression: str, variables: list[str]) -> bool:
    candidate = parse_safe_expression(expression, variables)
    truth = parse_safe_expression(true_expression, variables)
    try:
        return sympy.simplify(candidate - truth) == 0
    except (TypeError, ValueError, NotImplementedError):
        return False


def score_submission(
    public_root: Path, answer_key_path: Path, submission: dict[str, Any]
) -> dict[str, Any]:
    public_root = public_root.expanduser().resolve()
    answer_key_path = answer_key_path.expanduser().resolve()
    private_root = answer_key_path.parent
    answer_key = json.loads(answer_key_path.read_text(encoding="utf-8"))
    if answer_key.get("contract_version") != "egab.symbolic_answer_key.v1":
        raise ValueError("invalid symbolic answer key contract")
    manifest = json.loads((public_root / "manifest.json").read_text(encoding="utf-8"))
    public_by_id = {str(row["formula_id"]): row for row in manifest["problems"]}
    key_rows = answer_key.get("problems")
    if not isinstance(key_rows, list) or set(public_by_id) != {str(row.get("formula_id")) for row in key_rows}:
        raise ValueError("public manifest and private answer key do not match")
    candidates, duplicates = _candidate_map(submission)

    per_problem: list[dict[str, Any]] = []
    for key_row in key_rows:
        formula_id = str(key_row["formula_id"])
        problem = public_by_id[formula_id]
        variables = [str(name) for name in problem["variables"]]
        labels_path = _private_path(private_root, str(key_row["hidden_labels_path"]))
        metadata_path = _private_path(private_root, str(key_row["source_metadata_path"]))
        label_ids, labels = _load_labels(labels_path)
        frame = load_public_frame(
            public_root / "problems" / formula_id / "hidden_inputs.csv", variables, require_labels=False
        )
        if frame.row_ids != label_ids:
            raise ValueError(f"hidden row IDs do not align for {formula_id}")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        solve_threshold = float(metadata["solve_nmse_threshold"])
        complexity_threshold = int(metadata["complexity_threshold"])
        candidate = candidates.get(formula_id)
        status = "missing_candidate"
        nmse = INVALID_NMSE_PENALTY
        complexity = 0
        exact = False
        expression = candidate.get("expression") if isinstance(candidate, dict) else None
        if candidate is not None and formula_id not in duplicates and isinstance(expression, str):
            try:
                complexity = ast_complexity(expression)
                if complexity > complexity_threshold:
                    raise ValueError("expression exceeds complexity threshold")
                predictions = evaluate_expression(expression, variables, frame.inputs)
                nmse = normalized_mse(labels, predictions)
                exact = _is_exact(expression, str(metadata["true_expression"]), variables)
                status = "solved" if nmse <= solve_threshold else "attempted"
            except (SyntaxError, ValueError, TypeError, OverflowError):
                status = "invalid_expression"
                nmse = INVALID_NMSE_PENALTY
                exact = False
        elif candidate is not None:
            status = "invalid_expression"
        per_problem.append(
            {
                "formula_id": formula_id,
                "status": status,
                "solved": status == "solved",
                "exact_symbolic_equiv": exact,
                "hidden_nmse": nmse,
                "complexity": complexity,
                "selected_family": str(candidate.get("selected_family", "unreported"))
                if isinstance(candidate, dict)
                else "missing",
                "fallback_used": bool(candidate.get("fallback_used", False)) if isinstance(candidate, dict) else False,
                "pruned": bool(candidate.get("pruned", False)) if isinstance(candidate, dict) else False,
            }
        )

    formula_count = len(per_problem)
    solved_count = sum(row["solved"] for row in per_problem)
    invalid_count = sum(row["status"] in {"invalid_expression", "missing_candidate"} for row in per_problem)
    hidden_nmses = np.asarray([row["hidden_nmse"] for row in per_problem], dtype=float)
    complexities = np.asarray([row["complexity"] for row in per_problem], dtype=float)
    metrics = {
        "contract_version": "egab.symbolic_metrics.v1",
        "formula_count": formula_count,
        "solved_count": solved_count,
        "success_rate": solved_count / formula_count,
        "exact_symbolic_equiv_count": sum(row["exact_symbolic_equiv"] for row in per_problem),
        "invalid_count": invalid_count,
        "mean_hidden_nmse": float(np.mean(hidden_nmses)),
        "median_hidden_nmse": float(np.median(hidden_nmses)),
        "mean_complexity": float(np.mean(complexities)),
        "per_problem": per_problem,
    }
    if not all(math.isfinite(float(metrics[key])) for key in ["success_rate", "mean_hidden_nmse", "median_hidden_nmse", "mean_complexity"]):
        raise ValueError("scorer produced non-finite aggregate metrics")
    return metrics
