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

from scripts import build_tep_anomaly_benchmark as builder
from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)
from scripts.trajectory_anomaly_scorer import score_submission


def _write_sources(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root.mkdir(parents=True)
    monkeypatch.setattr(builder, "VARIABLE_COUNT", 4)
    monkeypatch.setattr(builder, "NORMAL_SAMPLE_COUNT", 24)
    monkeypatch.setattr(builder, "TRAJECTORY_SAMPLE_COUNT", 30)
    monkeypatch.setattr(builder, "FAULT_ONSET_INDEX", 10)
    monkeypatch.setattr(builder, "PUBLIC_FAULTS", (2, 8))
    monkeypatch.setattr(builder, "HIDDEN_FAULTS", (4, 5, 6))

    time = np.arange(24, dtype=float)
    normal = np.column_stack(
        [
            np.sin(time / 3.0),
            np.cos(time / 4.0),
            time / 24.0,
            np.sin(time / 3.0) + np.cos(time / 4.0),
        ]
    )
    np.savetxt(root / "d00.dat", normal.T, fmt="%.7g")
    for fault in (*builder.PUBLIC_FAULTS, *builder.HIDDEN_FAULTS):
        case_time = np.arange(30, dtype=float)
        values = np.column_stack(
            [
                np.sin(case_time / 3.0),
                np.cos(case_time / 4.0),
                case_time / 24.0,
                np.sin(case_time / 3.0) + np.cos(case_time / 4.0),
            ]
        )
        values[10:, fault % 4] += 2.0 + fault / 10.0
        np.savetxt(root / f"d{fault:02d}_te.dat", values, fmt="%.7g")
    return root


def _build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "snapshot"
) -> Path:
    sources = _write_sources(tmp_path / f"{name}-sources", monkeypatch)
    output = tmp_path / f"{name}-output"
    builder.build_task(sources, output, verify_source_hashes=False)
    return output


def test_scorer_macro_averages_complete_trajectories(tmp_path: Path) -> None:
    gold = tmp_path / "gold.tsv"
    submission = tmp_path / "submission.tsv"
    pd.DataFrame(
        [
            {"case_id": case, "sample_id": sample, "label": int(sample >= 2)}
            for case in ("case-001", "case-002")
            for sample in range(4)
        ]
    ).to_csv(gold, sep="\t", index=False)
    pd.DataFrame(
        [
            {
                "case_id": case,
                "sample_id": sample,
                "score": float(sample if case == "case-001" else 3 - sample),
            }
            for case in ("case-002", "case-001")
            for sample in range(4)
        ]
    ).to_csv(submission, sep="\t", index=False)

    metrics = score_submission(gold, submission)

    assert metrics["status"] == "ok"
    assert metrics["aggregation"] == "macro_mean_over_trajectories"
    assert metrics["case_count"] == 2
    assert metrics["sample_count"] == 8
    assert metrics["auroc"] == 0.5
    assert [row["auroc"] for row in metrics["per_case"]] == [1.0, 0.0]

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
    assert agent_contract["metric_key"] == "auroc"
    assert controller_contract["benchmark"].startswith("Tennessee Eastman")
    visible_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )
    assert "Tennessee" not in visible_text
    assert "Eastman" not in visible_text
    assert "Braatz" not in visible_text
    assert "http://" not in visible_text and "https://" not in visible_text
    assert not any("gold" in path.name.lower() for path in workspace.rglob("*"))
    assert len(list((workspace / "public" / "cases").glob("*.tsv"))) == 2
    normal = pd.read_csv(workspace / "public" / "normal.tsv", sep="\t")
    assert list(normal) == ["sample_id", "X001", "X002", "X003", "X004"]
    assert (owner / "public" / "gold.tsv").is_file()
    assert (owner / "hidden" / "gold.tsv").is_file()

    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["excluded_faults"] == [1, 3, 9]
    assert list(manifest["public_case_sources"].values()) == [2, 8]
    assert list(manifest["hidden_case_sources"].values()) == [4, 5, 6]
    assert manifest["sample_labels_visible_to_agent"] is False
    assert manifest["fault_onset_index"] == 10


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
        "case_count": 2,
        "sample_count": 60,
        "metric_revealed": False,
    }

    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    for phase, expected_count in (("smoke", 2), ("confirmatory", 3)):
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
        assert math.isfinite(metrics["auprc"])
        assert math.isfinite(metrics["auroc"])

    owner_files = {
        path.relative_to(snapshot / "owner_eval").as_posix()
        for path in (snapshot / "owner_eval").rglob("*")
        if path.is_file()
    }
    assert owner_files == set(manifest["owner_evaluator_sha256"])


def test_owner_method_sandbox_contains_no_gold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = _build(tmp_path, monkeypatch)
    workspace = snapshot / "workspace_seed"
    method = (workspace / "method.py").read_text(encoding="utf-8")
    marker = 'print("sandbox_gold_files", list(Path.cwd().rglob("*gold*")))\n'
    (workspace / "method.py").write_text(
        method.replace("    normal = pd.read_csv", f"    {marker}    normal = pd.read_csv"),
        encoding="utf-8",
    )
    output = tmp_path / "owner-isolation"
    completed = subprocess.run(
        [
            sys.executable,
            str(snapshot / "owner_eval" / "launcher.py"),
            "--task-id",
            builder.TASK_ID,
            "--phase",
            "confirmatory",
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
    assert "sandbox_gold_files []" in (output / "method.stdout.txt").read_text(
        encoding="utf-8"
    )


def test_source_hash_mismatch_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = _write_sources(tmp_path / "sources", monkeypatch)
    expected = hashlib.sha256((sources / "d00.dat").read_bytes()).hexdigest()
    monkeypatch.setattr(builder, "EXPECTED_SOURCE_SHA256", {"d00.dat": expected})
    assert builder._verify_sources(sources) == {"d00.dat": expected}
    (sources / "d00.dat").write_text("0\n", encoding="utf-8")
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
