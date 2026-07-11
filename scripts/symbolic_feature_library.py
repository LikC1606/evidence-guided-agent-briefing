#!/usr/bin/env python3
"""Generate bounded deterministic features for symbolic strategy families."""

from __future__ import annotations

import ast
import itertools
from typing import Any


MAX_FEATURES = 256
SCALE_GRID = (0.25, 0.5, 1.0, 2.0)


def _factor(variable: str, exponent: int) -> str:
    magnitude = abs(exponent)
    return f"({variable})" if magnitude == 1 else f"({variable})**{magnitude}"


def _render_monomial(variables: list[str], exponents: tuple[int, ...]) -> str:
    numerator = [_factor(variable, exponent) for variable, exponent in zip(variables, exponents) if exponent > 0]
    denominator = [_factor(variable, exponent) for variable, exponent in zip(variables, exponents) if exponent < 0]
    numerator_text = "*".join(numerator) if numerator else "1"
    if not denominator:
        return numerator_text
    denominator_text = "*".join(denominator)
    if len(denominator) > 1:
        denominator_text = f"({denominator_text})"
    return f"{numerator_text}/{denominator_text}"


def monomial_specs(
    variables: list[str], *, max_total_degree: int, allow_negative: bool = False
) -> list[str]:
    if max_total_degree < 1:
        return []
    values = range(-max_total_degree, max_total_degree + 1) if allow_negative else range(max_total_degree + 1)
    exponents = [
        item
        for item in itertools.product(values, repeat=len(variables))
        if 1 <= sum(abs(value) for value in item) <= max_total_degree
        and (allow_negative or all(value >= 0 for value in item))
    ]
    exponents.sort(key=lambda item: (sum(abs(value) for value in item), item))
    return [_render_monomial(variables, item) for item in exponents]


def _pairs(row: dict[str, Any], variables: list[str]) -> list[tuple[str, str]]:
    requested = row.get("interactions")
    if isinstance(requested, list) and requested:
        return [tuple(str(value) for value in pair) for pair in requested if isinstance(pair, list) and len(pair) == 2]
    return list(itertools.combinations(variables, 2))


def unary_inner_specs(variables: list[str], pairs: list[tuple[str, str]] | None = None) -> list[str]:
    values = list(variables)
    for left, right in pairs if pairs is not None else itertools.combinations(variables, 2):
        values.extend([f"({left})+({right})", f"({left})-({right})", f"({left})*({right})"])
    return values


def _unary_terms(variable: str) -> list[str]:
    return [
        variable,
        f"({variable})**2",
        f"({variable})**3",
        f"sqrt(abs({variable}))",
        f"log(1+abs({variable}))",
        f"sin({variable})",
        f"cos({variable})",
        f"abs({variable})",
    ]


def _complexity(expression: str) -> int:
    return sum(1 for _ in ast.walk(ast.parse(expression, mode="eval")))


def _bounded(
    base: list[str],
    candidates: list[str],
    *,
    priority: list[str] | None = None,
    preserve_candidate_order: bool = False,
) -> list[str]:
    prefix = list(dict.fromkeys([*base, *(priority or [])]))[:MAX_FEATURES]
    seen = set(prefix)
    if preserve_candidate_order:
        extras = [expression for expression in dict.fromkeys(candidates) if expression not in seen]
    else:
        extras = sorted(
            set(candidates) - seen,
            key=lambda expression: (_complexity(expression), len(expression), expression),
        )
    return [*prefix, *extras[: max(0, MAX_FEATURES - len(prefix))]]


def _rational_specs(variables: list[str], pairs: list[tuple[str, str]]) -> list[str]:
    simple_numerators = ["1", *(f"({variable})" for variable in variables)]
    simple_numerators.extend(f"({left})*({right})" for left, right in pairs)
    nonlinear_numerators = [
        numerator
        for numerator in monomial_specs(variables, max_total_degree=3)
        if numerator not in simple_numerators and numerator not in variables
    ]
    specs: list[str] = []
    for power in [1, 2]:
        for scale in [1.0, 0.5, 0.25, 2.0]:
            for sign in ["+", "-"]:
                for denominator in variables:
                    denominator_term = _factor(denominator, power)
                    denominator_text = f"1{sign}({scale})*{denominator_term}"
                    specs.extend(f"({numerator})/({denominator_text})" for numerator in simple_numerators)
                    if sign == "+" and scale in {0.5, 1.0}:
                        specs.extend(
                            f"({numerator})/({denominator_text})" for numerator in nonlinear_numerators
                        )
    return specs


def _three_factor_laurent_specs(variables: list[str]) -> list[str]:
    exponents = [
        item
        for item in itertools.product(range(-4, 5), repeat=len(variables))
        if sum(value != 0 for value in item) == 3
        and sum(abs(value) for value in item) <= 4
    ]
    exponents.sort(key=lambda item: (sum(abs(value) for value in item), item))
    return [_render_monomial(variables, item) for item in exponents]


def _full_support_laurent_specs(variables: list[str], max_total_degree: int) -> list[str]:
    exponents = [
        item
        for item in itertools.product(range(-max_total_degree, max_total_degree + 1), repeat=len(variables))
        if all(value != 0 for value in item)
        and sum(abs(value) for value in item) <= max_total_degree
    ]
    exponents.sort(key=lambda item: (sum(abs(value) for value in item), item))
    return [_render_monomial(variables, item) for item in exponents]


def _boost_specs(variables: list[str]) -> list[str]:
    numerators = ["1", *monomial_specs(variables, max_total_degree=3)]
    specs: list[str] = []
    for numerator in numerators:
        for left, right in itertools.permutations(variables, 2):
            specs.append(f"({numerator})/sqrt(abs(1-(({left})/({right}))**2))")
    return specs


def _separable_specs(variables: list[str], pairs: list[tuple[str, str]]) -> list[str]:
    specs: list[str] = []
    for variable in variables:
        specs.extend(_unary_terms(variable))
    for left, right in pairs:
        left_terms = _unary_terms(left)
        right_terms = _unary_terms(right)
        for left_term in left_terms:
            for right_term in right_terms:
                specs.extend(
                    [
                        f"({left_term})*({right_term})",
                        f"({left_term})/({right_term})",
                        f"({right_term})/({left_term})",
                    ]
                )
        for outer, inner in [(left, right), (right, left)]:
            for outer_function in ["sin", "cos"]:
                for inner_function in ["sin", "cos"]:
                    specs.append(f"({outer_function}({outer}))*({inner_function}({inner}))**2")
                specs.extend(
                    [
                        f"({outer_function}({outer}))*(cos({inner}))/(sin({inner}))",
                        f"({outer_function}({outer}))*(sin({inner}))/(cos({inner}))",
                    ]
                )
    return specs


def _requested_transform_specs(row: dict[str, Any], variables: list[str]) -> list[str]:
    templates = {
        "sqrt": lambda name: f"sqrt(abs({name}))",
        "log": lambda name: f"log(1+abs({name}))",
        "exp": lambda name: f"exp({name})",
        "sin": lambda name: f"sin({name})",
        "cos": lambda name: f"cos({name})",
        "abs": lambda name: f"abs({name})",
    }
    specs: list[str] = []
    for transform in row.get("unary_transforms", []):
        if transform in templates:
            specs.extend(templates[transform](variable) for variable in variables)
    return specs


def feature_specs(family: str, row: dict[str, Any], variables: list[str]) -> list[str]:
    base = ["1", *variables]
    pairs = _pairs(row, variables)
    specs: list[str] = []
    priority: list[str] = []

    if family in {"polynomial", "product", "ode_polynomial"}:
        specs.extend(monomial_specs(variables, max_total_degree=3))
    if family == "ratio":
        specs.extend(monomial_specs(variables, max_total_degree=4, allow_negative=True))
        priority.extend(_full_support_laurent_specs(variables, max_total_degree=4))
    if family == "rational":
        specs.extend(_rational_specs(variables, pairs))
    if family == "exp_log":
        for inner in unary_inner_specs(variables, pairs):
            specs.extend(f"exp(({scale})*({inner}))" for scale in SCALE_GRID)
            specs.extend([f"log(1+abs({inner}))", f"sqrt(abs({inner}))"])
    if family == "trigonometric":
        for inner in unary_inner_specs(variables, pairs):
            specs.extend([f"sin({inner})", f"cos({inner})"])
    if family == "separable":
        specs.extend(_separable_specs(variables, pairs))
        boost = _boost_specs(variables)
        three_factor = _three_factor_laurent_specs(variables)
        if len(variables) >= 4:
            priority.extend([*boost[:160], *three_factor[:80]])
        else:
            priority.extend([*boost, *three_factor])

    structure = str(row.get("structure", ""))
    if structure in {"multiplicative", "separable_product", "low_order_dynamics"}:
        specs.extend(f"({left})*({right})" for left, right in pairs)
    if structure == "separable_ratio":
        specs.extend(f"({left})/({right})" for left, right in pairs)
        specs.extend(f"({right})/({left})" for left, right in pairs)
    if structure == "low_order_dynamics":
        specs.extend(monomial_specs(variables, max_total_degree=3))

    specs.extend(_requested_transform_specs(row, variables))
    return _bounded(
        base,
        specs,
        priority=priority,
        preserve_candidate_order=family == "rational",
    )
