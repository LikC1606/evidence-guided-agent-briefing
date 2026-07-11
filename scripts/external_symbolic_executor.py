#!/usr/bin/env python3
"""Frozen strategy executor for the external symbolic experiment."""

from __future__ import annotations

import ast
import csv
import json
import math
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import sympy

from scripts.symbolic_feature_library import feature_specs
from scripts.symbolic_strategy_contract import fallback_strategy, validate_strategy


MAX_COMPLEXITY = 120
SAFE_FUNCTIONS = {
    "abs": sympy.Abs,
    "cos": sympy.cos,
    "exp": sympy.exp,
    "log": sympy.log,
    "sin": sympy.sin,
    "sqrt": sympy.sqrt,
}


@dataclass(frozen=True)
class PrunedExpression:
    expression: str
    complexity: int
    pruned: bool


@dataclass(frozen=True)
class PublicFrame:
    row_ids: list[str]
    variables: list[str]
    inputs: np.ndarray
    labels: np.ndarray | None


@dataclass(frozen=True)
class Feature:
    expression: str
    train_values: np.ndarray
    validation_values: np.ndarray


def ast_complexity(expression: str) -> int:
    return sum(1 for _ in ast.walk(ast.parse(expression, mode="eval")))


def _flatten_additions(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [*_flatten_additions(node.left), *_flatten_additions(node.right)]
    return [node]


def prune_expression(expression: str, max_complexity: int = MAX_COMPLEXITY) -> PrunedExpression:
    if type(max_complexity) is not int or max_complexity < 2:
        raise ValueError("max_complexity must be an integer of at least 2")
    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError:
        compact = "0"
        return PrunedExpression(compact, ast_complexity(compact), compact != expression)
    terms = _flatten_additions(parsed.body)
    compact = expression
    while terms:
        body = terms[0]
        for term in terms[1:]:
            body = ast.BinOp(left=body, op=ast.Add(), right=term)
        compact = ast.unparse(ast.fix_missing_locations(ast.Expression(body=body)))
        if ast_complexity(compact) <= max_complexity:
            break
        terms.pop()
    if not terms:
        compact = "0"
    return PrunedExpression(compact, ast_complexity(compact), compact != expression)


def parse_safe_expression(expression: str, variables: list[str]) -> sympy.Expr:
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    symbols = {name: sympy.Symbol(name, real=True) for name in variables}

    def convert(node: ast.AST) -> sympy.Expr:
        if isinstance(node, ast.Expression):
            return convert(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            if not math.isfinite(float(node.value)):
                raise ValueError("expression constants must be finite")
            return sympy.sympify(node.value)
        if isinstance(node, ast.Name) and node.id in symbols:
            return symbols[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = convert(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left = convert(node.left)
            right = convert(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                return left**right
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in SAFE_FUNCTIONS
            and len(node.args) == 1
            and not node.keywords
        ):
            return SAFE_FUNCTIONS[node.func.id](convert(node.args[0]))
        raise ValueError("expression contains unsupported syntax")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as error:
        raise ValueError("expression contains invalid syntax") from error
    result = convert(parsed)
    if not result.free_symbols.issubset(set(symbols.values())):
        raise ValueError("expression contains an unknown variable")
    return result


@lru_cache(maxsize=4096)
def _compiled_expression(expression: str, variables: tuple[str, ...]) -> Any:
    parsed = parse_safe_expression(expression, list(variables))
    symbols = [sympy.Symbol(name, real=True) for name in variables]
    return sympy.lambdify(symbols, parsed, modules="numpy")


def evaluate_expression(expression: str, variables: list[str], inputs: np.ndarray) -> np.ndarray:
    evaluator = _compiled_expression(expression, tuple(variables))
    with np.errstate(all="ignore"):
        values = np.asarray(evaluator(*[inputs[:, index] for index in range(len(variables))]), dtype=float)
    if values.ndim == 0:
        values = np.full(len(inputs), float(values))
    values = values.reshape(-1)
    if len(values) != len(inputs) or not np.all(np.isfinite(values)):
        raise ValueError("expression produced non-finite values")
    return values


def load_public_frame(path: Path, variables: list[str], require_labels: bool) -> PublicFrame:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"public data file is empty: {path}")
    required = {"row_id", *variables, *( ["y"] if require_labels else [])}
    if not required.issubset(rows[0]):
        raise ValueError(f"public data file has wrong columns: {path}")
    if not require_labels and "y" in rows[0]:
        raise ValueError(f"unlabeled public data unexpectedly contains y: {path}")
    inputs = np.asarray([[float(row[name]) for name in variables] for row in rows], dtype=float)
    labels = np.asarray([float(row["y"]) for row in rows], dtype=float) if require_labels else None
    if not np.all(np.isfinite(inputs)) or (labels is not None and not np.all(np.isfinite(labels))):
        raise ValueError(f"public data contains non-finite values: {path}")
    return PublicFrame([row["row_id"] for row in rows], list(variables), inputs, labels)


def normalized_mse(labels: np.ndarray, predictions: np.ndarray) -> float:
    with np.errstate(all="ignore"):
        mse = float(np.mean((labels - predictions) ** 2))
        variance = float(np.mean((labels - float(np.mean(labels))) ** 2))
        scale = variance if variance > 1e-15 else max(float(np.mean(labels**2)), 1.0)
    value = mse / scale
    return value if math.isfinite(value) else 1_000_000.0


def _build_features(
    specs: list[str], variables: list[str], train_inputs: np.ndarray, validation_inputs: np.ndarray
) -> list[Feature]:
    features: list[Feature] = []
    for expression in specs:
        try:
            train_values = evaluate_expression(expression, variables, train_inputs)
            validation_values = evaluate_expression(expression, variables, validation_inputs)
        except (ValueError, TypeError, OverflowError):
            continue
        if float(np.std(train_values)) < 1e-14 and expression != "1":
            continue
        features.append(Feature(expression, train_values, validation_values))
    if not features:
        raise ValueError("family produced no finite features")
    return features


def _render_expression(coefficients: np.ndarray, features: list[Feature]) -> str:
    terms = [f"({format(float(coefficient), '.12g')})*({feature.expression})" for coefficient, feature in zip(coefficients, features)]
    return " + ".join(terms) if terms else "0"


def _sparse_projection_fit(
    train: PublicFrame,
    validation: PublicFrame,
    features: list[Feature],
    max_terms: int,
) -> tuple[str, float]:
    train_matrix = np.column_stack([feature.train_values for feature in features])
    scales = np.linalg.norm(train_matrix, axis=0)
    safe_scales = np.where(scales > 1e-14, scales, 1.0)
    normalized_matrix = train_matrix / safe_scales
    normalized_coefficients, *_ = np.linalg.lstsq(normalized_matrix, train.labels, rcond=None)
    ranked = sorted(
        range(len(features)),
        key=lambda index: (-abs(float(normalized_coefficients[index])), features[index].expression),
    )
    best_expression = "0"
    best_nmse = float("inf")
    for term_count in range(1, max_terms + 1):
        selected = [features[index] for index in ranked[:term_count]]
        selected_train = np.column_stack([feature.train_values for feature in selected])
        selected_validation = np.column_stack([feature.validation_values for feature in selected])
        coefficients, *_ = np.linalg.lstsq(selected_train, train.labels, rcond=None)
        impacts = np.abs(coefficients) * np.linalg.norm(selected_train, axis=0)
        maximum_impact = float(np.max(impacts)) if len(impacts) else 0.0
        keep = [index for index, impact in enumerate(impacts) if impact > maximum_impact * 1e-10]
        if keep and len(keep) < len(selected):
            selected = [selected[index] for index in keep]
            selected_train = selected_train[:, keep]
            selected_validation = selected_validation[:, keep]
            coefficients, *_ = np.linalg.lstsq(selected_train, train.labels, rcond=None)
        score = normalized_mse(validation.labels, selected_validation @ coefficients)
        if score < best_nmse:
            best_nmse = score
            best_expression = _render_expression(coefficients, selected)
        if score <= 1e-14:
            return best_expression, best_nmse
    return best_expression, best_nmse


def _division_feature_groups(features: list[Feature]) -> list[list[Feature]]:
    grouped: dict[str, list[Feature]] = {}
    for feature in features:
        try:
            parsed = ast.parse(feature.expression, mode="eval").body
        except SyntaxError:
            continue
        if isinstance(parsed, ast.BinOp) and isinstance(parsed.op, ast.Div):
            key = ast.dump(parsed.right, include_attributes=False)
            grouped.setdefault(key, []).append(feature)
    return [grouped[key] for key in sorted(grouped)]


def _fit_family(
    train: PublicFrame,
    validation: PublicFrame,
    row: dict[str, Any],
    family: str,
) -> tuple[str, float]:
    if train.labels is None or validation.labels is None:
        raise ValueError("family fitting requires public labels")
    specs = feature_specs(family, row, train.variables)
    features = _build_features(specs, train.variables, train.inputs, validation.inputs)
    selected: list[Feature] = []
    remaining = list(features)
    best_expression = "0"
    best_nmse = float("inf")
    max_terms = min(int(row["max_terms"]), len(features))
    if row["fit_constants"]:
        projection_groups = _division_feature_groups(features) if family == "rational" else []
        projection_groups.append(features)
        for projection_features in projection_groups:
            expression, score = _sparse_projection_fit(
                train,
                validation,
                projection_features,
                min(max_terms, len(projection_features)),
            )
            if score < best_nmse:
                best_expression, best_nmse = expression, score
            if best_nmse <= 1e-14:
                return best_expression, best_nmse
        if family == "rational":
            return best_expression, best_nmse
    for _ in range(max_terms):
        options: list[tuple[float, str, Feature, np.ndarray]] = []
        for feature in remaining:
            candidate_features = [*selected, feature]
            train_matrix = np.column_stack([item.train_values for item in candidate_features])
            validation_matrix = np.column_stack([item.validation_values for item in candidate_features])
            if row["fit_constants"]:
                coefficients, *_ = np.linalg.lstsq(train_matrix, train.labels, rcond=None)
            else:
                coefficients = np.ones(len(candidate_features), dtype=float)
            predictions = validation_matrix @ coefficients
            score = normalized_mse(validation.labels, predictions)
            options.append((score, feature.expression, feature, coefficients))
        score, _, chosen, coefficients = min(options, key=lambda item: (item[0], item[1]))
        selected.append(chosen)
        remaining.remove(chosen)
        if score < best_nmse:
            best_nmse = score
            best_expression = _render_expression(coefficients, selected)
    return best_expression, best_nmse


def _load_manifest(public_root: Path) -> dict[str, Any]:
    manifest = json.loads((public_root / "manifest.json").read_text(encoding="utf-8"))
    problems = manifest.get("problems")
    if not isinstance(problems, list) or not problems:
        raise ValueError("public manifest must contain problems")
    return manifest


def execute_strategy(public_root: Path, strategy: dict[str, Any]) -> dict[str, Any]:
    public_root = public_root.expanduser().resolve()
    manifest = _load_manifest(public_root)
    formula_ids = [str(problem["formula_id"]) for problem in manifest["problems"]]
    round_index = strategy.get("round") if isinstance(strategy, dict) else None
    if type(round_index) is not int or not 1 <= round_index <= 4:
        round_index = 1
    strategy_errors = validate_strategy(strategy, formula_ids)
    effective_strategy = fallback_strategy(formula_ids, round_index) if strategy_errors else strategy
    strategy_by_id = {row["formula_id"]: row for row in effective_strategy["formula_strategies"]}

    candidates: list[dict[str, Any]] = []
    for problem in manifest["problems"]:
        formula_id = str(problem["formula_id"])
        variables = [str(name) for name in problem["variables"]]
        problem_root = public_root / "problems" / formula_id
        train = load_public_frame(problem_root / "train.csv", variables, require_labels=True)
        validation = load_public_frame(problem_root / "validation.csv", variables, require_labels=True)
        row = strategy_by_id[formula_id]
        requested_family = str(row["family"])
        selected_family = requested_family
        fallback_used = bool(strategy_errors)
        try:
            expression, _ = _fit_family(train, validation, row, selected_family)
        except (ValueError, TypeError, OverflowError, np.linalg.LinAlgError):
            fallback_used = True
            selected_family = "linear"
            fallback_row = fallback_strategy([formula_id], round_index)["formula_strategies"][0]
            try:
                expression, _ = _fit_family(train, validation, fallback_row, "linear")
            except (ValueError, TypeError, OverflowError, np.linalg.LinAlgError):
                expression = "0"
        pruned = prune_expression(expression, MAX_COMPLEXITY)
        candidates.append(
            {
                "formula_id": formula_id,
                "expression": pruned.expression,
                "selected_family": selected_family,
                "fallback_used": fallback_used,
                "pruned": pruned.pruned,
                "complexity": pruned.complexity,
            }
        )
    return {
        "contract_version": "egab.symbolic_submission.v1",
        "round": round_index,
        "strategy_valid": not strategy_errors,
        "strategy_errors": strategy_errors,
        "candidates": candidates,
    }
