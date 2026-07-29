from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from scripts.adbench_owner_launcher import evaluator_sha256
from scripts.build_adbench_fault_canary import SPEC, TASK_ID
from scripts.build_adbench_tabular_canary import build_adbench_tabular_canary


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(
    r"D:\My work\external_benchmarks\ADBench\adbench\datasets\Classical\12_fault.npz"
)


def test_build_freezes_disjoint_fault_owner_split(tmp_path: Path) -> None:
    output = tmp_path / "snapshot"
    manifest = build_adbench_tabular_canary(
        spec=SPEC,
        source=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "adbench_owner_launcher.py",
    )
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    train = pd.read_csv(output / "agent_seed" / "public" / "train.csv")
    validation_labels = pd.read_csv(output / "owner_eval" / "validation_labels.csv")
    test_labels = pd.read_csv(output / "owner_eval" / "test_labels.csv")

    assert manifest["task_id"] == TASK_ID
    assert contract["split_counts"] == {
        "train": 1164,
        "validation": 388,
        "test": 389,
    }
    assert int(train["target"].sum()) == 404
    assert int(validation_labels["target"].sum()) == 134
    assert int(test_labels["target"].sum()) == 135
    assert set(train["row_id"]).isdisjoint(validation_labels["row_id"])
    assert set(train["row_id"]).isdisjoint(test_labels["row_id"])
    assert set(validation_labels["row_id"]).isdisjoint(test_labels["row_id"])
    assert 0.60 < manifest["baseline_metric"]["public"] < 0.65
    assert 0.63 < manifest["baseline_metric"]["hidden"] < 0.68
    assert manifest["native_ceiling_threshold"] == 0.95
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")
