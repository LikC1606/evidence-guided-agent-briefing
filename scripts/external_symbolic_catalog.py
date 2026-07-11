#!/usr/bin/env python3
"""Validate and fingerprint source-linked external symbolic catalogs."""

from __future__ import annotations

import ast
import hashlib
import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import sympy


CATALOG_VERSION = "egab.external_symbolic_source_catalog.v1"
PRODUCTION_COUNTS = {"development": 12, "evaluation": 30}
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
GIT_COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
VARIABLE_PATTERN = re.compile(r"x(?:0|[1-9][0-9]*)")
ALLOWED_FUNCTIONS = {
    "abs": sympy.Abs,
    "cos": sympy.cos,
    "exp": sympy.exp,
    "log": sympy.log,
    "sin": sympy.sin,
    "sqrt": sympy.sqrt,
}


def canonical_expression(expression: str, variables: list[str]) -> sympy.Expr:
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    if not variables or len(variables) != len(set(variables)):
        raise ValueError("variables must be unique and non-empty")
    if any(not isinstance(name, str) or not VARIABLE_PATTERN.fullmatch(name) for name in variables):
        raise ValueError("variables must use canonical xN names")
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
            and node.func.id in ALLOWED_FUNCTIONS
            and len(node.args) == 1
            and not node.keywords
        ):
            return ALLOWED_FUNCTIONS[node.func.id](convert(node.args[0]))
        raise ValueError("unsupported expression syntax")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as error:
        raise ValueError("unsupported expression syntax") from error
    result = sympy.factor_terms(sympy.cancel(convert(parsed)))
    if result.free_symbols != set(symbols.values()):
        raise ValueError("expression variables do not match declared variables")
    return result


def expression_hash(expression: str, variables: list[str]) -> str:
    canonical = canonical_expression(expression, variables)
    return hashlib.sha256(sympy.srepr(canonical).encode("utf-8")).hexdigest()


def _validated_domain(variables: list[str], domain: object) -> dict[str, list[float]]:
    if not isinstance(domain, dict) or set(domain) != set(variables):
        raise ValueError("domain must define exactly the declared variables")
    validated: dict[str, list[float]] = {}
    for variable in variables:
        bounds = domain.get(variable)
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError(f"domain for {variable} must contain two bounds")
        low, high = bounds
        if type(low) not in {int, float} or type(high) not in {int, float}:
            raise ValueError(f"domain for {variable} must be numeric")
        if not math.isfinite(float(low)) or not math.isfinite(float(high)) or not low < high:
            raise ValueError(f"domain for {variable} must be finite and increasing")
        validated[variable] = [float(low), float(high)]
    return validated


def behavior_fingerprint(expression: str, variables: list[str], domains: dict[str, list[float]]) -> str:
    parsed = canonical_expression(expression, variables)
    validated = _validated_domain(variables, domains)
    axes = [np.linspace(*validated[name], num=5, dtype=float) for name in variables]
    points = np.asarray(list(itertools.product(*axes)), dtype=float)
    function = sympy.lambdify([sympy.Symbol(name, real=True) for name in variables], parsed, modules="numpy")
    with np.errstate(all="ignore"):
        values = np.asarray(function(*[points[:, index] for index in range(len(variables))]), dtype=float)
    if values.ndim == 0:
        values = np.full(len(points), float(values), dtype=float)
    values = values.reshape(-1)
    if len(values) != len(points) or not np.all(np.isfinite(values)):
        raise ValueError("expression produced non-finite probe values")
    payload = {
        "variables": variables,
        "domains": validated,
        "values": [format(float(value), ".12g") for value in values],
    }
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _https(value: object) -> bool:
    return isinstance(value, str) and value.startswith("https://")


def _sha256(value: object) -> bool:
    return isinstance(value, str) and SHA256_PATTERN.fullmatch(value) is not None


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_fields(payload: object, fields: set[str], label: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        errors.append(f"{label} must be an object")
        return {}
    missing = sorted(fields - set(payload))
    if missing:
        errors.append(f"{label} missing fields: {', '.join(missing)}")
    return payload


def _validate_problem(problem: object, index: int, source_commit: str, errors: list[str]) -> dict[str, str]:
    label = f"problems[{index}]"
    row = _require_fields(
        problem,
        {"problem_id", "split", "source", "license", "equation", "variables", "sampling", "hashes", "tags", "oracle"},
        label,
        errors,
    )
    problem_id = row.get("problem_id")
    if not _nonempty(problem_id):
        errors.append(f"{label}.problem_id must be non-empty")
        problem_id = f"invalid-{index}"
    split = row.get("split")
    if split not in PRODUCTION_COUNTS:
        errors.append(f"{label}.split must be development or evaluation")

    source = _require_fields(
        row.get("source"),
        {
            "family",
            "dataset_name",
            "repository_url",
            "source_commit",
            "metadata_url",
            "metadata_sha256",
            "paper_url",
            "official_source_url",
        },
        f"{label}.source",
        errors,
    )
    dataset_name = source.get("dataset_name")
    row_commit = source.get("source_commit")
    if row_commit != source_commit:
        errors.append(f"{label}.source.source_commit must match source_repository.commit")
    for field in ["repository_url", "paper_url", "official_source_url"]:
        if not _https(source.get(field)):
            errors.append(f"{label}.source.{field} must be HTTPS")
    expected_fragment = f"/blob/{row_commit}/datasets/{dataset_name}/metadata.yaml"
    metadata_url = source.get("metadata_url")
    if not _https(metadata_url) or expected_fragment not in str(metadata_url):
        errors.append(f"{label}.source.metadata_url must pin source_commit and metadata.yaml")
    if not _sha256(source.get("metadata_sha256")):
        errors.append(f"{label}.source.metadata_sha256 must be SHA-256")

    license_payload = _require_fields(
        row.get("license"), {"name", "url", "redistribution_note"}, f"{label}.license", errors
    )
    for field in ["name", "redistribution_note"]:
        if not _nonempty(license_payload.get(field)):
            errors.append(f"{label}.license.{field} must be non-empty")
    if not _https(license_payload.get("url")):
        errors.append(f"{label}.license.url must be HTTPS")

    variable_rows = row.get("variables")
    variables: list[str] = []
    if not isinstance(variable_rows, list) or not variable_rows:
        errors.append(f"{label}.variables must be a non-empty array")
    else:
        for variable_index, variable_row in enumerate(variable_rows):
            item = _require_fields(
                variable_row,
                {"source_name", "canonical_name"},
                f"{label}.variables[{variable_index}]",
                errors,
            )
            if not _nonempty(item.get("source_name")):
                errors.append(f"{label}.variables[{variable_index}].source_name must be non-empty")
            canonical_name = item.get("canonical_name")
            if not isinstance(canonical_name, str) or not VARIABLE_PATTERN.fullmatch(canonical_name):
                errors.append(f"{label}.variables[{variable_index}].canonical_name must use xN")
            else:
                variables.append(canonical_name)
        if len(variables) != len(set(variables)):
            errors.append(f"{label}.variables canonical names must be unique")

    equation = _require_fields(
        row.get("equation"), {"original", "canonical", "normalization_notes"}, f"{label}.equation", errors
    )
    if not _nonempty(equation.get("original")) or not _nonempty(equation.get("canonical")):
        errors.append(f"{label}.equation original and canonical must be non-empty")
    if not isinstance(equation.get("normalization_notes"), list):
        errors.append(f"{label}.equation.normalization_notes must be an array")

    sampling = _require_fields(
        row.get("sampling"),
        {"sampler", "seed", "target_noise", "row_counts", "domain_source", "domains"},
        f"{label}.sampling",
        errors,
    )
    if sampling.get("sampler") != "uniform":
        errors.append(f"{label}.sampling.sampler must be uniform")
    if type(sampling.get("seed")) is not int:
        errors.append(f"{label}.sampling.seed must be an integer")
    target_noise = sampling.get("target_noise")
    if type(target_noise) not in {int, float} or not math.isfinite(float(target_noise)) or target_noise < 0:
        errors.append(f"{label}.sampling.target_noise must be finite and nonnegative")
    if not _nonempty(sampling.get("domain_source")):
        errors.append(f"{label}.sampling.domain_source must be non-empty")
    counts = _require_fields(
        sampling.get("row_counts"), {"train", "validation", "hidden"}, f"{label}.sampling.row_counts", errors
    )
    if any(type(counts.get(name)) is not int or counts.get(name, 0) < 1 for name in counts):
        errors.append(f"{label}.sampling.row_counts must contain positive integers")

    domains = sampling.get("domains")
    validated_domains: dict[str, dict[str, list[float]]] = {}
    if not isinstance(domains, dict) or set(domains) != {"train", "validation", "hidden"}:
        errors.append(f"{label}.sampling.domains must contain train, validation, and hidden")
    elif variables:
        try:
            validated_domains = {name: _validated_domain(variables, domains[name]) for name in domains}
        except ValueError as error:
            errors.append(f"{label}.sampling.domains: {error}")
        for variable in variables:
            if validated_domains and not (
                validated_domains["hidden"][variable][0]
                <= validated_domains["validation"][variable][0]
                <= validated_domains["train"][variable][0]
                < validated_domains["train"][variable][1]
                <= validated_domains["validation"][variable][1]
                <= validated_domains["hidden"][variable][1]
            ):
                errors.append(f"{label}.sampling.domains must be nested for {variable}")

    hashes = _require_fields(
        row.get("hashes"), {"expression_sha256", "behavior_sha256"}, f"{label}.hashes", errors
    )
    for field in ["expression_sha256", "behavior_sha256"]:
        if not _sha256(hashes.get(field)):
            errors.append(f"{label}.hashes.{field} must be SHA-256")
    if variables and _nonempty(equation.get("canonical")):
        try:
            expected_expression_hash = expression_hash(str(equation["canonical"]), variables)
            if hashes.get("expression_sha256") != expected_expression_hash:
                errors.append(f"{label}.hashes.expression_sha256 does not match canonical equation")
            if validated_domains:
                expected_behavior_hash = behavior_fingerprint(
                    str(equation["canonical"]), variables, validated_domains["hidden"]
                )
                if hashes.get("behavior_sha256") != expected_behavior_hash:
                    errors.append(f"{label}.hashes.behavior_sha256 does not match canonical equation")
        except ValueError as error:
            errors.append(f"{label}.equation.canonical: {error}")

    tags = _require_fields(
        row.get("tags"),
        {"source_family", "executor_family", "difficulty", "operators", "variable_count"},
        f"{label}.tags",
        errors,
    )
    if tags.get("variable_count") != len(variables):
        errors.append(f"{label}.tags.variable_count must match variables")
    if not isinstance(tags.get("operators"), list):
        errors.append(f"{label}.tags.operators must be an array")
    for field in ["source_family", "executor_family", "difficulty"]:
        if not _nonempty(tags.get(field)):
            errors.append(f"{label}.tags.{field} must be non-empty")

    oracle = _require_fields(
        row.get("oracle"), {"strategy_id", "family", "calibration_status"}, f"{label}.oracle", errors
    )
    if oracle.get("calibration_status") != "passed":
        errors.append(f"{label}.oracle.calibration_status must be passed")
    if oracle.get("family") != tags.get("executor_family"):
        errors.append(f"{label}.oracle.family must match tags.executor_family")

    return {
        "problem_id": str(problem_id),
        "dataset_name": str(dataset_name),
        "split": str(split),
        "expression_sha256": str(hashes.get("expression_sha256", "")),
        "behavior_sha256": str(hashes.get("behavior_sha256", "")),
    }


def validate_catalog_payload(payload: object, *, require_production_counts: bool) -> list[str]:
    errors: list[str] = []
    root = _require_fields(payload, {"catalog_version", "source_repository", "selection", "problems"}, "catalog", errors)
    if root.get("catalog_version") != CATALOG_VERSION:
        errors.append(f"catalog_version must be {CATALOG_VERSION}")
    repository = _require_fields(
        root.get("source_repository"), {"url", "commit", "license", "license_url"}, "source_repository", errors
    )
    for field in ["url", "license_url"]:
        if not _https(repository.get(field)):
            errors.append(f"source_repository.{field} must be HTTPS")
    source_commit = repository.get("commit")
    if not isinstance(source_commit, str) or GIT_COMMIT_PATTERN.fullmatch(source_commit) is None:
        errors.append("source_repository.commit must be a 40-character Git commit")
        source_commit = ""
    if not _nonempty(repository.get("license")):
        errors.append("source_repository.license must be non-empty")

    selection = _require_fields(
        root.get("selection"),
        {"contract_version", "seed", "development_count", "evaluation_count"},
        "selection",
        errors,
    )
    if selection.get("contract_version") != "egab.external_symbolic_selection.v1":
        errors.append("selection.contract_version must be egab.external_symbolic_selection.v1")
    if type(selection.get("seed")) is not int:
        errors.append("selection.seed must be an integer")

    problems = root.get("problems")
    summaries: list[dict[str, str]] = []
    if not isinstance(problems, list) or not problems:
        errors.append("problems must be a non-empty array")
    else:
        summaries = [_validate_problem(problem, index, str(source_commit), errors) for index, problem in enumerate(problems)]

    for field in ["problem_id", "dataset_name", "expression_sha256", "behavior_sha256"]:
        counts = Counter(row[field] for row in summaries if row[field])
        for value, count in sorted(counts.items()):
            if count > 1:
                errors.append(f"duplicate {field}: {value}")

    split_counts = Counter(row["split"] for row in summaries)
    if require_production_counts and split_counts != Counter(PRODUCTION_COUNTS):
        errors.append("expected 12 development and 30 evaluation problems")
    if selection:
        if selection.get("development_count") != split_counts.get("development", 0):
            errors.append("selection.development_count must match problems")
        if selection.get("evaluation_count") != split_counts.get("evaluation", 0):
            errors.append("selection.evaluation_count must match problems")
    return sorted(set(errors))


def load_catalog(path: Path, *, require_production_counts: bool = True) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_catalog_payload(payload, require_production_counts=require_production_counts)
    if errors:
        raise ValueError("invalid external symbolic catalog: " + "; ".join(errors))
    return payload
