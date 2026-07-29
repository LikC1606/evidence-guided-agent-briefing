from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts import build_uci_har_inertial_benchmark as builder
from scripts.uci_har_owner_launcher import evaluator_sha256


def _write_vector(path: Path, values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, values, fmt="%d")


def _write_signal(path: Path, values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, values, fmt="%.8f")


def _write_source(root: Path, monkeypatch) -> None:
    outer = root / builder.OUTER_ARCHIVE_NAME
    inner = root / "outer" / "UCI HAR Dataset.zip"
    data = root / "data" / "UCI HAR Dataset"
    inner.parent.mkdir(parents=True)
    outer.write_bytes(b"outer")
    inner.write_bytes(b"inner")
    monkeypatch.setattr(builder, "OUTER_ARCHIVE_SHA256", hashlib.sha256(b"outer").hexdigest())
    monkeypatch.setattr(builder, "INNER_ARCHIVE_SHA256", hashlib.sha256(b"inner").hexdigest())
    member_hashes = {}
    for partition, subjects in (
        ("train", (*builder.TRAIN_SUBJECTS, *builder.PUBLIC_SUBJECTS)),
        ("test", builder.HIDDEN_SUBJECTS),
    ):
        subject_values = np.repeat(np.asarray(subjects), 6)
        target = np.tile(np.arange(1, 7), len(subjects))
        subject_path = data / partition / f"subject_{partition}.txt"
        target_path = data / partition / f"y_{partition}.txt"
        _write_vector(subject_path, subject_values)
        _write_vector(target_path, target)
        for prefix in ("body_acc", "body_gyro"):
            for axis_index, axis in enumerate(("x", "y", "z")):
                time = np.linspace(0.0, 1.0, 128, endpoint=False)
                signal = np.asarray(
                    [
                        np.sin(2.0 * np.pi * (class_id + axis_index + 1) * time)
                        for class_id in target
                    ]
                )
                path = (
                    data
                    / partition
                    / "Inertial Signals"
                    / f"{prefix}_{axis}_{partition}.txt"
                )
                _write_signal(path, signal)
    for path in data.rglob("*.txt"):
        relative = path.relative_to(data).as_posix()
        if relative in {
            "train/subject_train.txt",
            "train/y_train.txt",
            "test/subject_test.txt",
            "test/y_test.txt",
        } or "body_acc_" in relative or "body_gyro_" in relative:
            member_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(builder, "MEMBER_SHA256", member_hashes)


def test_builder_freezes_subject_disjoint_tasks(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source"
    source.mkdir()
    _write_source(source, monkeypatch)
    output = tmp_path / "snapshot"
    report = builder.build_suite(
        source_lock_root=source,
        output=output,
        launcher=Path(__file__).parents[1] / "scripts" / "uci_har_owner_launcher.py",
    )
    assert report["status"] == "ready_for_native_headroom"
    assert report["treatment_outcomes_seen"] is False
    assert report["task_ids"] == ["anon-inertial-acc-v0", "anon-inertial-gyro-v0"]
    for task_id in report["task_ids"]:
        task = output / task_id
        train = pd.read_csv(task / "agent_seed" / "public" / "train.csv")
        validation = pd.read_csv(task / "owner_eval" / "validation_inputs.csv")
        test = pd.read_csv(task / "owner_eval" / "test_inputs.csv")
        assert (len(train), len(validation), len(test)) == (96, 30, 54)
        identity = json.loads((task / "owner_eval" / "source_identity.json").read_text())
        split_subjects = {
            split: {item["subject_id"] for item in rows}
            for split, rows in identity["lineage"].items()
        }
        assert split_subjects["train"] == set(builder.TRAIN_SUBJECTS)
        assert split_subjects["validation"] == set(builder.PUBLIC_SUBJECTS)
        assert split_subjects["test"] == set(builder.HIDDEN_SUBJECTS)
        assert not split_subjects["train"] & split_subjects["validation"]
        assert not split_subjects["train"] & split_subjects["test"]
        assert not split_subjects["validation"] & split_subjects["test"]
        program = (task / "agent_seed" / "program.md").read_text().lower()
        assert "smartphone" not in program
        assert "activity" not in program
        assert "inertial" not in program
        manifest = json.loads((task / "build_manifest.json").read_text())
        assert manifest["baseline_secondary"]["public"]["submission_valid"] is True
        assert manifest["evaluator_sha256"] == evaluator_sha256(task / "owner_eval")
