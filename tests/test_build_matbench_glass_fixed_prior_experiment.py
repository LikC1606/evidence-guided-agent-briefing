from __future__ import annotations

import json
from pathlib import Path

from scripts.analyze_matbench_glass_fixed_prior_hidden import (
    _paired_comparisons as hidden_comparisons,
)
from scripts.analyze_matbench_glass_fixed_prior_public import (
    _paired_comparisons as public_comparisons,
)
from scripts.build_matbench_glass_canary import TASK_ID, build as build_snapshot
from scripts.build_matbench_glass_fixed_prior import build as build_prior
from scripts.build_matbench_glass_fixed_prior_experiment import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_glass_experiment_freezes_fresh_four_by_three_v8_design(
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_glass.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_classification_owner_launcher.py",
        hidden_fold=4,
        public_fold=3,
    )
    prior = tmp_path / "prior"
    build_prior(
        prior,
        snapshot=snapshot,
        metadata=DATA / "matminer_dataset_metadata.json",
        matbench_doc=DATA / "prior_sources" / "matbench_paper.html",
        ward_doc=DATA / "prior_sources" / "ward2016.html",
        ensemble_doc=DATA / "prior_sources" / "ensemble.html",
        linear_doc=DATA / "prior_sources" / "linear_model.html",
    )
    experiment = tmp_path / "experiment"
    audit = build(
        output=experiment,
        prior_root=prior,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-glass-v8",
    )
    execution = json.loads(
        (experiment / "execution_manifest.json").read_text(encoding="utf-8")
    )
    blocks = json.loads(
        (experiment / "PUBLIC_DEVELOPMENT_PLAN.json").read_text(encoding="utf-8")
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

    assert audit["status"] == "ok"
    assert audit["cell_count"] == 12
    assert execution["protocol_id"].endswith("-v8.1")
    assert execution["hidden_fold"] == 4
    assert execution["public_fold"] == 3
    assert execution["public_row_count"] == 1136
    assert execution["hidden_row_count"] == 1136
    assert execution["hidden_evaluation_allowed"] is False
    assert execution["model_sampling_seed"] is None
    assert contract["round_budget"] == 1
    assert contract["metric_direction"] == "increase"
    assert blocks["strictly_sequential"] is True
    assert {(row["arm"], row["replicate_id"]) for row in blocks["rows"]} == {
        (arm, replicate)
        for arm in execution["arms"]
        for replicate in ("1", "2", "3")
    }


def test_glass_analyzers_treat_higher_roc_auc_as_a_literature_win() -> None:
    public_rows: dict[tuple[str, str], dict[str, float]] = {}
    hidden_rows: dict[tuple[str, str], dict[str, float]] = {}
    offsets = {
        "EVIDENCE_ONLY": 0.01,
        "UNIFORM_PRIOR": 0.02,
        "LITERATURE_PRIOR": 0.05,
        "PERMUTED_PRIOR": 0.03,
    }
    for arm, offset in offsets.items():
        for replicate in ("1", "2", "3"):
            public_rows[(arm, replicate)] = {"final_roc_auc": 0.8 + offset}
            hidden_rows[(arm, replicate)] = {"roc_auc": 0.8 + offset}

    for comparisons in (
        public_comparisons(public_rows),
        hidden_comparisons(hidden_rows),
    ):
        assert comparisons["UNIFORM_PRIOR"]["mean_roc_auc_difference"] > 0
        assert comparisons["UNIFORM_PRIOR"]["wins"] == 3
        assert comparisons["UNIFORM_PRIOR"]["losses"] == 0
