from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from scripts.build_matbench_steels_canary import TASK_ID, build
from scripts.matbench_steels_owner_launcher import audit_candidate_source, evaluator_sha256


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\datasets\matbench\matbench_steels.json.gz")
SPLITS = Path(r"D:\My work\datasets\matbench\matbench_v0.1_validation.json")


def _build(tmp_path: Path) -> Path:
    output = tmp_path / "snapshot"
    build(
        source=SOURCE,
        split_source=SPLITS,
        output=output,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
    )
    return output


def test_build_uses_disjoint_official_matbench_folds(tmp_path: Path) -> None:
    output = _build(tmp_path)
    manifest = json.loads((output / "build_manifest.json").read_text(encoding="utf-8"))
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    train = pd.read_csv(output / "agent_seed" / "public" / "train.csv")
    validation = pd.read_csv(output / "owner_eval" / "validation_labels.csv")
    test = pd.read_csv(output / "owner_eval" / "test_labels.csv")

    assert contract["split_counts"] == {"train": 186, "validation": 63, "test": 63}
    assert contract["agent_context_files"] == ["public/train.csv"]
    assert set(train["row_id"]).isdisjoint(validation["row_id"])
    assert set(train["row_id"]).isdisjoint(test["row_id"])
    assert set(validation["row_id"]).isdisjoint(test["row_id"])
    assert manifest["baseline_metric"]["public"] > 0.0
    assert manifest["baseline_metric"]["hidden"] > 0.0
    assert manifest["evaluator_sha256"] == evaluator_sha256(output / "owner_eval")


def test_starter_is_auditable_and_runs_through_owner(tmp_path: Path) -> None:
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
    assert metrics["mae"] > 0.0


def test_build_supports_a_distinct_official_fold_pair(tmp_path: Path) -> None:
    output = tmp_path / "fold-2-hidden-fold-3-public"
    build(
        source=SOURCE,
        split_source=SPLITS,
        output=output,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
        hidden_fold=2,
        public_fold=3,
    )
    manifest = json.loads((output / "build_manifest.json").read_text(encoding="utf-8"))
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    program = (output / "agent_seed" / "program.md").read_text(encoding="utf-8")

    assert contract["split_counts"] == {"train": 188, "validation": 62, "test": 62}
    assert contract["hidden_fold"] == 2
    assert contract["public_fold"] == 3
    assert manifest["hidden_fold"] == 2
    assert manifest["public_fold"] == 3
    assert manifest["training_folds"] == [0, 1, 4]
    assert "hidden endpoint is official Matbench fold 2" in program
    assert "official fold 3" in program
    assert "You have two research rounds" not in program
