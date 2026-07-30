from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from scripts.build_uci_physics_prior_block import TASKS, build
from scripts.uci_physics_owner_launcher import evaluator_sha256


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\egab_runs\uci_physics_prior_block_source_20260730")


def test_build_freezes_complete_disjoint_block(tmp_path: Path) -> None:
    output = tmp_path / "block"
    report = build(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "uci_physics_owner_launcher.py",
    )

    assert report["task_ids"] == [spec.task_id for spec in TASKS]
    assert report["headroom_gate"]["minimum_admitted_tasks"] == 2
    assert report["headroom_gate"]["replacement_allowed"] is False
    assert report["hidden_metrics_computed"] is False
    for task_id in report["task_ids"]:
        task = output / task_id
        manifest = json.loads((task / "BUILD_MANIFEST.json").read_text())
        agent = task / "agent_seed"
        owner = task / "owner_eval"
        train = pd.read_csv(agent / "public" / "train.csv")
        endpoint_ids = []
        for phase in ("public", "screen", "hidden"):
            inputs = pd.read_csv(owner / f"{phase}_inputs.csv")
            labels = pd.read_csv(owner / f"{phase}_labels.csv")
            assert "target" not in inputs
            assert list(labels.columns) == ["row_id", "target"]
            endpoint_ids.extend(labels["row_id"].tolist())
        assert set(train["row_id"]).isdisjoint(endpoint_ids)
        assert len(endpoint_ids) == len(set(endpoint_ids))
        assert not any(path.name.endswith("labels.csv") for path in agent.rglob("*"))
        assert manifest["hidden_metrics_computed"] is False
        assert manifest["evaluator_sha256"] == evaluator_sha256(owner)


def test_starter_runs_on_public_and_screen_without_hidden_use(tmp_path: Path) -> None:
    output = tmp_path / "block"
    report = build(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "uci_physics_owner_launcher.py",
    )
    for task_id in report["task_ids"]:
        task = output / task_id
        owner = task / "owner_eval"
        workspace = task / "agent_seed"
        for phase in ("public", "screen"):
            result = tmp_path / f"{task_id}-{phase}"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(owner / "launcher.py"),
                    "--task-id",
                    task_id,
                    "--phase",
                    phase,
                    "--owner-evaluator-root",
                    str(owner),
                    "--workspace",
                    str(workspace),
                    "--output-dir",
                    str(result),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            assert completed.returncode == 0, completed.stderr
            metrics = json.loads((result / "metrics.json").read_text())
            assert metrics["status"] == "ok"
            assert metrics["submission_valid"] is True
            assert metrics["nrmse"] > 0.0
        assert not (tmp_path / f"{task_id}-hidden").exists()
