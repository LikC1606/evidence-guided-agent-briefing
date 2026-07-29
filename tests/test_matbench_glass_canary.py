from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from scripts.build_matbench_glass_canary import SOURCE_SHA256, TASK_ID, build
from scripts.matbench_classification_owner_launcher import (
    audit_candidate_source,
    evaluator_sha256,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def _build(tmp_path: Path) -> Path:
    output = tmp_path / "snapshot"
    build(
        source=DATA / "matbench_glass.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=output,
        launcher=ROOT / "scripts" / "matbench_classification_owner_launcher.py",
    )
    return output


def test_build_freezes_disjoint_official_glass_folds(tmp_path: Path) -> None:
    output = _build(tmp_path)
    manifest = json.loads((output / "build_manifest.json").read_text(encoding="utf-8"))
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    train = pd.read_csv(output / "agent_seed" / "public" / "train.csv")
    validation = pd.read_csv(output / "owner_eval" / "validation_labels.csv")
    hidden = pd.read_csv(output / "owner_eval" / "test_labels.csv")

    assert manifest["task_id"] == TASK_ID
    assert manifest["source_sha256"] == SOURCE_SHA256
    assert contract["split_counts"] == {"train": 3408, "validation": 1136, "test": 1136}
    assert set(train["row_id"]).isdisjoint(validation["row_id"])
    assert set(train["row_id"]).isdisjoint(hidden["row_id"])
    assert set(validation["row_id"]).isdisjoint(hidden["row_id"])
    assert 0.5 < manifest["baseline_metric"]["public"] < 0.95
    assert 0.5 < manifest["baseline_metric"]["hidden"] < 0.95
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")


def test_glass_starter_is_auditable_and_runs_through_owner(tmp_path: Path) -> None:
    output = _build(tmp_path)
    source = (output / "agent_seed" / "method.py").read_text(encoding="utf-8")
    assert audit_candidate_source(source) == []
    results = tmp_path / "round-1"
    completed = subprocess.run(
        [
            sys.executable,
            str(output / "owner_eval" / "launcher.py"),
            "--task-id",
            TASK_ID,
            "--phase",
            "smoke",
            "--experiment-root",
            str(tmp_path),
            "--owner-evaluator-root",
            str(output / "owner_eval"),
            "--workspace",
            str(output / "agent_seed"),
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
    assert metrics["row_count"] == 1136
    assert 0.5 < metrics["roc_auc"] < 1.0
