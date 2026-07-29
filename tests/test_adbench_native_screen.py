from __future__ import annotations

import json
from pathlib import Path

from scripts.run_adbench_native_screen import prepare_native_screen


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_prepare_native_screen_is_public_only_and_has_no_prior(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    seed = snapshot / "agent_seed"
    seed.mkdir(parents=True)
    (seed / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    (seed / "program.md").write_text("# task\n", encoding="utf-8")
    _write_json(
        seed / "task_contract.json",
        {"task_id": "fault", "round_budget": 7},
    )
    _write_json(
        snapshot / "build_manifest.json",
        {
            "task_id": "fault",
            "baseline_metric": {"public": 0.61, "hidden": 0.65},
            "evaluator_sha256": "a" * 64,
            "minimum_native_improvement": 0.02,
            "native_ceiling_threshold": 0.95,
        },
    )

    output = tmp_path / "native"
    screen = prepare_native_screen(
        output=output,
        snapshot=snapshot,
        task_id="fault",
        protocol_id="fault-native-v1",
    )

    arm = json.loads(
        (output / "arms" / "fault" / "NATIVE" / "arm_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    contract = json.loads(
        (output / "tasks" / "fault" / "workspace_seed" / "task_contract.json").read_text(
            encoding="utf-8"
        )
    )
    assert screen["hidden_evaluation_allowed"] is False
    assert screen["rounds"] == 1
    assert screen["attempt"] == 1
    assert screen["metric_key"] == "average_precision"
    assert screen["metric_direction"] == "increase"
    assert screen["baseline_public_metric"] == 0.61
    assert screen["saturation_threshold"] == 0.95
    assert screen["evaluator_sha256"] == "a" * 64
    assert arm["evidence_enabled"] is False
    assert arm["prior_enabled"] is False
    assert arm["files"] == []
    assert arm["proposal_space"] == "open"
    assert arm["online_prior_update"] is False
    assert contract["round_budget"] == 1
