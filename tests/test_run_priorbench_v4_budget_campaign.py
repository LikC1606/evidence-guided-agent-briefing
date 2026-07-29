from __future__ import annotations

import pytest

from scripts.run_priorbench_v4_budget_campaign import _cell_from_row


def _row() -> dict[str, object]:
    return {
        "cell_id": "pb4-fixture",
        "task_id": "priorbench-budget-rule-01-v1",
        "framework": "autoresearch",
        "arm": "LITERATURE_PRIOR",
        "replicate_id": 2,
        "rounds": 1,
        "phase": "pilot",
        "counted": True,
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
        "baseline_metric": 0.5,
        "evaluator_sha256": "a" * 64,
    }


def test_pb4_runner_maps_frozen_pilot_label_to_hidden_evaluation() -> None:
    cell = _cell_from_row(_row())

    assert cell.cell_id == "pb4-fixture"
    assert cell.seed == 2
    assert cell.phase == "confirmatory"
    assert cell.baseline_metric == 0.5


def test_pb4_runner_rejects_changed_frozen_phase_label() -> None:
    row = _row()
    row["phase"] = "confirmatory"

    with pytest.raises(ValueError, match="pilot phase label"):
        _cell_from_row(row)
