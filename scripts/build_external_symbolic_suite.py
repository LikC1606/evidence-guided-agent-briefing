#!/usr/bin/env python3
"""Build deterministic public/private symbolic-discovery suites."""

from __future__ import annotations

import ast
import copy
import csv
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import sympy

from scripts.external_symbolic_catalog import CATALOG_VERSION, validate_catalog_payload


PUBLIC_SAMPLE_COUNTS = {"train": 96, "validation": 96, "hidden": 192}
ALLOWED_FUNCTIONS = {
    "abs": sympy.Abs,
    "cos": sympy.cos,
    "exp": sympy.exp,
    "log": sympy.log,
    "sin": sympy.sin,
    "sqrt": sympy.sqrt,
}


def _json_text(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json_text(payload), encoding="utf-8")


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _parse_expression(expression: str, variables: list[str]) -> sympy.Expr:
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
            operand = convert(node.operand)
            return operand if isinstance(node.op, ast.UAdd) else -operand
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
            and node.func.id in ALLOWED_FUNCTIONS
            and len(node.args) == 1
            and not node.keywords
        ):
            return ALLOWED_FUNCTIONS[node.func.id](convert(node.args[0]))
        raise ValueError(f"unsupported expression syntax: {ast.dump(node, include_attributes=False)}")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as error:
        raise ValueError(f"invalid true_expression: {error.msg}") from error
    result = convert(parsed)
    expected_symbols = set(symbols.values())
    if result.free_symbols != expected_symbols:
        found = sorted(str(symbol) for symbol in result.free_symbols)
        raise ValueError(f"true_expression variables do not match catalog variables: {found}")
    return result


def _validate_ranges(row: dict[str, Any], variables: list[str], field: str) -> None:
    ranges = row.get(field)
    if not isinstance(ranges, dict) or set(ranges) != set(variables):
        raise ValueError(f"{field} must define exactly the catalog variables")
    for variable in variables:
        bounds = ranges[variable]
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError(f"{field}.{variable} must contain two bounds")
        low, high = bounds
        if type(low) not in {int, float} or type(high) not in {int, float}:
            raise ValueError(f"{field}.{variable} bounds must be numeric")
        if not math.isfinite(float(low)) or not math.isfinite(float(high)) or not low < high:
            raise ValueError(f"{field}.{variable} bounds must be finite and increasing")


def _production_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    errors = validate_catalog_payload(payload, require_production_counts=True)
    if errors:
        raise ValueError("production source catalog is invalid: " + "; ".join(errors))
    rows: list[dict[str, Any]] = []
    for original in payload["problems"]:
        variables = [row["canonical_name"] for row in original["variables"]]
        domains = original["sampling"]["domains"]
        rows.append(
            {
                "source_id": original["problem_id"],
                "source_url": original["source"]["metadata_url"],
                "category": original["tags"]["executor_family"],
                "variables": variables,
                "true_expression": original["equation"]["canonical"],
                "train_ranges": copy.deepcopy(domains["train"]),
                "validation_ranges": copy.deepcopy(domains["validation"]),
                "hidden_ranges": copy.deepcopy(domains["hidden"]),
                "expression_hash": original["hashes"]["expression_sha256"],
                "split": original["split"],
                "_production_contract": copy.deepcopy(original),
            }
        )
    return rows


def _legacy_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("problems", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list) or not rows:
        raise ValueError("source catalog must contain problems")

    validated: list[dict[str, Any]] = []
    source_ids: set[str] = set()
    expression_hashes: set[str] = set()
    for index, original in enumerate(rows):
        if not isinstance(original, dict):
            raise ValueError(f"catalog problem at index {index} must be an object")
        row = copy.deepcopy(original)
        source_id = row.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            raise ValueError(f"invalid source_id at index {index}")
        if source_id in source_ids:
            raise ValueError(f"duplicate source_id: {source_id}")
        source_ids.add(source_id)

        source_url = row.get("source_url")
        if not isinstance(source_url, str) or not source_url.startswith("https://"):
            raise ValueError(f"source_url must be HTTPS for {source_id}")
        category = row.get("category")
        if not isinstance(category, str) or not category:
            raise ValueError(f"category is required for {source_id}")
        variables = row.get("variables")
        if (
            not isinstance(variables, list)
            or not variables
            or any(not isinstance(name, str) or not name for name in variables)
            or len(variables) != len(set(variables))
        ):
            raise ValueError(f"variables must be unique non-empty strings for {source_id}")
        expression = row.get("true_expression")
        if not isinstance(expression, str) or not expression:
            raise ValueError(f"true_expression is required for {source_id}")
        parsed_expression = _parse_expression(expression, variables)
        expression_hash = _sha256_bytes(sympy.srepr(parsed_expression).encode("utf-8"))
        if expression_hash in expression_hashes:
            raise ValueError(f"duplicate true_expression for {source_id}")
        expression_hashes.add(expression_hash)
        for field in ["train_ranges", "validation_ranges", "hidden_ranges"]:
            _validate_ranges(row, variables, field)
        row["expression_hash"] = expression_hash
        validated.append(row)
    return validated


def read_catalog(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("source catalog must be a JSON object")
    if payload.get("catalog_version") == CATALOG_VERSION:
        return _production_rows(payload)
    return _legacy_rows(payload)


def split_catalog_rows(
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    pilot_count: int,
    paper_count: int,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if payload.get("catalog_version") == CATALOG_VERSION:
        development = [copy.deepcopy(row) for row in rows if row["split"] == "development"]
        evaluation = [copy.deepcopy(row) for row in rows if row["split"] == "evaluation"]
        if (len(development), len(evaluation)) != (pilot_count, paper_count):
            raise ValueError("explicit catalog split does not match requested counts")
        return development, evaluation
    return choose_disjoint(rows, pilot_count, paper_count, seed)


def choose_disjoint(
    rows: list[dict[str, Any]], pilot_count: int, paper_count: int, seed: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if type(pilot_count) is not int or type(paper_count) is not int or pilot_count < 1 or paper_count < 1:
        raise ValueError("pilot_count and paper_count must be positive integers")
    required = pilot_count + paper_count
    if len(rows) < required:
        raise ValueError(f"catalog has {len(rows)} problems; need {required}")

    rng = random.Random(seed)
    by_category: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_category.setdefault(str(row["category"]), []).append(copy.deepcopy(row))
    for category_rows in by_category.values():
        rng.shuffle(category_rows)

    ordered: list[dict[str, Any]] = []
    categories = sorted(by_category)
    while len(ordered) < required:
        progressed = False
        for category in categories:
            if by_category[category]:
                ordered.append(by_category[category].pop())
                progressed = True
                if len(ordered) == required:
                    break
        if not progressed:
            break
    return ordered[:pilot_count], ordered[pilot_count:required]


def _derived_seed(seed: int, suite: str, source_id: str, split: str) -> int:
    material = f"{seed}:{suite}:{source_id}:{split}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def _sample_rows(
    row: dict[str, Any], suite: str, split: str, count: int, seed: int
) -> tuple[list[str], np.ndarray, np.ndarray]:
    variables = list(row["variables"])
    range_field = f"{split}_ranges" if split != "hidden" else "hidden_ranges"
    ranges = row[range_field]
    rng = np.random.default_rng(_derived_seed(seed, suite, row["source_id"], split))
    inputs = np.column_stack(
        [rng.uniform(float(ranges[name][0]), float(ranges[name][1]), size=count) for name in variables]
    )
    expression = _parse_expression(row["true_expression"], variables)
    symbols = [sympy.Symbol(name, real=True) for name in variables]
    evaluator = sympy.lambdify(symbols, expression, modules="numpy")
    values = np.asarray(evaluator(*[inputs[:, index] for index in range(len(variables))]), dtype=float)
    if values.ndim == 0:
        values = np.full(count, float(values))
    values = values.reshape(-1)
    if len(values) != count or not np.all(np.isfinite(values)):
        raise ValueError(f"non-finite generated labels for {row['source_id']} {split}")
    return variables, inputs, values


def _format_float(value: float) -> str:
    return format(float(value), ".17g")


def _write_public_split(
    path: Path,
    formula_id: str,
    split: str,
    variables: list[str],
    inputs: np.ndarray,
    values: np.ndarray,
) -> None:
    include_label = split != "hidden"
    fields = ["row_id", *variables, *( ["y"] if include_label else [])]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for index, input_row in enumerate(inputs):
            output = {"row_id": f"{formula_id}-{split}-{index:03d}"}
            output.update({name: _format_float(input_row[column]) for column, name in enumerate(variables)})
            if include_label:
                output["y"] = _format_float(values[index])
            writer.writerow(output)


def _write_hidden_labels(path: Path, formula_id: str, values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["row_id", "y"], lineterminator="\n")
        writer.writeheader()
        for index, value in enumerate(values):
            writer.writerow({"row_id": f"{formula_id}-hidden-{index:03d}", "y": _format_float(value)})


def _write_suite(root: Path, suite: str, rows: list[dict[str, Any]], seed: int) -> None:
    public_problems: list[dict[str, Any]] = []
    private_problems: list[dict[str, str]] = []
    for index, row in enumerate(rows):
        formula_id = f"p{index:03d}"
        public_problem = root / suite / "public" / "problems" / formula_id
        private_problem = root / suite / "private" / "problems" / formula_id
        for split, count in PUBLIC_SAMPLE_COUNTS.items():
            variables, inputs, values = _sample_rows(row, suite, split, count, seed)
            filename = "hidden_inputs.csv" if split == "hidden" else f"{split}.csv"
            _write_public_split(public_problem / filename, formula_id, split, variables, inputs, values)
            if split == "hidden":
                _write_hidden_labels(private_problem / "hidden_labels.csv", formula_id, values)
        production_contract = row.get("_production_contract")
        if isinstance(production_contract, dict):
            source_metadata = copy.deepcopy(production_contract)
            source_metadata.update(
                {
                    "formula_id": formula_id,
                    "source_id": row["source_id"],
                    "source_url": row["source_url"],
                    "category": row["category"],
                    "true_expression": row["true_expression"],
                    "expression_hash": row["expression_hash"],
                    "solve_nmse_threshold": 1e-6,
                    "complexity_threshold": 120,
                }
            )
        else:
            source_metadata = {
                "formula_id": formula_id,
                "source_id": row["source_id"],
                "source_url": row["source_url"],
                "category": row["category"],
                "variables": row["variables"],
                "true_expression": row["true_expression"],
                "expression_hash": row["expression_hash"],
                "solve_nmse_threshold": 1e-6,
                "complexity_threshold": 120,
            }
        _write_json(private_problem / "source_metadata.json", source_metadata)
        public_problems.append(
            {
                "formula_id": formula_id,
                "variables": row["variables"],
                "train_rows": PUBLIC_SAMPLE_COUNTS["train"],
                "validation_rows": PUBLIC_SAMPLE_COUNTS["validation"],
                "hidden_input_rows": PUBLIC_SAMPLE_COUNTS["hidden"],
                "data_root": f"problems/{formula_id}",
            }
        )
        private_problems.append(
            {
                "formula_id": formula_id,
                "hidden_labels_path": f"problems/{formula_id}/hidden_labels.csv",
                "source_metadata_path": f"problems/{formula_id}/source_metadata.json",
            }
        )
    _write_json(
        root / suite / "public" / "manifest.json",
        {
            "contract_version": "egab.symbolic_public_suite.v1",
            "suite": suite,
            "problem_count": len(rows),
            "problems": public_problems,
        },
    )
    _write_json(
        root / suite / "private" / "answer_key.json",
        {
            "contract_version": "egab.symbolic_answer_key.v1",
            "problems": private_problems,
        },
    )


def build_suites(
    catalog_path: Path,
    output_root: Path,
    pilot_count: int = 12,
    paper_count: int = 30,
    seed: int = 20260711,
) -> dict[str, Any]:
    catalog_path = catalog_path.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    if output_root.exists() and any(output_root.iterdir()):
        raise FileExistsError(f"output root is not empty: {output_root}")
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("source catalog must be a JSON object")
    rows = read_catalog(catalog_path)
    pilot_rows, paper_rows = split_catalog_rows(payload, rows, pilot_count, paper_count, seed)
    output_root.mkdir(parents=True, exist_ok=True)
    _write_suite(output_root, "pilot", pilot_rows, seed)
    _write_suite(output_root, "paper", paper_rows, seed)

    artifact_hashes = {
        path.relative_to(output_root).as_posix(): _sha256_file(path)
        for path in sorted(output_root.rglob("*"))
        if path.is_file()
    }
    audit = {
        "contract_version": "egab.symbolic_suite_audit.v1",
        "catalog_sha256": _sha256_file(catalog_path),
        "seed": seed,
        "pilot_count": len(pilot_rows),
        "paper_count": len(paper_rows),
        "suite_aliases": {"pilot": "development", "paper": "evaluation"},
        "development_problem_ids": [row["source_id"] for row in pilot_rows],
        "evaluation_problem_ids": [row["source_id"] for row in paper_rows],
        "pilot_source_ids": [row["source_id"] for row in pilot_rows],
        "paper_source_ids": [row["source_id"] for row in paper_rows],
        "pilot_expression_hashes": [row["expression_hash"] for row in pilot_rows],
        "paper_expression_hashes": [row["expression_hash"] for row in paper_rows],
        "pilot_category_counts": dict(sorted(Counter(row["category"] for row in pilot_rows).items())),
        "paper_category_counts": dict(sorted(Counter(row["category"] for row in paper_rows).items())),
        "artifact_sha256": artifact_hashes,
    }
    _write_json(output_root / "private" / "suite_audit.json", audit)
    return audit
