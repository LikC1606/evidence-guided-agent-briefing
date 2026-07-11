#!/usr/bin/env python3
"""Validate the only agent-editable artifact in the symbolic experiment."""

from __future__ import annotations

import re
from typing import Any


CONTRACT_VERSION = "egab.symbolic_strategy.v1"
ALLOWED_FAMILIES = {
    "linear",
    "polynomial",
    "product",
    "ratio",
    "rational",
    "exp_log",
    "trigonometric",
    "separable",
    "ode_polynomial",
}
ALLOWED_STRUCTURES = {
    "additive",
    "multiplicative",
    "separable_product",
    "separable_ratio",
    "composed_unary",
    "low_order_dynamics",
}
ALLOWED_TRANSFORMS = {"identity", "sqrt", "log", "exp", "sin", "cos", "abs"}
TOP_LEVEL_FIELDS = {"contract_version", "round", "formula_strategies"}
ROW_FIELDS = {
    "formula_id",
    "family",
    "structure",
    "unary_transforms",
    "interactions",
    "max_terms",
    "fit_constants",
}
VARIABLE_PATTERN = re.compile(r"x[0-9]+")


def _validate_row(row: dict[str, Any], formula_id: str) -> list[str]:
    errors: list[str] = []
    for field in sorted(set(row) - ROW_FIELDS):
        errors.append(f"unexpected field for {formula_id}: {field}")

    family = str(row.get("family", ""))
    if family not in ALLOWED_FAMILIES:
        errors.append(f"unknown family for {formula_id}: {family}")

    structure = str(row.get("structure", ""))
    if structure not in ALLOWED_STRUCTURES:
        errors.append(f"unknown structure for {formula_id}: {structure}")

    transforms = row.get("unary_transforms")
    if not isinstance(transforms, list):
        errors.append(f"unary_transforms must be an array for {formula_id}")
    else:
        seen_transforms: set[str] = set()
        for transform in transforms:
            normalized = str(transform)
            if normalized not in ALLOWED_TRANSFORMS:
                errors.append(f"unknown unary transform for {formula_id}: {normalized}")
            if normalized in seen_transforms:
                errors.append(f"duplicate unary transform for {formula_id}: {normalized}")
            seen_transforms.add(normalized)

    interactions = row.get("interactions")
    if not isinstance(interactions, list):
        errors.append(f"interactions must be an array for {formula_id}")
    else:
        seen_interactions: set[tuple[str, str]] = set()
        for interaction in interactions:
            valid = (
                isinstance(interaction, list)
                and len(interaction) == 2
                and all(isinstance(value, str) and VARIABLE_PATTERN.fullmatch(value) for value in interaction)
                and interaction[0] != interaction[1]
            )
            if not valid:
                errors.append(f"invalid interaction for {formula_id}: {interaction}")
                continue
            normalized_pair = tuple(sorted(interaction))
            if normalized_pair in seen_interactions:
                errors.append(f"duplicate interaction for {formula_id}: {interaction}")
            seen_interactions.add(normalized_pair)

    max_terms = row.get("max_terms")
    if type(max_terms) is not int or not 1 <= max_terms <= 8:
        errors.append(f"max_terms out of range for {formula_id}: {max_terms}")
    if not isinstance(row.get("fit_constants"), bool):
        errors.append(f"fit_constants must be boolean for {formula_id}")
    return errors


def validate_strategy(payload: dict[str, Any], formula_ids: list[str]) -> list[str]:
    if not isinstance(payload, dict):
        return ["strategy must be an object"]

    errors: list[str] = []
    for field in sorted(set(payload) - TOP_LEVEL_FIELDS):
        errors.append(f"unexpected top-level field: {field}")
    if payload.get("contract_version") != CONTRACT_VERSION:
        errors.append("invalid contract_version")

    round_index = payload.get("round")
    if type(round_index) is not int or not 1 <= round_index <= 4:
        errors.append(f"round out of range: {round_index}")

    rows = payload.get("formula_strategies")
    if not isinstance(rows, list):
        errors.append("formula_strategies must be an array")
        return errors

    expected_ids = [str(formula_id) for formula_id in formula_ids]
    if len(expected_ids) != len(set(expected_ids)):
        errors.append("expected formula ids must be unique")
    expected = set(expected_ids)
    by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"formula strategy at index {index} must be an object")
            continue
        formula_id = row.get("formula_id")
        if not isinstance(formula_id, str) or not formula_id:
            errors.append(f"invalid formula_id at index {index}")
            continue
        if formula_id in by_id:
            errors.append(f"duplicate formula strategy: {formula_id}")
            continue
        by_id[formula_id] = row
        if formula_id not in expected:
            errors.append(f"unexpected formula strategy: {formula_id}")

    for formula_id in expected_ids:
        row = by_id.get(formula_id)
        if row is None:
            errors.append(f"missing formula strategy: {formula_id}")
            continue
        errors.extend(_validate_row(row, formula_id))
    return errors


def fallback_strategy(formula_ids: list[str], round_index: int) -> dict[str, Any]:
    if type(round_index) is not int or not 1 <= round_index <= 4:
        raise ValueError(f"round out of range: {round_index}")
    normalized_ids = [str(formula_id) for formula_id in formula_ids]
    if not normalized_ids or any(not formula_id for formula_id in normalized_ids):
        raise ValueError("formula ids must be non-empty")
    if len(normalized_ids) != len(set(normalized_ids)):
        raise ValueError("formula ids must be unique")
    return {
        "contract_version": CONTRACT_VERSION,
        "round": round_index,
        "formula_strategies": [
            {
                "formula_id": formula_id,
                "family": "polynomial",
                "structure": "additive",
                "unary_transforms": ["identity"],
                "interactions": [],
                "max_terms": 3,
                "fit_constants": True,
            }
            for formula_id in normalized_ids
        ],
    }
