from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from scripts.adbench_owner_launcher import (
    audit_candidate_source,
    evaluator_sha256,
    score_submission,
)
from scripts.build_adbench_speech_canary import SOURCE_SHA256, STARTER, TASK_ID, build


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\datasets\adbench\36_speech.npz")


def test_starter_passes_audit_and_network_or_owner_access_does_not() -> None:
    assert audit_candidate_source(STARTER) == []
    assert "forbidden_import:requests" in audit_candidate_source(
        "import requests\ndef main(): pass\n"
    )
    assert "forbidden_string:owner_eval" in audit_candidate_source(
        "def main():\n x = 'owner_eval'\n"
    )


def test_submission_scorer_requires_exact_rows_and_finite_scores(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    submission = tmp_path / "submission.csv"
    pd.DataFrame({"row_id": [1, 2, 3], "target": [0, 1, 0]}).to_csv(
        labels, index=False
    )
    pd.DataFrame(
        {"row_id": [1, 2, 3], "anomaly_score": [0.1, 0.9, 0.2]}
    ).to_csv(submission, index=False)
    metrics = score_submission(labels, submission)
    assert metrics["submission_valid"] is True
    assert metrics["average_precision"] == 1.0
    assert metrics["roc_auc"] == 1.0


def test_build_freezes_owner_split_and_baseline(tmp_path: Path) -> None:
    assert SOURCE.is_file(), "frozen ADBench speech source is required"
    output = tmp_path / "snapshot"
    launcher = ROOT / "scripts" / "adbench_owner_launcher.py"
    manifest = build(source=SOURCE, output=output, launcher=launcher)
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    train = pd.read_csv(output / "agent_seed" / "public" / "train.csv")
    validation_labels = pd.read_csv(output / "owner_eval" / "validation_labels.csv")
    test_labels = pd.read_csv(output / "owner_eval" / "test_labels.csv")

    assert manifest["task_id"] == TASK_ID
    assert manifest["source_sha256"] == SOURCE_SHA256
    assert contract["metric_key"] == "average_precision"
    assert contract["split_counts"] == {
        "train": 2211,
        "validation": 737,
        "test": 738,
    }
    assert len(train) == 2211
    assert int(train["target"].sum()) == 37
    assert int(validation_labels["target"].sum()) == 12
    assert int(test_labels["target"].sum()) == 12
    assert set(train["row_id"]).isdisjoint(validation_labels["row_id"])
    assert set(train["row_id"]).isdisjoint(test_labels["row_id"])
    assert set(validation_labels["row_id"]).isdisjoint(test_labels["row_id"])
    assert 0.0 < manifest["baseline_metric"]["public"] < 0.98
    assert 0.0 < manifest["baseline_metric"]["hidden"] < 0.98
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")
    assert not (output / "agent_seed" / "public" / "validation_labels.csv").exists()
