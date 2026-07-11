import ast

from scripts.symbolic_feature_library import MAX_FEATURES, SCALE_GRID, feature_specs, monomial_specs
from scripts.symbolic_strategy_contract import ALLOWED_FAMILIES


def strategy(**overrides: object) -> dict:
    payload = {
        "family": "linear",
        "structure": "additive",
        "unary_transforms": ["identity"],
        "interactions": [],
        "max_terms": 8,
        "fit_constants": True,
    }
    payload.update(overrides)
    return payload


def test_polynomial_contains_all_monomials_through_total_degree_three() -> None:
    specs = feature_specs("polynomial", strategy(), ["x0", "x1", "x2"])

    assert "(x0)**2*(x1)" in specs
    assert "(x0)*(x1)*(x2)" in specs
    assert "(x0)**4" not in specs


def test_monomial_specs_can_generate_bounded_laurent_ratios() -> None:
    specs = monomial_specs(["x0", "x1", "x2"], max_total_degree=3, allow_negative=True)

    assert "(x0)/(x1)" in specs
    assert "(x0)*(x1)/(x2)" in specs
    assert "1/(x0)**3" in specs
    assert "(x0)**4" not in specs


def test_ratio_preserves_four_variable_degree_four_laurent_terms() -> None:
    specs = feature_specs("ratio", strategy(), ["x0", "x1", "x2", "x3"])

    assert "(x0)*(x1)*(x2)/(x3)" in specs
    assert len(specs) == MAX_FEATURES


def test_trigonometric_contains_pairwise_sum_difference_and_product() -> None:
    specs = feature_specs("trigonometric", strategy(), ["x0", "x1"])

    assert {"sin((x0)+(x1))", "sin((x0)-(x1))", "cos((x0)*(x1))"} <= set(specs)


def test_rational_uses_frozen_scale_grid_and_bounded_denominators() -> None:
    specs = feature_specs("rational", strategy(), ["x0", "x1"])

    assert SCALE_GRID == (0.25, 0.5, 1.0, 2.0)
    assert "((x0)*(x1))/(1+(0.5)*(x0)**2)" in specs
    assert "((x0)**3)/(1+(0.5)*(x0)**2)" in specs
    assert "((x0)*(x1)**2)/(1+(1.0)*(x0))" in specs
    assert "((x0))/(1-(1.0)*(x1))" in specs


def test_rational_cap_preserves_cross_variable_core_denominators() -> None:
    specs = feature_specs("rational", strategy(), ["x0", "x1", "x2"])

    assert "((x1)*(x2))/(1-(1.0)*(x0))" in specs
    assert len(specs) == MAX_FEATURES


def test_separable_contains_standard_strogatz_trigonometric_forms() -> None:
    specs = feature_specs("separable", strategy(), ["x0", "x1"])

    assert "(cos(x0))*(cos(x1))/(sin(x1))" in specs
    assert "(sin(x0))*(cos(x1))**2" in specs
    assert "(sin(x0))*(sin(x1))**2" in specs
    assert "(x0)**2" in specs
    assert "sin(x1)" in specs


def test_separable_contains_bounded_three_factor_and_boost_templates() -> None:
    specs = feature_specs("separable", strategy(), ["x0", "x1", "x2"])

    assert "(x0)*(x1)*(x2)**2" in specs
    assert "(x0)/((x1)*(x2)**2)" in specs
    assert "((x0)*(x2)**2)/sqrt(abs(1-((x1)/(x2))**2))" in specs
    assert len(specs) == MAX_FEATURES


def test_requested_unary_transforms_remain_available_for_other_families() -> None:
    specs = feature_specs(
        "polynomial",
        strategy(unary_transforms=["identity", "sin", "sqrt"]),
        ["x0", "x1"],
    )

    assert "sin(x0)" in specs
    assert "sqrt(abs(x1))" in specs


def test_every_family_is_deterministic_unique_parseable_and_capped() -> None:
    for family in sorted(ALLOWED_FAMILIES):
        first = feature_specs(family, strategy(), ["x0", "x1", "x2", "x3"])
        second = feature_specs(family, strategy(), ["x0", "x1", "x2", "x3"])

        assert first == second
        assert len(first) == len(set(first))
        assert len(first) <= MAX_FEATURES
        assert all(ast.parse(expression, mode="eval") for expression in first)


def test_feature_cap_preserves_intercept_and_each_raw_variable() -> None:
    specs = feature_specs("separable", strategy(), ["x0", "x1", "x2", "x3"])

    assert specs[:5] == ["1", "x0", "x1", "x2", "x3"]
    assert len(specs) == MAX_FEATURES
