from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.build_dream4_predictive_v14_suite import (
    LEGACY_TASK_ID,
    _directional_diagnostic,
    _launcher_for,
    _linear_control,
    _task_contract_for,
)
from scripts.freeze_dream4_predictive_v14_crn import freeze
from scripts.build_dream4_predictive_v14_replication import (
    EXCLUDED_DEVELOPMENT_TASK_ID,
    REPLICATION_TASKS,
)


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def test_linear_control_and_directional_diagnostic_are_deterministic() -> None:
    first_x, first_gold = _linear_control(2402)
    second_x, second_gold = _linear_control(2402)
    assert first_x.shape == (10, 10)
    assert np.array_equal(first_x, second_x)
    assert first_gold.equals(second_gold)

    diagnostic = _directional_diagnostic(first_x, first_gold)
    assert diagnostic["protocol"] == "ridge_vs_extratrees_target_conditional_auprc_v1"
    assert diagnostic["state"] == "false"
    assert diagnostic["nonlinear_auprc_gain"] < 0.05


def test_anonymous_task_templates_bind_task_identity() -> None:
    task_id = "anon-directed-test-v0"
    launcher = _launcher_for(task_id)
    assert f"TASK_ID = {task_id!r}" in launcher
    assert f"TASK_ID = {LEGACY_TASK_ID!r}" not in launcher
    contract = _task_contract_for(task_id)
    assert contract["task_id"] == task_id
    assert contract["round_budget"] == 1
    assert "DREAM4" not in json.dumps(contract)


def test_replication_reserves_networks_four_and_five_for_confirmatory_use() -> None:
    assert REPLICATION_TASKS == (
        ("anon-directed-c-v0", 4, "confirmatory"),
        ("anon-directed-d-v0", 5, "confirmatory"),
    )
    assert EXCLUDED_DEVELOPMENT_TASK_ID == "anon-directed-dev-v0"


def test_dream4_crn_freeze_covers_all_causal_strata(tmp_path: Path) -> None:
    suite = tmp_path / "suite"
    suite.mkdir()
    task_ids = ["anon-directed-dev-v0", "anon-directed-a-v0", "anon-directed-b-v0"]
    manifest = {
        "contract_version": "egab.dream4_predictive_v14_suite.v1",
        "status": "ready_for_crn_freeze",
        "task_ids": task_ids,
        "development_task_id": task_ids[0],
        "confirmatory_task_ids": task_ids[1:],
        "literature_probability_true": 0.923076923077,
        "treatment_outcomes_seen": False,
    }
    _write_json(suite / "SUITE_MANIFEST.json", manifest)
    for task_id in task_ids:
        root = suite / task_id
        root.mkdir()
        _write_json(
            root / "predictive_prior_preview.json",
            {"factors": [{"probability_true": 0.923076923077}]},
        )

    report = freeze(suite_root=suite, output=tmp_path / "crn.json")
    assert report["replicates_per_task"] == 6
    assert report["stratum_quotas_per_task"] == {
        "shared_true": 3,
        "literature_only_true": 2,
        "shared_false": 1,
    }
    for task_id in task_ids:
        counts = Counter(
            row["stratum"] for row in report["rows"] if row["task_id"] == task_id
        )
        assert counts == Counter(report["stratum_quotas_per_task"])
