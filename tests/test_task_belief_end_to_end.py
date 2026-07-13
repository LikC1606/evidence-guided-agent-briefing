from __future__ import annotations

from pathlib import Path

from scripts.replay_task_belief_fixture import replay_task_belief_fixture


FIXTURE = Path(__file__).parent / "fixtures" / "task_belief"


def test_replay_compiles_mounts_runs_updates_and_analyzes(tmp_path: Path) -> None:
    result = replay_task_belief_fixture(FIXTURE, tmp_path / "replay")
    assert result["claims"] == 5
    assert result["arms"] == 4
    assert result["dynamic_rounds"] == 2
    assert result["analysis_contract"] == "egab.task_belief_analysis.v1"
    assert result["model_invocations"] == 0
    assert result["claim_audit_status"] == "ok"
    assert result["belief_update_statuses"] == ["updated", "updated"]
    assert result["quality_guard_bound_rounds"] == 2
    assert result["outcome_scores"][0] > 0
    assert result["outcome_scores"][1] < 0
