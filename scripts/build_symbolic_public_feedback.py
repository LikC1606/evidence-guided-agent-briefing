#!/usr/bin/env python3
"""Build validation-only feedback without exposing private scorer state."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from scripts.external_symbolic_executor import ast_complexity, evaluate_expression, load_public_frame, normalized_mse


FORBIDDEN_TERMS = {"answer_key", "hidden", "source_id", "source_url", "test_y", "true_expression"}
PUBLIC_INVALID_NMSE = 1_000_000.0


def assert_no_forbidden_content(payload: Any) -> None:
    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                normalized_key = str(key).lower()
                if any(term in normalized_key for term in FORBIDDEN_TERMS):
                    raise ValueError(f"forbidden public feedback key: {key}")
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, str):
            normalized_value = value.lower()
            if any(term in normalized_value for term in FORBIDDEN_TERMS):
                raise ValueError(f"forbidden public feedback value: {value}")

    visit(payload)


def build_public_feedback(
    public_root: Path, strategy: dict[str, Any], submission: dict[str, Any]
) -> dict[str, Any]:
    public_root = public_root.expanduser().resolve()
    manifest = json.loads((public_root / "manifest.json").read_text(encoding="utf-8"))
    candidates = {
        str(row["formula_id"]): row
        for row in submission.get("candidates", [])
        if isinstance(row, dict) and isinstance(row.get("formula_id"), str)
    }
    per_problem: list[dict[str, Any]] = []
    for problem in manifest["problems"]:
        formula_id = str(problem["formula_id"])
        variables = [str(name) for name in problem["variables"]]
        validation = load_public_frame(
            public_root / "problems" / formula_id / "validation.csv", variables, require_labels=True
        )
        candidate = candidates.get(formula_id, {})
        expression = candidate.get("expression")
        valid = False
        complexity = 0
        public_nmse = PUBLIC_INVALID_NMSE
        residual_mean = 0.0
        residual_mean_absolute = PUBLIC_INVALID_NMSE
        residual_max_absolute = PUBLIC_INVALID_NMSE
        if isinstance(expression, str) and validation.labels is not None:
            try:
                complexity = ast_complexity(expression)
                if complexity > 120:
                    raise ValueError("expression exceeds complexity limit")
                predictions = evaluate_expression(expression, variables, validation.inputs)
                residuals = validation.labels - predictions
                public_nmse = normalized_mse(validation.labels, predictions)
                residual_mean = float(np.mean(residuals))
                residual_mean_absolute = float(np.mean(np.abs(residuals)))
                residual_max_absolute = float(np.max(np.abs(residuals)))
                valid = all(
                    math.isfinite(value)
                    for value in [public_nmse, residual_mean, residual_mean_absolute, residual_max_absolute]
                )
            except (SyntaxError, ValueError, TypeError, OverflowError):
                valid = False
        per_problem.append(
            {
                "formula_id": formula_id,
                "valid": valid,
                "public_validation_nmse": public_nmse,
                "complexity": complexity,
                "selected_family": str(candidate.get("selected_family", "missing")),
                "fallback_used": bool(candidate.get("fallback_used", False)),
                "pruned": bool(candidate.get("pruned", False)),
                "residual_mean": residual_mean,
                "residual_mean_absolute": residual_mean_absolute,
                "residual_max_absolute": residual_max_absolute,
            }
        )
    feedback = {
        "contract_version": "egab.symbolic_public_feedback.v1",
        "round": strategy.get("round"),
        "formula_count": len(per_problem),
        "invalid_count": sum(not row["valid"] for row in per_problem),
        "mean_public_validation_nmse": float(np.mean([row["public_validation_nmse"] for row in per_problem])),
        "per_problem": per_problem,
    }
    assert_no_forbidden_content(feedback)
    return feedback
