from __future__ import annotations

import hashlib
import json
from pathlib import Path

import h5py
import numpy as np
import pytest

from scripts.calibrate_llm_srbench_matsci_prior import (
    OOD_NMSE_THRESHOLD,
    _affine_interaction_nmse,
    calibrate,
)


def _rows(*, nonlinear: bool, offset: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    epsilon_train, temperature_train = np.meshgrid(
        np.linspace(0.05, 1.0, 10), np.linspace(300.0, 700.0, 8)
    )
    epsilon_ood, temperature_ood = np.meshgrid(
        np.linspace(1.2, 2.0, 8), np.linspace(760.0, 1000.0, 5)
    )
    epsilon_train = epsilon_train.reshape(-1)
    temperature_train = temperature_train.reshape(-1)
    epsilon_ood = epsilon_ood.reshape(-1)
    temperature_ood = temperature_ood.reshape(-1)

    def target(epsilon: np.ndarray, temperature: np.ndarray) -> np.ndarray:
        base = 2.0 + 3.0 * epsilon + 0.01 * temperature + 0.02 * epsilon * temperature
        if nonlinear:
            base = base + 8.0 * epsilon**3 + 0.00008 * temperature**2
        return base + offset

    train = np.column_stack(
        [target(epsilon_train, temperature_train), epsilon_train, temperature_train]
    )
    ood = np.column_stack(
        [target(epsilon_ood, temperature_ood), epsilon_ood, temperature_ood]
    )
    return train, ood


def test_affine_interaction_diagnostic_separates_nonaffinity() -> None:
    affine_train, affine_ood = _rows(nonlinear=False)
    nonlinear_train, nonlinear_ood = _rows(nonlinear=True)

    assert _affine_interaction_nmse(affine_train, affine_ood) < 1.0e-20
    assert _affine_interaction_nmse(nonlinear_train, nonlinear_ood) > OOD_NMSE_THRESHOLD


def test_calibration_uses_only_frozen_matsci_reference_tasks(tmp_path: Path) -> None:
    samples = tmp_path / "samples.hdf5"
    calibration_ids = [f"Cal{i}" for i in range(7)]
    with h5py.File(samples, "w") as archive:
        group = archive.create_group("lsr_synth/matsci")
        for index, task_id in enumerate(calibration_ids):
            train, ood = _rows(nonlinear=index < 5, offset=float(index))
            task = group.create_group(task_id)
            task.create_dataset("train", data=train)
            task.create_dataset("ood_test", data=ood)
    samples_sha = hashlib.sha256(samples.read_bytes()).hexdigest()
    split = {
        "status": "frozen_before_formula_inspection",
        "benchmark": {"dataset_sha256": samples_sha},
        "split": {
            "matsci": {
                "calibration": calibration_ids,
                "development": ["Dev0"],
                "confirmatory": ["Confirm0"],
            }
        },
    }
    split_path = tmp_path / "split.json"
    split_path.write_text(json.dumps(split), encoding="utf-8")

    result = calibrate(split_contract=split_path, samples=samples)

    assert result["status"] == "admitted"
    assert result["successes"] == 5
    assert result["failures"] == 2
    assert result["posterior"] == {
        "alpha": 6,
        "beta": 3,
        "mean": pytest.approx(2 / 3),
    }
    assert result["development_or_confirmatory_data_read"] is False
    assert all(result["checks"].values())
    assert result["prior_usability"]["status"] == "admitted"
    assert result["agent_visible_proxy"]["target_data_used"] == "official train only"
    assert all(
        set(row) == {
            "case_index",
            "task_id_sha256",
            "affine_interaction_ood_nmse",
            "state",
            "visible_proxy",
            "visible_proxy_state",
        }
        for row in result["cases_controller_private"]
    )


def test_calibration_abstains_when_visible_proxy_is_not_predictive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    samples = tmp_path / "samples.hdf5"
    calibration_ids = [f"Cal{i}" for i in range(6)]
    with h5py.File(samples, "w") as archive:
        group = archive.create_group("lsr_synth/matsci")
        for index, task_id in enumerate(calibration_ids):
            train, ood = _rows(nonlinear=index < 5, offset=float(index))
            task = group.create_group(task_id)
            task.create_dataset("train", data=train)
            task.create_dataset("ood_test", data=ood)
    split = {
        "status": "frozen_before_formula_inspection",
        "benchmark": {"dataset_sha256": hashlib.sha256(samples.read_bytes()).hexdigest()},
        "split": {
            "matsci": {
                "calibration": calibration_ids,
                "development": ["Dev0"],
                "confirmatory": ["Confirm0"],
            }
        },
    }
    split_path = tmp_path / "split.json"
    split_path.write_text(json.dumps(split), encoding="utf-8")
    monkeypatch.setattr(
        "scripts.calibrate_llm_srbench_matsci_prior._agent_visible_support_edge_gain",
        lambda _: {
            "affine_interaction_nmse": 1.0,
            "quadratic_response_surface_nmse": 1.0,
            "cubic_response_surface_nmse": 1.0,
            "best_nonaffine_log10_nmse_gain": 0.0,
        },
    )

    result = calibrate(split_contract=split_path, samples=samples)

    assert result["status"] == "abstain"
    assert result["prior_usability"]["status"] == "abstain"
    assert result["checks"]["agent_visible_proxy_predictive"] is False


def test_calibration_rejects_dataset_hash_drift(tmp_path: Path) -> None:
    samples = tmp_path / "samples.hdf5"
    samples.write_bytes(b"not the frozen archive")
    split = tmp_path / "split.json"
    split.write_text(
        json.dumps(
            {
                "status": "frozen_before_formula_inspection",
                "benchmark": {"dataset_sha256": "0" * 64},
                "split": {
                    "matsci": {
                        "calibration": [f"C{i}" for i in range(5)],
                        "development": ["D"],
                        "confirmatory": ["H"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="dataset hash"):
        calibrate(split_contract=split, samples=samples)
