from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts import build_dream4_multifactorial_benchmark as builder
from scripts.directed_network_scorer import score_submission
from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


def _write_sources(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    expression_root = root / "expression"
    gold_root = root / "gold"
    gold_root.mkdir(parents=True)
    monkeypatch.setattr(builder, "NODE_COUNT", 4)
    monkeypatch.setattr(builder, "SAMPLE_COUNT", 8)
    for network in range(1, 6):
        case = expression_root / f"insilico_size100_{network}_multifactorial"
        case.mkdir(parents=True)
        rows = []
        for sample in range(8):
            value = float(sample + network)
            rows.append(
                {
                    "G1": value,
                    "G2": value * value + network,
                    "G3": float((sample + network) % 3),
                    "G4": float((-1) ** sample * (sample + 1)),
                }
            )
        pd.DataFrame(rows).to_csv(
            case / "multifactorial.tsv", sep="\t", index=False
        )
        edges = []
        for source in range(1, 5):
            for target in range(1, 5):
                if source == target:
                    continue
                edges.append(
                    [
                        f"G{source}",
                        f"G{target}",
                        int(target == (source % 4) + 1),
                    ]
                )
        pd.DataFrame(edges).to_csv(
            gold_root
            / f"DREAM4_GoldStandard_InSilico_Size100_multifactorial_{network}.tsv",
            sep="\t",
            header=False,
            index=False,
        )
    return expression_root, gold_root


def _build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "snapshot"
) -> Path:
    expression_root, gold_root = _write_sources(tmp_path / name, monkeypatch)
    output = tmp_path / f"{name}-output"
    builder.build_task(
        expression_root,
        gold_root,
        output,
        verify_source_hashes=False,
    )
    return output


def test_scorer_requires_complete_unique_directed_edges(tmp_path: Path) -> None:
    gold = tmp_path / "gold.tsv"
    submission = tmp_path / "submission.tsv"
    rows = [
        {"source": "X001", "target": "X002", "label": 1},
        {"source": "X002", "target": "X001", "label": 0},
    ]
    pd.DataFrame(rows).to_csv(gold, sep="\t", index=False)
    pd.DataFrame(
        [
            {"source": "X002", "target": "X001", "score": 0.1},
            {"source": "X001", "target": "X002", "score": 0.9},
        ]
    ).to_csv(submission, sep="\t", index=False)

    metrics = score_submission(gold, submission)

    assert metrics["status"] == "ok"
    assert metrics["auprc"] == 1.0
    assert metrics["auroc"] == 1.0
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
    assert agent_contract["metric_key"] == "auprc"
    assert controller_contract["benchmark"].startswith("DREAM4")
    visible_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )
    assert "DREAM4" not in visible_text
    assert "GeneNetWeaver" not in visible_text
    assert "http://" not in visible_text and "https://" not in visible_text
    assert "G1\t" not in visible_text
    assert not any("gold" in path.name.lower() for path in workspace.rglob("*"))
    assert list(pd.read_csv(workspace / "public" / "expression.tsv", sep="\t")) == [
        "X001",
        "X002",
        "X003",
        "X004",
    ]
    assert (owner / "public" / "gold.tsv").is_file()
    assert len(list((owner / "hidden").glob("case-*"))) == 3
    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["excluded_network"] == 1
    assert manifest["public_network"] == 2
    assert manifest["hidden_networks"] == [3, 4, 5]
    assert manifest["gold_labels_visible_to_agent"] is False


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
        "edge_count": 12,
        "metric_revealed": False,
    }

    manifest = json.loads(
        (snapshot / "build_manifest.json").read_text(encoding="utf-8")
    )
    for phase, expected_count in (("smoke", 1), ("confirmatory", 3)):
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


def test_build_is_deterministic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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
