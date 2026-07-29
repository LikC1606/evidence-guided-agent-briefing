from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_expt_gap_canary import TASK_ID, build as build_snapshot
from scripts.build_matbench_expt_gap_native_experiment import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_native_experiment_freezes_v7_two_round_contract(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_expt_gap.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
    )
    experiment = tmp_path / "experiment"
    audit = build(
        output=experiment,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-expt-gap-native-v7",
    )
    execution = json.loads(
        (experiment / "execution_manifest.json").read_text(encoding="utf-8")
    )
    contract = json.loads(
        (
            experiment
            / "tasks"
            / TASK_ID
            / "workspace_seed"
            / "task_contract.json"
        ).read_text(encoding="utf-8")
    )
    arm = json.loads(
        (experiment / "arms" / TASK_ID / "NATIVE" / "arm_manifest.json").read_text(
            encoding="utf-8"
        )
    )

    assert audit["status"] == "ok"
    assert audit["round_budget"] == 2
    assert execution["protocol_id"].endswith("-v7")
    assert execution["formal_phase"] == "confirmatory"
    assert execution["model_sampling_seed"] is None
    assert contract["round_budget"] == 2
    assert arm["arm"] == "NATIVE"
    assert arm["proposal_space"] == "open"
    assert arm["prior_enabled"] is False
