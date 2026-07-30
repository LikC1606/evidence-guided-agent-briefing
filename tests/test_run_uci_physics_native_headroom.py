from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_uci_physics_native_headroom import (
    ALL_TASK_IDS,
    CONCRETE_TASK_ID,
    DECISION_NAME,
    ENERGY_TASK_ID,
    TASK_RESULT_DIRECTORY,
    YACHT_TASK_ID,
    _owner_evaluate,
    finalize,
    main,
    task_gate_result,
)


def test_task_gate_requires_both_improvements_and_unsaturated_screen() -> None:
    passed = task_gate_result(
        task_id=CONCRETE_TASK_ID,
        baseline_public=0.35,
        baseline_screen=0.29,
        final_public=0.32,
        final_screen=0.26,
    )
    assert passed["decision"] == "pass_to_prior_construction"
    assert passed["public_gate_passed"] is True
    assert passed["screen_improvement_gate_passed"] is True
    assert passed["screen_unsaturated"] is True

    saturated = task_gate_result(
        task_id=CONCRETE_TASK_ID,
        baseline_public=0.35,
        baseline_screen=0.29,
        final_public=0.20,
        final_screen=0.10,
    )
    assert saturated["decision"] == "reject_task"
    assert saturated["screen_unsaturated"] is False

    weak_public = task_gate_result(
        task_id=CONCRETE_TASK_ID,
        baseline_public=0.35,
        baseline_screen=0.29,
        final_public=0.321,
        final_screen=0.20,
    )
    assert weak_public["decision"] == "reject_task"
    assert weak_public["public_gate_passed"] is False


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_finalize_requires_complete_fixed_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    contract = {
        "minimum_admitted_tasks": 2,
    }
    _write_json(tmp_path / "NATIVE_HEADROOM_CONTRACT.json", contract)
    monkeypatch.setattr(
        "scripts.run_uci_physics_native_headroom._validate_frozen_execution",
        lambda root, payload: None,
    )
    base = {
        "contract_version": "egab.uci_physics_native_task_result.v1",
        "status": "complete",
        "hidden_evaluation_used": False,
    }
    decisions = {
        YACHT_TASK_ID: "reject_task",
        CONCRETE_TASK_ID: "pass_to_prior_construction",
        ENERGY_TASK_ID: "pass_to_prior_construction",
    }
    for task_id in ALL_TASK_IDS:
        _write_json(
            tmp_path / TASK_RESULT_DIRECTORY / f"{task_id}.json",
            {**base, "task_id": task_id, "decision": decisions[task_id]},
        )
    report = finalize(experiment_root=tmp_path)
    assert report["decision"] == "pass_to_prior_construction"
    assert report["admitted_task_ids"] == [CONCRETE_TASK_ID, ENERGY_TASK_ID]
    assert (tmp_path / DECISION_NAME).is_file()


def test_finalize_closes_block_when_one_called_task_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_json(
        tmp_path / "NATIVE_HEADROOM_CONTRACT.json",
        {"minimum_admitted_tasks": 2},
    )
    monkeypatch.setattr(
        "scripts.run_uci_physics_native_headroom._validate_frozen_execution",
        lambda root, payload: None,
    )
    for task_id, decision in (
        (YACHT_TASK_ID, "reject_task"),
        (CONCRETE_TASK_ID, "pass_to_prior_construction"),
        (ENERGY_TASK_ID, "reject_task"),
    ):
        _write_json(
            tmp_path / TASK_RESULT_DIRECTORY / f"{task_id}.json",
            {
                "status": "complete",
                "task_id": task_id,
                "decision": decision,
                "hidden_evaluation_used": False,
            },
        )
    report = finalize(experiment_root=tmp_path)
    assert report["decision"] == "close_block"
    assert report["admitted_task_count"] == 1


def test_owner_evaluator_rejects_hidden_phase() -> None:
    with pytest.raises(ValueError, match="public/screen only"):
        _owner_evaluate(
            contract={},
            task_id=CONCRETE_TASK_ID,
            phase="hidden",
            workspace=Path("."),
            output=Path("unused"),
            timeout_seconds=1,
        )


def test_prepare_cli_accepts_frozen_pre_run_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "scripts.run_uci_physics_native_headroom.prepare",
        lambda **kwargs: {"status": "frozen_before_native_agent_calls"},
    )
    required = [
        "--package-root",
        "package",
        "--protocol",
        "protocol.json",
        "--output",
        "output",
        "--codex-binary",
        "codex",
        "--execution-codex-home",
        "codex-home",
        "--python",
        "python",
        "--autoresearch-root",
        "autoresearch",
        "--deepscientist-src",
        "deepscientist",
        "--deepscientist-home-template",
        "deepscientist-home",
    ]
    assert main(["prepare", *required]) == 0
