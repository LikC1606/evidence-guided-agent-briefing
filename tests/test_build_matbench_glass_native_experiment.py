from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_glass_canary import build as build_snapshot
from scripts.build_matbench_glass_native_experiment import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_glass_native_experiment_freezes_v8_contract(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_glass.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_classification_owner_launcher.py",
    )
    experiment = tmp_path / "experiment"
    audit = build(
        output=experiment,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-glass-native-v8",
    )
    execution = json.loads(
        (experiment / "execution_manifest.json").read_text(encoding="utf-8")
    )
    contract = json.loads(
        (
            experiment
            / "tasks"
            / audit["task_id"]
            / "workspace_seed"
            / "task_contract.json"
        ).read_text(encoding="utf-8")
    )

    assert audit["status"] == "ok"
    assert audit["protocol_id"].endswith("-v8")
    assert execution["arms"] == ["NATIVE"]
    assert execution["formal_rounds"] == 2
    assert execution["controller_public_validation"] is True
    assert contract["metric_key"] == "roc_auc"
    assert contract["metric_direction"] == "increase"
    assert contract["public_promotion_threshold"] == 0.01
