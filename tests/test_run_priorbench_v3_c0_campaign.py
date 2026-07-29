from __future__ import annotations

from scripts.run_priorbench_v3_c0_campaign import _cell_from_row


def test_priorbench_c0_runner_preserves_frozen_cell_identity() -> None:
    row = {
        "cell_id": "pb3-fixture",
        "task_id": "priorbench-c0-rule-01-v1",
        "framework": "autoresearch",
        "arm": "LITERATURE_PRIOR",
        "replicate_id": 2,
        "rounds": 1,
        "phase": "confirmatory",
        "counted": True,
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
        "baseline_metric": 0.5,
        "evaluator_sha256": "a" * 64,
    }

    cell = _cell_from_row(row)

    assert cell.cell_id == row["cell_id"]
    assert cell.seed == row["replicate_id"]
    assert cell.counted is True
    assert cell.baseline_metric == 0.5
