from __future__ import annotations

from scripts.freeze_priorbench_v4_budget_campaign import (
    REPLICATES,
    build_cell_blueprint,
)
from scripts.generate_predictive_prior_arms import MAIN_ARMS


def test_pb4_blueprint_is_complete_and_deterministic() -> None:
    task_ids = [f"task-{index}" for index in range(4)]
    first = build_cell_blueprint(task_ids)
    second = build_cell_blueprint(task_ids)

    assert first == second
    assert len(first) == len(task_ids) * len(MAIN_ARMS) * REPLICATES == 32
    assert [row["execution_order"] for row in first] == list(range(1, 33))
    assert len({row["cell_id"] for row in first}) == 32
