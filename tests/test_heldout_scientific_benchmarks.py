from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.build_heldout_scientific_benchmarks import (
    CMAPSS_COLUMNS,
    CONCRETE_COLUMNS,
    QSAR_COLUMNS,
    build_task,
)
from scripts.regression_benchmark_scorer import score_predictions
from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


def _write_tabular_sources(root: Path) -> None:
    qsar = root / "qsar"
    concrete = root / "concrete"
    qsar.mkdir(parents=True)
    concrete.mkdir(parents=True)
    rng = np.random.default_rng(11)
    qsar_frame = pd.DataFrame(rng.normal(size=(100, 7)))
    qsar_frame.to_csv(qsar / "qsar_fish_toxicity.csv", sep=";", header=False, index=False)
    concrete_frame = pd.DataFrame(rng.normal(size=(100, len(CONCRETE_COLUMNS))))
    concrete_frame.to_csv(concrete / "concrete.csv", index=False)


def _write_cmapss_sources(root: Path) -> None:
    rows: list[list[float]] = []
    test_rows: list[list[float]] = []
    for unit_id in range(1, 11):
        maximum = 30 + unit_id
        for cycle in range(1, maximum + 1):
            values = [unit_id, cycle, 0.0, 0.0, 100.0]
            values.extend([float(cycle + index) for index in range(21)])
            rows.append(values)
        for cycle in range(1, 16 + unit_id):
            values = [unit_id, cycle, 0.0, 0.0, 100.0]
            values.extend([float(cycle + index) for index in range(21)])
            test_rows.append(values)
    pd.DataFrame(rows, columns=CMAPSS_COLUMNS).to_csv(
        root / "train_FD001.txt", sep=" ", header=False, index=False
    )
    pd.DataFrame(test_rows, columns=CMAPSS_COLUMNS).to_csv(
        root / "test_FD001.txt", sep=" ", header=False, index=False
    )
    pd.Series(np.arange(10, 20)).to_csv(
        root / "RUL_FD001.txt", header=False, index=False
    )


def test_scorer_requires_exact_ids_and_reports_finite_metrics(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    submission = tmp_path / "submission.csv"
    pd.DataFrame({"row_id": [1, 2, 3], "target": [2.0, 4.0, 8.0]}).to_csv(
        labels, index=False
    )
    pd.DataFrame({"row_id": [3, 1, 2], "prediction": [7.0, 3.0, 5.0]}).to_csv(
        submission, index=False
    )

    metrics = score_predictions(labels, submission, include_nasa_score=True)

    assert metrics["rmse"] == pytest.approx(1.0)
    assert metrics["mae"] == pytest.approx(1.0)
    assert metrics["invalid_count"] == 0
    assert metrics["nasa_score"] > 0.0
    pd.DataFrame({"row_id": [1, 2], "prediction": [3.0, 5.0]}).to_csv(
        submission, index=False
    )
    with pytest.raises(ValueError, match="row IDs"):
        score_predictions(labels, submission)


@pytest.mark.parametrize("task_id", ["qsar-fish-toxicity", "concrete-strength"])
def test_tabular_builder_hides_test_labels_and_runs_baseline(
    tmp_path: Path, task_id: str
) -> None:
    source = tmp_path / "source"
    _write_tabular_sources(source)
    task = tmp_path / task_id

    manifest = build_task(source, task, task_id, verify_source_hashes=False)

    assert manifest["selection_status"] == "frozen_before_arm_endpoints"
    assert len(manifest["evaluator_code_sha256"]) == 64
    assert sum(manifest["split_counts"].values()) == 100
    workspace = task / "workspace_seed"
    assert not (workspace / "test_labels.csv").exists()
    assert not (workspace / "public" / "test_labels.csv").exists()
    contract = json.loads((workspace / "task_contract.json").read_text(encoding="utf-8"))
    assert validate_task_contract(contract) == []
    assert contract["agent_context_files"] == []
    assert contract["prior_context"]["timing"] == "frozen_before_first_attempt"
    assert contract["prior_context"]["visibility"] == "shared_with_all_arms"
    assert contract["prior_context"]["descriptors"]
    assert contract["prior_context"]["exchangeability_scope"]
    validation = subprocess.run(
        [sys.executable, "validate_public.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert validation.returncode == 0, validation.stderr
    metrics = json.loads(
        (workspace / "public_validation_metrics.json").read_text(encoding="utf-8")
    )
    assert metrics["status"] == "ok"
    assert np.isfinite(metrics["rmse"])


def test_cmapss_builder_uses_disjoint_units_and_one_prediction_per_unit(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    _write_cmapss_sources(source)
    task = tmp_path / "cmapss"

    manifest = build_task(
        source, task, "cmapss-fd001-rul", verify_source_hashes=False
    )

    assert manifest["split_counts"]["train_units"] == 8
    assert manifest["split_counts"]["validation_units"] == 2
    workspace = task / "workspace_seed"
    contract = json.loads((workspace / "task_contract.json").read_text(encoding="utf-8"))
    assert validate_task_contract(contract) == []
    assert contract["prior_context"] == {
        "timing": "frozen_before_first_attempt",
        "visibility": "shared_with_all_arms",
        "descriptors": [
            "run-to-failure multivariate turbofan-engine trajectories",
            "one operating condition and one fault mode",
            "training units are observed to failure and evaluation units are truncated",
            "inputs contain cycle, three operating settings, and 21 sensor channels",
        ],
        "exchangeability_scope": (
            "Run-to-failure turbofan prognostics studies with one operating condition, "
            "one fault mode, multivariate condition monitoring, and truncated-trajectory "
            "remaining-useful-life prediction."
        ),
        "excluded_information": [
            "target labels or target values",
            "validation or endpoint metrics",
            "residuals or fitted-error summaries",
            "hidden benchmark identity or hidden endpoint outcomes",
            "sibling trajectories or current-run feedback",
        ],
    }
    train = pd.read_csv(workspace / "public" / "train.csv")
    validation = pd.read_csv(workspace / "public" / "validation_inputs.csv")
    assert set(train["unit_id"]).isdisjoint(set(validation["unit_id"]))
    completed = subprocess.run(
        [sys.executable, "validate_public.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    submission = pd.read_csv(workspace / "submission.public-validation.csv")
    assert len(submission) == 2
    metrics = json.loads(
        (workspace / "public_validation_metrics.json").read_text(encoding="utf-8")
    )
    assert metrics["status"] == "ok"
    assert "nasa_score" in metrics

    for phase, expected_count in (("smoke", 2), ("confirmatory", 10)):
        output = tmp_path / f"owner-{phase}"
        owner_run = subprocess.run(
            [
                sys.executable,
                str(task / "owner_eval" / "launcher.py"),
                "--task-id",
                "cmapss-fd001-rul",
                "--phase",
                phase,
                "--experiment-root",
                str(tmp_path),
                "--owner-evaluator-root",
                str(task / "owner_eval"),
                "--workspace",
                str(workspace),
                "--output-dir",
                str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert owner_run.returncode == 0, owner_run.stderr
        owner_metrics = json.loads((output / "metrics.json").read_text())
        assert owner_metrics["prediction_count"] == expected_count


def test_cmapss_fd003_builder_uses_two_fault_mode_task_context(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    _write_cmapss_sources(source)
    for kind in ("train", "test", "RUL"):
        (source / f"{kind}_FD003.txt").write_bytes(
            (source / f"{kind}_FD001.txt").read_bytes()
        )
    task = tmp_path / "cmapss-fd003"

    manifest = build_task(
        source, task, "cmapss-fd003-rul", verify_source_hashes=False
    )

    assert manifest["task_id"] == "cmapss-fd003-rul"
    assert manifest["split_counts"]["train_units"] == 8
    contract = json.loads(
        (task / "workspace_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    assert validate_task_contract(contract) == []
    assert contract["benchmark"] == (
        "NASA C-MAPSS FD003 run-to-failure prognostics benchmark"
    )
    assert "one operating condition and two fault modes" in contract["prior_context"][
        "descriptors"
    ]
    assert "two fault modes" in contract["prior_context"]["exchangeability_scope"]


def test_fd004_builder_separates_agent_task_view_from_controller_prior_context(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    _write_cmapss_sources(source)
    for kind in ("train", "test", "RUL"):
        (source / f"{kind}_FD004.txt").write_bytes(
            (source / f"{kind}_FD001.txt").read_bytes()
        )
    task = tmp_path / "turbofan-heldout"

    manifest = build_task(
        source, task, "turbofan-rul-heldout-v0", verify_source_hashes=False
    )

    assert manifest["task_id"] == "turbofan-rul-heldout-v0"
    assert manifest["split_counts"]["train_units"] == 8
    contract = json.loads(
        (task / "workspace_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    assert validate_task_contract(contract) == []
    visible_text = json.dumps(contract) + (task / "workspace_seed" / "program.md").read_text()
    assert "FD004" not in visible_text
    assert "six operating conditions" not in visible_text
    assert "two fault modes" not in visible_text
    assert not any("http" in value for value in contract["source_constraints"])
    controller = json.loads(
        (task / "prior_task_contract.json").read_text(encoding="utf-8")
    )
    assert validate_prior_compiler_task_contract(controller) == []
    assert controller["prior_context"]["visibility"] == (
        "controller_prior_compilation_only"
    )
    assert "hidden benchmark identity or hidden endpoint outcomes" not in controller[
        "prior_context"
    ]["excluded_information"]
    assert "held-out split identity or endpoint outcomes" in controller[
        "prior_context"
    ]["excluded_information"]
    assert controller["benchmark"] == (
        "NASA C-MAPSS FD004 run-to-failure prognostics benchmark"
    )
    assert "six operating conditions and two fault modes" in controller[
        "prior_context"
    ]["descriptors"]
    scope = controller["prior_context"]["exchangeability_scope"]
    assert "six operating conditions" in scope
    assert "two fault modes" in scope
    assert any("http" in value for value in controller["source_constraints"])
    assert manifest["prior_task_contract_sha256"]


def test_owner_launcher_scores_in_an_isolated_temporary_directory(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write_tabular_sources(source)
    task = tmp_path / "task"
    build_task(source, task, "qsar-fish-toxicity", verify_source_hashes=False)
    results = tmp_path / "results"

    completed = subprocess.run(
        [
            sys.executable,
            str(task / "owner_eval" / "launcher.py"),
            "--task-id",
            "qsar-fish-toxicity",
            "--phase",
            "smoke",
            "--experiment-root",
            str(tmp_path),
            "--owner-evaluator-root",
            str(task / "owner_eval"),
            "--workspace",
            str(task / "workspace_seed"),
            "--output-dir",
            str(results),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    metrics = json.loads((results / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["status"] == "ok"
    assert metrics["evaluator_sha256"] == json.loads(
        (task / "build_manifest.json").read_text(encoding="utf-8")
    )["evaluator_code_sha256"]
    assert (results / "submission.csv").is_file()
