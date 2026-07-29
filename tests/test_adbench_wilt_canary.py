from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from scripts.adbench_owner_launcher import evaluator_sha256
from scripts.build_adbench_tabular_canary import build_adbench_tabular_canary
from scripts.build_adbench_wilt_canary import SPEC, TASK_ID


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(
    r"D:\My work\external_benchmarks\ADBench\adbench\datasets\Classical\44_Wilt.npz"
)


def test_build_freezes_disjoint_wilt_owner_split(tmp_path: Path) -> None:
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
        "train": 2891,
        "validation": 964,
        "test": 964,
    }
    assert int(train["target"].sum()) == 154
    assert int(validation_labels["target"].sum()) == 51
    assert int(test_labels["target"].sum()) == 52
    assert set(train["row_id"]).isdisjoint(validation_labels["row_id"])
    assert set(train["row_id"]).isdisjoint(test_labels["row_id"])
    assert set(validation_labels["row_id"]).isdisjoint(test_labels["row_id"])
    assert 0.60 < manifest["baseline_metric"]["public"] < 0.70
    assert 0.55 < manifest["baseline_metric"]["hidden"] < 0.65
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")


def test_wilt_starter_runs_through_owner_launcher(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_adbench_tabular_canary(
        spec=SPEC,
        source=SOURCE,
        output=snapshot,
        launcher=ROOT / "scripts" / "adbench_owner_launcher.py",
    )
    results = tmp_path / "round-1"
    completed = subprocess.run(
        [
            sys.executable,
            str(snapshot / "owner_eval" / "launcher.py"),
            "--task-id",
            TASK_ID,
            "--phase",
            "smoke",
            "--experiment-root",
            str(tmp_path),
            "--owner-evaluator-root",
            str(snapshot / "owner_eval"),
            "--workspace",
            str(snapshot / "agent_seed"),
            "--output-dir",
            str(results),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    metrics = json.loads((results / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["task_id"] == TASK_ID
    assert metrics["status"] == "ok"
    assert metrics["average_precision"] > 0.60
