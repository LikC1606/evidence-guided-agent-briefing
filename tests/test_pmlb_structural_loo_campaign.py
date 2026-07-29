from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_pmlb_structural_loo_campaign import (
    analyze,
    exact_one_sided_sign_flip_p_value,
)
from scripts.freeze_pmlb_structural_loo_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
    build_blueprint,
)
from scripts.run_pmlb_structural_loo_campaign import LEDGER_CONTRACT


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_blueprint_covers_every_task_arm_and_replicate() -> None:
    suite = {
        "tasks": [
            {"task_id": "task-a", "target_source_group": "group-a"},
            {"task_id": "task-b", "target_source_group": "group-b"},
        ]
    }

    rows = build_blueprint(suite)

    assert len(rows) == 8
    assert len({row["cell_id"] for row in rows}) == 8
    assert [row["execution_order"] for row in rows] == list(range(1, 9))
    assert {(row["task_id"], row["arm"], row["replicate_id"]) for row in rows} == {
        (task, arm, replicate)
        for task in ("task-a", "task-b")
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
        for replicate in (1, 2)
    }


def test_exact_sign_flip_uses_all_source_group_assignments() -> None:
    assert exact_one_sided_sign_flip_p_value([1.0] * 7) == pytest.approx(1 / 128)
    assert exact_one_sided_sign_flip_p_value([0.0] * 7) == 1.0
    assert exact_one_sided_sign_flip_p_value([1.0, -1.0]) == 0.75


def test_analysis_aggregates_replicates_tasks_then_source_groups(
    tmp_path: Path,
) -> None:
    group_sizes = (5, 3, 1, 1, 1, 1, 1)
    tasks = []
    for group_index, size in enumerate(group_sizes, start=1):
        for task_index in range(1, size + 1):
            tasks.append(
                {
                    "task_id": f"task-{group_index:02d}-{task_index:02d}",
                    "target_source_group": f"group-{group_index:02d}",
                }
            )
    blueprint = build_blueprint({"tasks": tasks})
    cells = [
        {
            **row,
            "baseline_metric": 0.5,
            "evaluator_sha256": "a" * 64,
        }
        for row in blueprint
    ]
    campaign = {
        "contract_version": CAMPAIGN_CONTRACT,
        "arms": ["UNIFORM_PRIOR", "LITERATURE_PRIOR"],
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "success_gate": {
            "minimum_mean_roc_auc_delta": 0.01,
            "maximum_one_sided_p_value": 0.05,
            "minimum_positive_source_group_count": 4,
        },
        "cells": cells,
    }
    campaign_path = tmp_path / "campaign.json"
    _write(campaign_path, campaign)
    plan = {
        "contract_version": ANALYSIS_PLAN_CONTRACT,
        "campaign_sha256": _sha256(campaign_path),
    }
    plan_path = tmp_path / "analysis-plan.json"
    _write(plan_path, plan)
    observed = []
    for row in cells:
        metric = 0.72 if row["arm"] == "LITERATURE_PRIOR" else 0.70
        observed.append(
            {
                "cell_id": row["cell_id"],
                "validation": {"status": "valid", "metric_value": metric},
            }
        )
    ledger = {
        "contract_version": LEDGER_CONTRACT,
        "status": "terminal",
        "campaign_sha256": _sha256(campaign_path),
        "cells": observed,
    }
    ledger_path = tmp_path / "run" / "ledger.json"
    _write(ledger_path, ledger)

    report = analyze(
        campaign_path=campaign_path,
        analysis_plan_path=plan_path,
        ledger_path=ledger_path,
        output=tmp_path / "analysis",
    )

    assert report["decision"] == "pass"
    assert report["source_group_weighted_mean_delta"] == pytest.approx(0.02)
    assert report["task_level_mean_delta_secondary"] == pytest.approx(0.02)
    assert report["one_sided_exact_sign_flip_p_value"] == pytest.approx(1 / 128)
    assert report["positive_source_group_count"] == 7
    assert [row["task_count"] for row in report["source_groups"]] == list(group_sizes)
