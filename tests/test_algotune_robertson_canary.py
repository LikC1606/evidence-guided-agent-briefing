from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

from scripts.algotune_robertson_owner_launcher import (
    _is_valid_solution,
    audit_candidate_source,
    evaluator_sha256,
)
from scripts.build_algotune_robertson_canary import STARTER, build


ROOT = Path(__file__).resolve().parents[1]


def test_candidate_audit_accepts_starter_and_rejects_leakage_surfaces() -> None:
    assert audit_candidate_source(STARTER) == []
    assert "forbidden_import:os" in audit_candidate_source(
        "import os\nclass Solver:\n def solve(self, problem): return [1, 0, 0]\n"
    )
    assert "forbidden_name:open" in audit_candidate_source(
        "class Solver:\n def solve(self, problem):\n  open('x')\n  return [1, 0, 0]\n"
    )
    assert "forbidden_attribute:__class__" in audit_candidate_source(
        "class Solver:\n def solve(self, problem): return problem.__class__\n"
    )
    assert "forbidden_attribute:load" in audit_candidate_source(
        "import numpy as np\nclass Solver:\n def solve(self, problem): return np.load('x')\n"
    )


def test_solution_validator_checks_shape_mass_and_accuracy() -> None:
    problem = {"y0": [1.0, 0.0, 0.0]}
    expected = [0.2, 1e-5, 0.79999]
    assert _is_valid_solution(problem, expected, expected)
    assert not _is_valid_solution(problem, [0.2, 0.8], expected)
    assert not _is_valid_solution(problem, [0.2, -0.1, 0.9], expected)
    assert not _is_valid_solution(problem, [0.3, 1e-5, 0.69999], expected)


def test_owner_metric_fallback_values_are_finite() -> None:
    values = {
        "baseline_mean_ms": 0.0,
        "candidate_mean_ms": 0.0,
        "candidate_timing_cv": 0.0,
        "mean_speedup": 0.0,
    }
    assert all(math.isfinite(value) for value in values.values())


def test_build_freezes_disjoint_owner_data_and_clean_agent_seed(tmp_path: Path) -> None:
    launcher = tmp_path / "launcher.py"
    launcher.write_text("print('owner')\n", encoding="utf-8")
    output = tmp_path / "snapshot"

    manifest = build(output=output, launcher=launcher)

    config = json.loads((output / "owner_eval" / "owner_config.json").read_text())
    public_ids = {row["id"] for row in config["public"]}
    hidden_ids = {row["id"] for row in config["hidden"]}
    assert len(public_ids) == 8
    assert len(hidden_ids) == 16
    assert config["timing_repetitions"] == 5
    assert public_ids.isdisjoint(hidden_ids)
    assert manifest["results_tree_visible_in_agent_seed"] is False
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")
    solver = output / "agent_seed" / "solver.py"
    assert (output / "owner_eval" / "starter.py").read_bytes() == solver.read_bytes()
    assert not any("results" in path.parts for path in (output / "agent_seed").rglob("*"))
    assert not any("expected" in path.read_text(encoding="utf-8") for path in (output / "agent_seed").rglob("*.json"))
    assert audit_candidate_source(solver.read_text(encoding="utf-8")) == []
    assert np.isfinite(config["hidden"][0]["expected"]).all()


def test_build_accepts_frozen_prior_task_id(tmp_path: Path) -> None:
    launcher = tmp_path / "launcher.py"
    launcher.write_text("print('owner')\n", encoding="utf-8")
    output = tmp_path / "snapshot"

    manifest = build(
        output=output,
        launcher=launcher,
        task_id="algotune-ode-stiff-robertson-v1",
    )

    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    assert manifest["task_id"] == "algotune-ode-stiff-robertson-v1"
    assert contract["task_id"] == "algotune-ode-stiff-robertson-v1"
    assert contract["allowed_edit_surface"] == ["solver.py"]
    assert contract["metric_key"] == "mean_speedup"
    assert contract["metric_direction"] == "increase"
    assert contract["primary_metrics"] == ["mean_speedup"]


def test_build_script_is_directly_executable() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_algotune_robertson_canary.py"),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "--task-id" in result.stdout
