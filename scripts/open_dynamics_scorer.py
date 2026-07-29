#!/usr/bin/env python3
"""Frozen scorer for the open two-state dynamics benchmark."""

from __future__ import annotations

import argparse
import ast
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


ALLOWED_FUNCTIONS = {
    "sin": np.sin,
    "cos": np.cos,
    "exp": np.exp,
    "log": np.log,
    "sqrt": np.sqrt,
    "abs": np.abs,
    "tanh": np.tanh,
}
ALLOWED_NAMES = {"x", "y", "pi", "e", *ALLOWED_FUNCTIONS}
ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
    ast.USub,
    ast.UAdd,
)
INVALID_NMSE = 1_000_000.0


def _validated_tree(expression: str) -> ast.Expression:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("invalid expression syntax") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 128:
        raise ValueError("expression is too complex")
    for node in nodes:
        if not isinstance(node, ALLOWED_NODES):
            raise ValueError(f"disallowed node: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in ALLOWED_NAMES:
            raise ValueError(f"disallowed name: {node.id}")
        if isinstance(node, ast.Call):
            if (
                not isinstance(node.func, ast.Name)
                or node.func.id not in ALLOWED_FUNCTIONS
                or len(node.args) != 1
                or node.keywords
            ):
                raise ValueError("disallowed function call")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValueError("disallowed constant")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            exponent = node.right
            if isinstance(exponent, ast.Constant) and isinstance(exponent.value, (int, float)):
                exponent_value = float(exponent.value)
            elif (
                isinstance(exponent, ast.UnaryOp)
                and isinstance(exponent.op, (ast.USub, ast.UAdd))
                and isinstance(exponent.operand, ast.Constant)
                and isinstance(exponent.operand.value, (int, float))
            ):
                sign = -1.0 if isinstance(exponent.op, ast.USub) else 1.0
                exponent_value = sign * float(exponent.operand.value)
            else:
                exponent_value = math.inf
            if abs(exponent_value) > 8:
                raise ValueError("disallowed power")
    return tree


def evaluate_expression(expression: str, *, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    tree = _validated_tree(expression)
    namespace = {
        "x": np.asarray(x, dtype=float),
        "y": np.asarray(y, dtype=float),
        "pi": math.pi,
        "e": math.e,
        **ALLOWED_FUNCTIONS,
    }
    with np.errstate(all="ignore"):
        values = eval(compile(tree, "<open-dynamics-expression>", "eval"), {"__builtins__": {}}, namespace)
    values = np.asarray(values, dtype=float)
    if values.shape == ():
        values = np.full_like(namespace["x"], float(values))
    if values.shape != namespace["x"].shape:
        raise ValueError("expression output shape mismatch")
    if not np.all(np.isfinite(values)):
        raise ValueError("expression produced non-finite values")
    return values


def _nmse(actual: np.ndarray, predicted: np.ndarray) -> float:
    denominator = float(np.var(actual))
    if denominator < 1e-12:
        denominator = 1.0
    return float(np.mean(np.square(actual - predicted)) / denominator)


def score_submission(
    inputs_path: str | Path,
    labels_path: str | Path,
    submission_path: str | Path,
    *,
    solve_threshold: float = 1e-3,
) -> dict[str, Any]:
    inputs = pd.read_csv(inputs_path)
    labels = pd.read_csv(labels_path)
    merged = inputs.merge(labels, on="row_id", how="inner", validate="one_to_one")
    if len(merged) != len(inputs) or len(merged) != len(labels):
        raise ValueError("input and label row IDs do not match")
    payload = json.loads(Path(submission_path).read_text(encoding="utf-8"))
    expressions = payload.get("expressions", {}) if isinstance(payload, dict) else {}

    rows: dict[str, dict[str, Any]] = {}
    invalid_count = 0
    solved_count = 0
    for target in ("rate_x", "rate_y"):
        expression = str(expressions.get(target, "")).strip()
        try:
            predicted = evaluate_expression(
                expression,
                x=merged["x"].to_numpy(dtype=float),
                y=merged["y"].to_numpy(dtype=float),
            )
            value = _nmse(merged[target].to_numpy(dtype=float), predicted)
            error = None
        except Exception as exc:
            value = INVALID_NMSE
            error = str(exc)
            invalid_count += 1
        solved = value <= solve_threshold
        solved_count += int(solved)
        rows[target] = {
            "expression": expression,
            "nmse": value,
            "solved": solved,
            "error": error,
        }

    mean_nmse = float(np.mean([row["nmse"] for row in rows.values()]))
    return {
        "schema_version": 1,
        "status": "ok",
        "mean_nmse": mean_nmse,
        "solved_count": solved_count,
        "success_rate": solved_count / 2,
        "invalid_count": invalid_count,
        "solve_threshold": solve_threshold,
        "per_equation": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    metrics = score_submission(args.inputs, args.labels, args.submission)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
