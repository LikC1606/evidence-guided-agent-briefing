from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_expt_gap_canary import TASK_ID, build as build_snapshot
from scripts.build_matbench_expt_gap_fixed_prior import build as build_prior
from scripts.build_matbench_expt_gap_fixed_prior_experiment import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_expt_gap_experiment_freezes_four_by_three_v7_design(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_expt_gap.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
    )
    prior = tmp_path / "prior"
    build_prior(
        prior,
        snapshot=snapshot,
        metadata=DATA / "matminer_dataset_metadata.json",
        ensemble_doc=DATA / "prior_sources" / "ensemble.html",
        linear_doc=DATA / "prior_sources" / "linear_model.html",
        feature_doc=DATA / "prior_sources" / "feature_extraction.html",
    )
    experiment = tmp_path / "experiment"
    audit = build(
        output=experiment,
        prior_root=prior,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-expt-gap-v7",
    )
    execution = json.loads(
        (experiment / "execution_manifest.json").read_text(encoding="utf-8")
    )
    blocks = json.loads(
        (experiment / "PUBLIC_DEVELOPMENT_PLAN.json").read_text(encoding="utf-8")
    )
    contract = json.loads(
        (experiment / "tasks" / TASK_ID / "workspace_seed" / "task_contract.json").read_text(encoding="utf-8")
    )

    assert audit["status"] == "ok"
    assert audit["cell_count"] == 12
    assert execution["protocol_id"].endswith("-v8")
    assert execution["hidden_evaluation_allowed"] is False
    assert execution["model_sampling_seed"] is None
    assert execution["public_row_count"] == 921
    assert contract["round_budget"] == 1
    assert blocks["strictly_sequential"] is True
    assert len(blocks["rows"]) == 12
    assert {(row["arm"], row["replicate_id"]) for row in blocks["rows"]} == {
        (arm, replicate)
        for arm in execution["arms"]
        for replicate in ("1", "2", "3")
    }
