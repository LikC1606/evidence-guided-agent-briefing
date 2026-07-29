#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.datasets import dump_svmlight_file

from scripts import build_gas_drift_benchmark as builder
from scripts.multidomain_classification_scorer import score_submission
from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


def _write_sources(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root.mkdir(parents=True)
    monkeypatch.setattr(builder, "FEATURE_COUNT", 8)
    for batch in range(1, 11):
        labels = np.repeat(np.arange(1, 7), 3)
        time = np.arange(len(labels), dtype=float)
        values = np.column_stack(
            [
                labels + batch / 20.0,
                np.sin(time / 3.0) + labels / 5.0,
                np.cos(time / 4.0) + batch / 30.0,
                labels * (1.0 + batch / 100.0),
                time / 20.0,
                np.sin(labels + batch),
                np.cos(labels - batch),
                labels + np.sin(time),
            ]
        )
        dump_svmlight_file(
            values,
            labels,
            str(root / f"batch{batch}.dat"),
            zero_based=False,
        )
    return root


def _build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "snapshot"
) -> Path:
    sources = _write_sources(tmp_path / f"{name}-sources", monkeypatch)
    output = tmp_path / f"{name}-output"
    builder.build_task(sources, output, verify_source_hashes=False)
    return output


def test_scorer_macro_averages_complete_domains(tmp_path: Path) -> None:
    gold = tmp_path / "gold.tsv"
    submission = tmp_path / "submission.tsv"
    pd.DataFrame(
        [
            {"case_id": case, "sample_id": sample, "label": sample + 1}
            for case in ("case-001", "case-002")
            for sample in range(6)
        ]
    ).to_csv(gold, sep="\t", index=False)
    pd.DataFrame(
        [
            {
                "case_id": case,
                "sample_id": sample,
                "prediction": (
                    sample + 1 if case == "case-001" else ((sample + 1) % 6) + 1
                ),
            }
            for case in ("case-002", "case-001")
            for sample in range(6)
        ]
    ).to_csv(submission, sep="\t", index=False)

    metrics = score_submission(gold, submission)

    assert metrics["status"] == "ok"
    assert metrics["aggregation"] == "macro_mean_over_domains"
    assert metrics["case_count"] == 2
    assert metrics["sample_count"] == 12
    assert metrics["balanced_accuracy"] == 0.5
    assert metrics["macro_f1"] == 0.5
    assert metrics["accuracy"] == 0.5

    duplicate = pd.read_csv(submission, sep="\t")
    duplicate.iloc[1] = duplicate.iloc[0]
    duplicate.to_csv(submission, sep="\t", index=False)
    with pytest.raises(ValueError, match="unique"):
        score_submission(gold, submission)


def test_builder_separates_agent_and_owner_views(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = _build(tmp_path, monkeypatch)
    workspace = snapshot / "workspace_seed"
    owner = snapshot / "owner_eval"
    agent_contract = json.loads(
        (workspace / "task_contract.json").read_text(encoding="utf-8")
    )
    controller_contract = json.loads(
        (snapshot / "prior_task_contract.json").read_text(encoding="utf-8")
    )

    assert validate_task_contract(agent_contract) == []
    assert validate_prior_compiler_task_contract(controller_contract) == []
    assert agent_contract["task_id"] == builder.TASK_ID
    assert agent_contract["metric_key"] == "balanced_accuracy"
    assert controller_contract["benchmark"].startswith("UCI Gas Sensor")
    visible_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )
    for forbidden in ("Gas Sensor", "UCI", "chemical", "https://", "http://"):
        assert forbidden not in visible_text
    assert not any("gold" in path.name.lower() for path in workspace.rglob("*"))
    assert len(list((workspace / "public" / "cases").glob("*.tsv"))) == 1
    train = pd.read_csv(workspace / "public" / "train.tsv", sep="\t")
    assert list(train) == [
        "sample_id",
        "X001",
        "X002",
        "X003",
        "X004",
        "X005",
        "X006",
        "X007",
        "X008",
        "label",
    ]
    assert set(train["label"]) == set(range(1, 7))
    assert (owner / "public" / "gold.tsv").is_file()
    assert (owner / "hidden" / "gold.tsv").is_file()

    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["scout_batches"] == [2]
    assert manifest["reserved_incomplete_class_batches"] == [3, 4, 5]
    assert list(manifest["public_case_sources"].values()) == [6]
    assert list(manifest["hidden_case_sources"].values()) == [7, 8, 9, 10]
    assert manifest["evaluation_labels_visible_to_agent"] is False
    assert manifest["feature_semantics_visible_to_agent"] is False


def test_public_format_check_and_owner_evaluation_are_runnable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = _build(tmp_path, monkeypatch)
    workspace = snapshot / "workspace_seed"
    validation = subprocess.run(
        [sys.executable, "validate_public.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert validation.returncode == 0, validation.stderr
    validation_status = json.loads(
        (workspace / "public_validation_status.json").read_text(encoding="utf-8")
    )
    assert validation_status == {
        "status": "format_ok",
        "case_count": 1,
        "sample_count": 18,
        "metric_revealed": False,
    }

    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    for phase, expected_count in (("smoke", 1), ("confirmatory", 4)):
        output = tmp_path / f"owner-{phase}"
        completed = subprocess.run(
            [
                sys.executable,
                str(snapshot / "owner_eval" / "launcher.py"),
                "--task-id",
                builder.TASK_ID,
                "--phase",
                phase,
                "--experiment-root",
                str(tmp_path),
                "--owner-evaluator-root",
                str(snapshot / "owner_eval"),
                "--workspace",
                str(workspace),
                "--output-dir",
                str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        metrics = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
        assert metrics["status"] == "ok"
        assert metrics["case_count"] == expected_count
        assert metrics["evaluator_sha256"] == manifest["evaluator_code_sha256"]
        assert math.isfinite(metrics["balanced_accuracy"])
        assert math.isfinite(metrics["macro_f1"])

    owner_files = {
        path.relative_to(snapshot / "owner_eval").as_posix()
        for path in (snapshot / "owner_eval").rglob("*")
        if path.is_file()
    }
    assert owner_files == set(manifest["owner_evaluator_sha256"])


def test_source_hash_mismatch_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = _write_sources(tmp_path / "sources", monkeypatch)
    expected = hashlib.sha256((sources / "batch1.dat").read_bytes()).hexdigest()
    monkeypatch.setattr(builder, "EXPECTED_SOURCE_SHA256", {"batch1.dat": expected})
    assert builder._verify_sources(sources) == {"batch1.dat": expected}
    (sources / "batch1.dat").write_text("0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="source hash mismatch"):
        builder._verify_sources(sources)


def test_build_is_deterministic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _build(tmp_path, monkeypatch, "first")
    first_manifest = json.loads(
        (first / "build_manifest.json").read_text(encoding="utf-8")
    )
    second = _build(tmp_path, monkeypatch, "second")
    second_manifest = json.loads(
        (second / "build_manifest.json").read_text(encoding="utf-8")
    )
    assert first_manifest["workspace_seed_sha256"] == second_manifest[
        "workspace_seed_sha256"
    ]
    assert first_manifest["owner_evaluator_sha256"] == second_manifest[
        "owner_evaluator_sha256"
    ]


def test_builder_refuses_to_replace_existing_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = _write_sources(tmp_path / "sources", monkeypatch)
    output = tmp_path / "existing"
    output.mkdir()
    with pytest.raises(FileExistsError, match="already exists"):
        builder.build_task(sources, output, verify_source_hashes=False)
