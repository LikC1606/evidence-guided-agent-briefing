from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_steels_canary import build as build_snapshot
from scripts.build_matbench_steels_fixed_prior import build as build_prior
from scripts.build_matbench_steels_fixed_prior_experiment import (
    PUBLIC_PROMOTION_THRESHOLD_MPA,
    build as build_experiment,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_matbench_prior_and_experiment_freeze_are_actionable(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_steels.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
        hidden_fold=2,
        public_fold=3,
    )
    prior_root = tmp_path / "prior"
    prior = build_prior(
        prior_root,
        snapshot=snapshot,
        metadata=DATA / "matminer_dataset_metadata.json",
        ensemble_doc=DATA / "prior_sources" / "ensemble.html",
        linear_doc=DATA / "prior_sources" / "linear_model.html",
        feature_doc=DATA / "prior_sources" / "feature_extraction.html",
    )

    assert prior["prior_actionability"]["status"] == "ready"
    assert prior["prior_actionability"]["crosses_neutral"] is True
    assert prior["arm_audit"]["identical_factor_text"] is True
    task_facts = (
        prior_root / "package" / "sources" / "S000" / "task_facts.md"
    ).read_text(encoding="utf-8")
    evidence = json.loads(
        (prior_root / "package" / "evidence.json").read_text(encoding="utf-8")
    )
    assert "training rows: 188" in task_facts
    assert "training rows: 186" not in task_facts
    assert evidence["evidence"][0]["quote"].startswith("training rows: 188\n")

    experiment = tmp_path / "experiment"
    audit = build_experiment(
        output=experiment,
        prior_root=prior_root,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-matbench-steels",
        protocol_id="egab-matbench-steels-f2h-f3p-fixed-prior-terra-v7",
    )
    contract = json.loads(
        (
            experiment
            / "tasks"
            / "matbench-steels-regression-v0"
            / "workspace_seed"
            / "task_contract.json"
        ).read_text(encoding="utf-8")
    )
    program = (
        experiment
        / "tasks"
        / "matbench-steels-regression-v0"
        / "workspace_seed"
        / "program.md"
    ).read_text(encoding="utf-8")

    assert audit["status"] == "ok"
    assert audit["protocol_id"] == "egab-matbench-steels-f2h-f3p-fixed-prior-terra-v7"
    assert audit["hidden_fold"] == 2
    assert audit["public_fold"] == 3
    assert contract["public_promotion_threshold"] == PUBLIC_PROMOTION_THRESHOLD_MPA
    assert contract["round_budget"] == 1
    assert "exactly one Agent research round" in program
    assert "You have two research rounds" not in program
