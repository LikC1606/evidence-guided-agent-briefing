from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.io import savemat

from scripts import build_cwru_vibration_benchmark as builder
from scripts.cwru_vibration_owner_launcher import (
    audit_candidate_source,
    evaluator_sha256,
    score_submission,
)


def _write_sources(root: Path, monkeypatch) -> None:
    root.mkdir()
    replacements = []
    samples = 512
    for source in builder.SOURCE_FILES:
        time = np.linspace(0.0, 1.0, samples, endpoint=False)
        frequency = 3.0 + source.class_id * 2.0
        drive = np.sin(2.0 * np.pi * frequency * time) + 0.01 * source.load_hp
        fan = np.cos(2.0 * np.pi * frequency * time) + 0.02 * source.load_hp
        path = root / f"{source.file_id}.mat"
        savemat(
            path,
            {
                builder._signal_key(source.file_id, "DE"): drive[:, None],
                builder._signal_key(source.file_id, "FE"): fan[:, None],
            },
        )
        replacements.append(
            builder.SourceFile(
                source.file_id,
                source.load_hp,
                source.class_id,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
    monkeypatch.setattr(builder, "SOURCE_FILES", tuple(replacements))
    monkeypatch.setattr(builder, "WINDOW_LENGTH", 32)
    monkeypatch.setattr(builder, "WINDOWS_PER_RECORD", 4)


def test_builder_freezes_recording_disjoint_tasks(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source"
    _write_sources(source, monkeypatch)
    output = tmp_path / "snapshot"
    report = builder.build_suite(
        source_root=source,
        output=output,
        launcher=Path(__file__).parents[1]
        / "scripts"
        / "cwru_vibration_owner_launcher.py",
    )
    assert report["status"] == "ready_for_native_headroom"
    assert report["treatment_outcomes_seen"] is False
    assert report["task_ids"] == ["anon-vibration-de-v0", "anon-vibration-fe-v0"]
    for task_id in report["task_ids"]:
        task = output / task_id
        train = pd.read_csv(task / "agent_seed" / "public" / "train.csv")
        validation = pd.read_csv(task / "owner_eval" / "validation_inputs.csv")
        test = pd.read_csv(task / "owner_eval" / "test_inputs.csv")
        assert (len(train), len(validation), len(test)) == (32, 16, 16)
        assert not set(train["row_id"]) & set(validation["row_id"])
        assert not set(train["row_id"]) & set(test["row_id"])
        assert not set(validation["row_id"]) & set(test["row_id"])
        identity = json.loads(
            (task / "owner_eval" / "source_identity.json").read_text()
        )
        split_files = {
            split: {item["source_file_id"] for item in rows}
            for split, rows in identity["lineage"].items()
        }
        assert not split_files["train"] & split_files["validation"]
        assert not split_files["train"] & split_files["test"]
        assert not split_files["validation"] & split_files["test"]
        program = (task / "agent_seed" / "program.md").read_text().lower()
        assert "cwru" not in program
        assert "bearing" not in program
        assert "vibration" not in program
        manifest = json.loads((task / "build_manifest.json").read_text())
        assert manifest["baseline_secondary"]["public"]["submission_valid"] is True
        assert manifest["evaluator_sha256"] == evaluator_sha256(
            task / "owner_eval"
        )


def test_submission_contract_scores_four_balanced_classes(tmp_path: Path) -> None:
    labels = pd.DataFrame(
        {"row_id": [f"r{i}" for i in range(8)], "target": [0, 1, 2, 3] * 2}
    )
    probability = np.full((8, 4), 0.05)
    probability[np.arange(8), labels["target"]] = 0.85
    submission = pd.DataFrame({"row_id": labels["row_id"]})
    for class_id in range(4):
        submission[f"p{class_id}"] = probability[:, class_id]
    labels_path = tmp_path / "labels.csv"
    submission_path = tmp_path / "submission.csv"
    labels.to_csv(labels_path, index=False)
    submission.to_csv(submission_path, index=False)
    metrics = score_submission(labels_path, submission_path)
    assert metrics["macro_roc_auc"] == 1.0
    assert metrics["macro_average_precision"] == 1.0
    assert metrics["accuracy"] == 1.0


def test_candidate_audit_blocks_source_identity() -> None:
    source = """\
def main():
    task = "CWRU bearingdatacenter"
    return task
"""
    errors = audit_candidate_source(source)
    assert "forbidden_string:cwru" in errors
    assert "forbidden_string:bearingdatacenter" in errors
