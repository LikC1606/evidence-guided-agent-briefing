from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from scripts.algotune_robertson_owner_launcher import (
    _is_valid_solution,
    audit_candidate_source,
    evaluator_sha256,
)
from scripts.build_algotune_burgers_canary import STARTER, TASK_ID, _problem, build
from scripts.run_algotune_burgers_native_trial import MODEL, REASONING_EFFORT


ROOT = Path(__file__).resolve().parents[1]


def test_problem_matches_frozen_algotune_shape_and_parameters() -> None:
    first = _problem(12, 12001)
    second = _problem(12, 12001)
    assert first == second
    assert len(first["y0"]) == 240
    assert len(first["x_grid"]) == 240
    assert first["params"]["num_points"] == 240
    assert first["params"]["nu"] == 0.005
    assert first["t1"] == 5.0


def test_burgers_solution_validator_checks_shape_finiteness_and_accuracy() -> None:
    problem = {"y0": [0.2, -0.1, 0.0]}
    expected = [0.1, -0.05, 0.01]
    assert _is_valid_solution(problem, expected, expected, TASK_ID)
    assert not _is_valid_solution(problem, expected[:-1], expected, TASK_ID)
    assert not _is_valid_solution(problem, [0.1, np.nan, 0.01], expected, TASK_ID)
    assert not _is_valid_solution(problem, [0.2, -0.05, 0.01], expected, TASK_ID)


def test_build_freezes_disjoint_owner_data_and_clean_agent_seed(tmp_path: Path) -> None:
    output = tmp_path / "snapshot"
    launcher = ROOT / "scripts" / "algotune_robertson_owner_launcher.py"
    manifest = build(output=output, launcher=launcher)

    config = json.loads((output / "owner_eval" / "owner_config.json").read_text())
    public_ids = {row["id"] for row in config["public"]}
    hidden_ids = {row["id"] for row in config["hidden"]}
    assert len(public_ids) == 6
    assert len(hidden_ids) == 8
    assert public_ids.isdisjoint(hidden_ids)
    assert manifest["results_tree_visible_in_agent_seed"] is False
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")
    assert audit_candidate_source((output / "agent_seed" / "solver.py").read_text()) == []
    assert not any("expected" in path.read_text(encoding="utf-8") for path in (output / "agent_seed").rglob("*.json"))


def test_native_runner_uses_frozen_execution_model() -> None:
    assert MODEL == "gpt-5.6-terra"
    assert REASONING_EFFORT == "medium"
