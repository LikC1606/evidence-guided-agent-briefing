#!/usr/bin/env python3

"""Integration test for wiring the step-wise driver into the REAL sealed path.

Runs `StepwiseMemoryDriver` against the real materialized PMLBmini
search_task (sealed public_outer_train.csv + split_manifest.json) using the
runner's real `make_real_evaluate` and a fixed proposer + mock updater (no live
model calls). Verifies the §4.5 property: real public scores are written to
evaluation_history.jsonl and the delivery trace is host-verified
(host_injected_next_input).

Skips cleanly when the materialized block is not present (e.g. outside the
experiment workspace).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_stepwise_memory import (
    make_real_evaluate,
    build_manager,
)
from scripts.stepwise_memory_driver import StepwiseMemoryDriver, write_delivery_trace

ROOT = Path(__file__).resolve().parents[1]
BLOCK = (
    ROOT
    / "artifacts/egab-memory-v1/runs/tech-check/blocks/molecular_biology_promoters/fold0/seed230824"
)


def _find_block() -> tuple[Path, Path]:
    search_task = BLOCK / "search_task"
    brief = BLOCK / "runs" / "EGAB_MEMORY_verify3" / "egab_brief.md"
    if not (search_task.is_dir() and (search_task / "split_manifest.json").is_file()):
        pytest.skip("real materialized search_task block not present")
    return search_task, brief


def _mock_updater():
    def updater(prompt, max_tokens, timeout):
        ops = [{"op": "add", "memory_id": "m1", "item": {
            "statement": "probe candidate tracked",
            "scope": "molecular_biology_promoters fold0",
            "supporting_trial_ids": [],
            "limiting_trial_ids": [],
            "open_question": "probe",
        }}]
        return (json.dumps({"operations": ops}), None)
    return updater


def test_real_sealed_evaluation_wiring(tmp_path: Path) -> None:
    search_task, brief = _find_block()
    manager = build_manager(
        workspace=tmp_path,
        arm="EGAB_MEMORY",
        seed=230824,
        run_id="test-real-sealed",
        max_candidates=2,
    )
    manager.updater = _mock_updater()

    evaluate, history_path = make_real_evaluate(task_root=search_task, workspace=tmp_path)

    fixed = [
        {"scaler": "standard", "model_family": "logistic_regression", "C": 0.002, "n_estimators": 100, "max_depth": None},
        {"scaler": "standard", "model_family": "extra_trees", "C": 0.01, "n_estimators": 200, "max_depth": 4},
    ]
    idx = {"n": 0}

    def propose(next_input, step_index):
        i = idx["n"]
        idx["n"] += 1
        return dict(fixed[i])

    driver = StepwiseMemoryDriver(
        manager=manager,
        propose=propose,
        evaluate=evaluate,
        initial_material=brief.read_text(encoding="utf-8"),
        max_candidates=2,
    )
    result = driver.run()
    assert result["status"] == "ok"
    assert result["host_verified_delivery"] is True

    rows = [json.loads(l) for l in history_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) == 3  # baseline + 2 real candidates
    assert rows[0]["kind"] == "baseline"
    assert all("mean_roc_auc" in r for r in rows)
    # T07 alignment: every real committed record must expose trial_id == candidate_id
    # so the memory validator's reference check accepts updater patches.
    for r in rows:
        assert r["trial_id"] == r["candidate_id"]
    # the extra_trees candidate should score high on this real fold
    assert rows[-1]["mean_roc_auc"] > 0.9

    trace = write_delivery_trace(tmp_path / "delivery_trace.jsonl", driver)
    trace_rows = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(trace_rows) == 2
    for row in trace_rows:
        assert row["host_consumption_evidence"] == "host_injected_next_input"
        assert row["next_proposal_input_memory_version"] not in (None, "none")
