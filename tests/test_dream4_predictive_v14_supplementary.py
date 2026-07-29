from __future__ import annotations

from pathlib import Path

from scripts.analyze_dream4_predictive_v14_supplementary import (
    classify_method_route,
    stable_config_projection,
)


def _method(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "method.py"
    path.write_text(source, encoding="utf-8")
    return path


def test_classifies_extratrees_from_executed_ast(tmp_path: Path) -> None:
    path = _method(
        tmp_path,
        "from sklearn.ensemble import ExtraTreesRegressor\n"
        "model = ExtraTreesRegressor(random_state=0)\n",
    )

    result = classify_method_route(path)

    assert result["route"] == "nonlinear_target_conditional"
    assert result["ast_evidence"]["extra_trees_regressor"] is True


def test_classifies_sklearn_and_closed_form_ridge(tmp_path: Path) -> None:
    sklearn_path = _method(
        tmp_path,
        "from sklearn.linear_model import Ridge\nmodel = Ridge(alpha=0.1)\n",
    )
    assert classify_method_route(sklearn_path)["route"] == "linear_target_conditional"

    closed_form_path = _method(
        tmp_path,
        "import numpy as np\n"
        "gram.flat[::4] += 0.1\n"
        "coef = np.linalg.solve(gram, rhs)\n",
    )
    result = classify_method_route(closed_form_path)
    assert result["route"] == "linear_target_conditional"
    assert result["ast_evidence"]["closed_form_ridge"] is True


def test_stable_config_projection_excludes_runtime_projects(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        'model = "gpt-5.6-terra"\n'
        'model_reasoning_effort = "medium"\n'
        "[projects.'one']\ntrust_level = \"trusted\"\n",
        encoding="utf-8",
    )
    first = stable_config_projection(path)
    path.write_text(
        path.read_text(encoding="utf-8")
        + "[projects.'two']\ntrust_level = \"trusted\"\n",
        encoding="utf-8",
    )
    second = stable_config_projection(path)

    assert first["sha256"] == second["sha256"]
    assert second["project_paths"] == ["one", "two"]
