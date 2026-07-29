from __future__ import annotations

import json
from pathlib import Path

from scripts.finalize_pmlb_predictive_v14_headroom import finalize


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _screen(root: Path, task_id: str, *, baseline: float, final: float) -> None:
    _write(
        root / "SCREEN_CONTRACT.json",
        {
            "task_id": task_id,
            "arm": "NATIVE",
            "rounds": 1,
            "hidden_evaluation_allowed": False,
            "baseline_public_metric": baseline,
            "saturation_threshold": 0.97,
        },
    )
    cell = root / "campaigns" / "development" / f"cell-{task_id}"
    _write(
        cell / "cell_status.json",
        {
            "status": "complete",
            "task_id": task_id,
            "completed_rounds": [1],
            "counted": False,
        },
    )
    _write(
        cell / "rounds" / "round_001" / "agent_report.json",
        {
            "public_selection": {
                "candidate_valid": True,
                "final_metric": final,
                "candidate_edit_sha256": {"method.py": "a" * 64},
            },
            "tool_audit": {"status": "ok"},
        },
    )
    _write(
        cell / "rounds" / "round_001" / "scientific_hypothesis.json",
        {"hypothesis_id": "H1", "statement": "A frozen Native hypothesis."},
    )


def test_headroom_gate_rejects_entire_block_when_one_task_saturates(
    tmp_path: Path,
) -> None:
    suite = tmp_path / "suite"
    task_ids = ["task-a", "task-b"]
    _write(
        suite / "SUITE_MANIFEST.json",
        {
            "task_ids": task_ids,
            "treatment_arms_generated": False,
            "treatment_outcomes_seen": False,
        },
    )
    _write(suite / "PUBLIC_V14_CRN_PROTOCOL.json", {"status": "frozen"})
    screens = {task_id: tmp_path / task_id for task_id in task_ids}
    _screen(screens["task-a"], "task-a", baseline=0.6, final=1.0)
    _screen(screens["task-b"], "task-b", baseline=0.5, final=0.8)

    report = finalize(
        suite_root=suite,
        screen_roots=screens,
        output=tmp_path / "decision.json",
    )

    assert report["status"] == "rejected"
    assert report["treatment_generation_allowed"] is False
    assert report["all_tasks_below_formal_saturation"] is False
    assert report["failure_layer"] == "benchmark_selection"
    assert report["hidden_metrics_used"] is False


def test_headroom_gate_can_admit_before_prior_and_crn_are_built(tmp_path: Path) -> None:
    suite = tmp_path / "suite"
    task_ids = ["task-a", "task-b"]
    _write(
        suite / "SUITE_MANIFEST.json",
        {
            "task_ids": task_ids,
            "treatment_arms_generated": False,
            "treatment_outcomes_seen": False,
        },
    )
    screens = {task_id: tmp_path / task_id for task_id in task_ids}
    _screen(screens["task-a"], "task-a", baseline=0.6, final=0.7)
    _screen(screens["task-b"], "task-b", baseline=0.5, final=0.8)

    report = finalize(
        suite_root=suite,
        screen_roots=screens,
        output=tmp_path / "decision.json",
    )

    assert report["status"] == "admitted"
    assert report["treatment_generation_allowed"] is True
    assert report["source_crn_protocol_sha256"] is None
    assert report["crn_frozen_before_headroom"] is False
    assert report["next_action"] == "compile_source_prior_then_freeze_crn"
