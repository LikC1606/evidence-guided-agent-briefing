from __future__ import annotations

from scripts.freeze_priorbench_v3_c0_campaign import build_cell_blueprint
from scripts.generate_predictive_prior_arms import MAIN_ARMS


def test_priorbench_c0_blueprint_is_complete_and_deterministic() -> None:
    task_ids = ["priorbench-c0-rule-01-v1", "priorbench-c0-rule-02-v1"]

    first = build_cell_blueprint(task_ids)
    second = build_cell_blueprint(list(reversed(task_ids)))

    assert first == second
    assert len(first) == 2 * len(MAIN_ARMS) * 3
    assert [row["execution_order"] for row in first] == list(range(1, 25))
    assert len({row["cell_id"] for row in first}) == 24
    assert {row["arm"] for row in first} == set(MAIN_ARMS)
    assert {row["framework"] for row in first} == {"autoresearch"}
