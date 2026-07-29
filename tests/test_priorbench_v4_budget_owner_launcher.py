from __future__ import annotations

from scripts.priorbench_v4_budget_owner_launcher import owner_launcher


def test_pb4_owner_launcher_accepts_only_budget_task_pattern() -> None:
    assert owner_launcher.is_supported_task_id("priorbench-budget-rule-01-v1")
    assert owner_launcher.is_supported_task_id("priorbench-budget-rule-99-v1")
    assert not owner_launcher.is_supported_task_id("priorbench-budget-rule-x-v1")
