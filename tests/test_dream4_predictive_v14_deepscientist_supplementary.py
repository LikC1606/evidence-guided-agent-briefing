from __future__ import annotations

from pathlib import Path

from scripts.analyze_dream4_predictive_v14_deepscientist_supplementary import (
    classify_target_conditional_route,
)


def _method(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "method.py"
    path.write_text(source, encoding="utf-8")
    return path


def test_classifies_random_forest_as_nonlinear_target_conditional(
    tmp_path: Path,
) -> None:
    path = _method(
        tmp_path,
        "from sklearn.ensemble import RandomForestRegressor\n"
        "model = RandomForestRegressor(random_state=0)\n"
        "model.fit(x, y)\n"
        "scores = model.feature_importances_\n",
    )

    result = classify_target_conditional_route(path)

    assert result["route"] == "nonlinear_target_conditional"
    assert result["ast_evidence"]["nonlinear_estimators"] == [
        "RandomForestRegressor"
    ]


def test_preserves_extratrees_and_ridge_classification(tmp_path: Path) -> None:
    nonlinear = _method(
        tmp_path,
        "from sklearn.ensemble import ExtraTreesRegressor\n"
        "model = ExtraTreesRegressor(random_state=0)\n",
    )
    assert (
        classify_target_conditional_route(nonlinear)["route"]
        == "nonlinear_target_conditional"
    )

    linear = _method(
        tmp_path,
        "from sklearn.linear_model import Ridge\nmodel = Ridge(alpha=0.1)\n",
    )
    assert (
        classify_target_conditional_route(linear)["route"]
        == "linear_target_conditional"
    )


def test_mixed_nonlinear_and_ridge_is_ambiguous(tmp_path: Path) -> None:
    path = _method(
        tmp_path,
        "from sklearn.ensemble import RandomForestRegressor\n"
        "from sklearn.linear_model import Ridge\n"
        "forest = RandomForestRegressor()\n"
        "ridge = Ridge()\n",
    )

    assert classify_target_conditional_route(path)["route"] == "ambiguous_mixed"
