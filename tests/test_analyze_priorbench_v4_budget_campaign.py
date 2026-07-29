from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_priorbench_v4_budget_campaign import analyze, freeze_plan
from scripts.generate_predictive_prior_arms import MAIN_ARMS


def _write(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_pb4_analysis_uses_equal_weight_task_differences(tmp_path: Path) -> None:
    cells: list[dict[str, object]] = []
    order = 0
    values = {
        "NATIVE": 0.55,
        "EVIDENCE_ONLY": 0.56,
        "UNIFORM_PRIOR": 0.56,
        "LITERATURE_PRIOR": 0.58,
    }
    for task_index in range(1, 5):
        for arm in MAIN_ARMS:
            for replicate in (1, 2):
                order += 1
                cells.append(
                    {
                        "execution_order": order,
                        "cell_id": f"cell-{task_index}-{arm}-{replicate}",
                        "task_id": f"task-{task_index}",
                        "arm": arm,
                        "replicate_id": replicate,
                        "baseline_metric": 0.5,
                    }
                )
    campaign = {
        "contract_version": "egab.priorbench_v4_budget_campaign.v1",
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": 2,
        "cell_count": 32,
        "pilot_gate": {
            "literature_minus_uniform_mean_positive": True,
            "literature_minus_native_mean_positive": True,
            "positive_task_count_for_literature_minus_uniform": 3,
            "literature_invalid_rate_minus_uniform_at_most": 0.15,
        },
        "cells": cells,
    }
    campaign_path = tmp_path / "campaign.json"
    plan_path = tmp_path / "plan.json"
    run_root = tmp_path / "run"
    _write(campaign_path, campaign)
    freeze_plan(campaign_path=campaign_path, output=plan_path)
    ledger_cells = []
    for row in cells:
        cell_id = str(row["cell_id"])
        ledger_cells.append(
            {"cell_id": cell_id, "status": {"status": "complete"}}
        )
        digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
        _write(
            run_root
            / "cells"
            / f"cell-{digest}"
            / "rounds"
            / "round_001"
            / "evaluation.json",
            {
                "metric_value": values[str(row["arm"])],
                "metrics": {"raw_candidate_invalid": False},
            },
        )
    _write(
        run_root / "PRIORBENCH_V4_BUDGET_RUN_LEDGER.json",
        {"cells": ledger_cells},
    )

    report = analyze(
        campaign_path=campaign_path,
        plan_path=plan_path,
        run_root=run_root,
    )

    assert report["literature_minus_uniform"] == pytest.approx(0.02)
    assert report["literature_minus_native"] == pytest.approx(0.03)
    assert report["positive_task_count_literature_minus_uniform"] == 4
    assert report["pilot_gate_passed"] is True
    assert report["infrastructure_failure_count"] == 0
