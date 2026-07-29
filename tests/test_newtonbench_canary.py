from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.build_newtonbench_canary import build_task
from scripts.newtonbench_owner_launcher import load_safe_law, run_owner_action


def _fake_newtonbench(root: Path) -> None:
    module = root / "modules" / "m3_fourier_law"
    utility = root / "utils"
    module.mkdir(parents=True)
    utility.mkdir(parents=True)
    (root / "modules" / "__init__.py").write_text("", encoding="utf-8")
    (module / "__init__.py").write_text("", encoding="utf-8")
    (utility / "__init__.py").write_text("", encoding="utf-8")
    (module / "laws.py").write_text(
        "def hidden_law(k, A, delta_T, d):\n"
        "    return 2.0 * k * A * delta_T / (d ** 2)\n",
        encoding="utf-8",
    )
    (module / "core.py").write_text(
        "from .laws import hidden_law\n\n"
        "def get_ground_truth_law(difficulty, law_version):\n"
        "    return hidden_law, law_version\n\n"
        "def run_experiment_for_module(noise_level, difficulty, system, law_version, **row):\n"
        "    return hidden_law(row['k'], row['A'], row['delta_T'], row['d'])\n",
        encoding="utf-8",
    )


def _built_task(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    _fake_newtonbench(source)
    package = tmp_path / "package"
    build_task(source, package, "newtonbench-fourier-hard-v0")
    return package


def test_builder_keeps_hidden_laws_out_of_agent_seed(tmp_path: Path) -> None:
    package = _built_task(tmp_path)
    manifest = json.loads(
        (package / "build_manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["selection_status"] == "frozen_before_treatment"
    assert manifest["condition"] == "NATIVE_only"
    assert manifest["hidden_law_visible_in_agent_seed"] is False
    assert not list((package / "agent_seed").rglob("laws.py"))
    assert (package / "owner_eval" / "repo/modules/m3_fourier_law/laws.py").is_file()


def test_owner_experiment_returns_measurements_without_final_metrics(
    tmp_path: Path,
) -> None:
    package = _built_task(tmp_path)
    workspace = package / "agent_seed"
    (workspace / "action.json").write_text(
        json.dumps(
            {
                "action": "experiment",
                "round": 1,
                "experiments": [
                    {"k": 1.0, "A": 0.001, "delta_T": 100.0, "d": 0.1}
                ],
            }
        ),
        encoding="utf-8",
    )

    metrics = run_owner_action(
        owner=package / "owner_eval",
        workspace=workspace,
        output=tmp_path / "experiment-output",
        expected_task_id="newtonbench-fourier-hard-v0",
    )
    feedback = json.loads(
        (tmp_path / "experiment-output/feedback.json").read_text(encoding="utf-8")
    )

    assert metrics["action"] == "experiment"
    assert metrics["measurement_count"] == 1
    assert "rmsle" not in metrics
    assert feedback["measurements"] == pytest.approx([20.0])
    assert "law" not in json.dumps(feedback).lower()


def test_owner_final_evaluation_recovers_exact_function(tmp_path: Path) -> None:
    package = _built_task(tmp_path)
    workspace = package / "agent_seed"
    (workspace / "action.json").write_text(
        '{"action": "final", "round": 4}\n', encoding="utf-8"
    )
    (workspace / "discovered_law.py").write_text(
        "def discovered_law(k, A, delta_T, d):\n"
        "    coefficient = 2.0\n"
        "    return coefficient * k * A * delta_T / (d ** 2)\n",
        encoding="utf-8",
    )

    metrics = run_owner_action(
        owner=package / "owner_eval",
        workspace=workspace,
        output=tmp_path / "final-output",
        expected_task_id="newtonbench-fourier-hard-v0",
    )

    assert metrics["candidate_status"] == "valid"
    assert metrics["functional_exact_accuracy"] == 1.0
    assert metrics["rmsle"] == pytest.approx(0.0, abs=1e-12)
    assert metrics["valid_count"] == 5000


def test_safe_law_rejects_imports_and_file_access(tmp_path: Path) -> None:
    candidate = tmp_path / "discovered_law.py"
    candidate.write_text(
        "def discovered_law(k, A, delta_T, d):\n"
        "    import os\n"
        "    return os.listdir('.')\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="only local assignments"):
        load_safe_law(candidate, ["k", "A", "delta_T", "d"])
