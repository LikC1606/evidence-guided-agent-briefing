from __future__ import annotations

import json
from pathlib import Path

import h5py
import numpy as np

from scripts.calibrate_llm_srbench_bpg_prior import calibrate


def _task(group, task_id: str, nonlinear: bool) -> None:
    task = group.create_group(task_id)
    for split, population in {
        "train": np.linspace(0.2, 2.0, 30),
        "test": np.linspace(0.3, 1.9, 15),
        "ood_test": np.linspace(3.0, 5.0, 15),
    }.items():
        target = population - 0.2 * population**2
        if nonlinear:
            target = target + 0.3 * population**3
        data = np.column_stack((target, np.arange(len(population)), population))
        task.create_dataset(split, data=data)


def test_calibration_reads_only_frozen_calibration_tasks(tmp_path: Path) -> None:
    samples = tmp_path / "samples.hdf5"
    with h5py.File(samples, "w") as archive:
        group = archive.create_group("lsr_synth/bio_pop_growth")
        for index in range(10):
            _task(group, f"C{index}", nonlinear=index < 8)
        _task(group, "DEV", nonlinear=True)
        _task(group, "HIDDEN", nonlinear=True)
    import hashlib

    digest = hashlib.sha256(samples.read_bytes()).hexdigest()
    split = {
        "status": "frozen_before_formula_inspection",
        "benchmark": {"dataset_sha256": digest},
        "split": {
            "bio_pop_growth": {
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
