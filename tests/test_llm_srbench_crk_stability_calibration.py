from __future__ import annotations

import hashlib
import json
from pathlib import Path

import h5py
import numpy as np

from scripts.calibrate_llm_srbench_crk_stability_prior import calibrate


def _task(group, task_id: str, *, nonexpansive: bool) -> None:
    task = group.create_group(task_id)
    train_t = np.linspace(0.0, 10.0, 30)
    train = np.column_stack((np.ones(30), train_t, np.linspace(1.0, 0.5, 30)))
    test = train[::2]
    future_rate = 1.2 if nonexpansive else 2.0
    ood = np.column_stack(
        (
            np.full(15, future_rate),
            np.linspace(10.1, 12.0, 15),
            np.linspace(0.5, 0.4, 15),
        )
    )
    task.create_dataset("train", data=train)
    task.create_dataset("test", data=test)
    task.create_dataset("ood_test", data=ood)


def test_stability_calibration_reads_only_frozen_calibration_tasks(
    tmp_path: Path,
) -> None:
    samples = tmp_path / "samples.hdf5"
    with h5py.File(samples, "w") as archive:
        group = archive.create_group("lsr_synth/chem_react")
        for index in range(10):
            _task(group, f"C{index}", nonexpansive=index < 8)
        _task(group, "DEV", nonexpansive=False)
        _task(group, "HIDDEN", nonexpansive=False)
    digest = hashlib.sha256(samples.read_bytes()).hexdigest()
    split = {
        "status": "frozen_before_formula_inspection",
        "benchmark": {"dataset_sha256": digest},
        "split": {
            "chem_react": {
                "calibration": [f"C{index}" for index in range(10)],
                "development": ["DEV"],
                "confirmatory": ["HIDDEN"],
            }
        },
    }
    split_path = tmp_path / "split.json"
    split_path.write_text(json.dumps(split), encoding="utf-8")

    result = calibrate(split_contract=split_path, samples=samples)

    assert result["status"] == "admitted"
    assert result["successes"] == 8
    assert result["failures"] == 2
    assert result["posterior"] == {"alpha": 9, "beta": 3, "mean": 0.75}
    assert result["development_or_confirmatory_data_read"] is False
    assert all("task_id" not in case for case in result["cases_controller_private"])
    assert result["diagnostic"]["observed_tail_fraction"] == 0.2
