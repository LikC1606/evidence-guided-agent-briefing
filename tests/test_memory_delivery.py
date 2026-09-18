#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.experimental_memory import MemoryManager
from scripts.experimentation_ledger import RunLedger
from scripts.memory_delivery import (
    MemoryDeliveryMonitor,
    feedback_event_from_row,
    read_jsonl_rows,
)

PROTOCOL = "egab.pmlbmini.memory_experiment.v1"


def _new_ledger(tmp: Path, arm: str = "EGAB_MEMORY") -> RunLedger:
    ledger = RunLedger(
        tmp / f"rs_{arm}",
        protocol_version=PROTOCOL,
        candidate_attempt_budget=6,
        max_evaluator_records=7,
        max_memory_update_calls=5,
    )
    ledger.init(
        run_id=f"mock_{arm}",
        arm=arm,
        dataset_id="molecular_biology_promoters",
        outer_fold=0,
        split_seed=230823,
        estimator_seed=230823,
    )
    return ledger


def _mock_updater(prompt, max_tokens, timeout):
    ops = [{"op": "add", "memory_id": "m1", "item": {
        "statement": "raise C toward 1.0 improved public roc_auc",
        "scope": "logistic_regression on molecular_biology_promoters",
        "supporting_trial_ids": ["cand_1"],
        "limiting_trial_ids": [],
        "open_question": "does a tree model help?",
    }}]
    return (json.dumps({"operations": ops}), None)


def _history_rows(n_candidates: int = 2) -> list[dict]:
    rows = [{
        "evaluation_index": 0,
        "kind": "baseline",
        "score": 0.8600,
        "candidate_id": "baseline",
        "changed_fields": [],
        "metrics": {"roc_auc": 0.8600},
    }]
    for i in range(1, n_candidates + 1):
        rows.append({
            "evaluation_index": i,
            "kind": "candidate",
            "score": 0.86 + i * 0.01,
            "candidate_id": f"cand_{i}",
            "changed_fields": ["C"],
            "metrics": {"roc_auc": 0.86 + i * 0.01},
        })
    return rows


def test_feedback_event_from_row_maps_fields() -> None:
    row = {
        "evaluation_index": 3,
        "kind": "candidate",
        "score": 0.91,
        "candidate_id": "cand_x",
        "changed_fields": ["C"],
    }
    ev = feedback_event_from_row(row, index=3)
    assert ev["trial_id"] == "cand_x"
    assert ev["kind"] == "candidate"
    assert ev["public_score"] == 0.91
    assert ev["effective_changed_fields"] == ["C"]
    assert ev["event_index"] == 3


def test_monitor_delivers_memory_context_from_committed_events(tmp_path) -> None:
    ledger = _new_ledger(tmp_path)
    history_path = tmp_path / "quest" / "benchmark" / "evaluation_history.jsonl"
    history_path.parent.mkdir(parents=True)
    history_path.write_text("\n".join(json.dumps(r) for r in _history_rows(2)) + "\n")

    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    mm.updater = _mock_updater
    output = tmp_path / "quest" / "egab_input" / "memory_context.md"

    monitor = MemoryDeliveryMonitor(
        manager=mm,
        history_path=history_path,
        output_path=output,
        initial_material="fixed brief",
    )
    manifest = monitor.manifest()
    assert manifest["status"] == "ok"
    manifest = None

    delivered = monitor.poll()
    assert len(delivered) == 2
    assert output.is_file()
    text = output.read_text(encoding="utf-8")
    assert "raise C toward 1.0" in text
    # ledger must have recorded baseline + both candidate events
    assert len(ledger.events()) == 2  # monitor records only candidate events (post-baseline)
    assert len(ledger.memory_updates()) == 2


def test_monitor_skips_baseline_only_history(tmp_path) -> None:
    ledger = _new_ledger(tmp_path)
    history_path = tmp_path / "q" / "benchmark" / "evaluation_history.jsonl"
    history_path.parent.mkdir(parents=True)
    history_path.write_text(json.dumps(_history_rows(0)[0]) + "\n")

    mm = MemoryManager(ledger, tmp_path / "mem0", mode="GENERIC_MEMORY")
    mm.updater = _mock_updater
    output = tmp_path / "q" / "egab_input" / "memory_context.md"
    monitor = MemoryDeliveryMonitor(
        manager=mm,
        history_path=history_path,
        output_path=output,
        initial_material="fixed brief",
    )
    delivered = monitor.poll()
    assert delivered == []
    assert not output.exists()
    assert ledger.events() == []


def test_read_jsonl_rows_skips_garbage(tmp_path) -> None:
    p = tmp_path / "h.jsonl"
    p.write_text('{"a":1}\nnot-json\n{"b":2}\n')
    rows = read_jsonl_rows(p)
    assert len(rows) == 2


def test_runner_memory_monitor_wiring(tmp_path) -> None:
    from argparse import Namespace
    from scripts.run_deepscientist_outcome_run import _make_memory_monitor

    quest = tmp_path / "quest"
    egab_input = quest / "egab_input"
    egab_input.mkdir(parents=True)
    (egab_input / "egab_brief.md").write_text("frozen brief", encoding="utf-8")

    def ns(arm):
        return Namespace(arm=arm, workspace=tmp_path / f"ws_{arm}", seed=230824,
                         max_evaluations=7, run_id=f"r_{arm}")

    mem = _make_memory_monitor(ns("EGAB_MEMORY"), quest)
    assert mem is not None
    assert mem.output_path == (quest / "benchmark" / "egab_input" / "memory_context.md")

    gen = _make_memory_monitor(ns("GENERIC_MEMORY"), quest)
    assert gen is not None
    assert gen.manager.mode == "GENERIC_MEMORY"

    assert _make_memory_monitor(ns("NATIVE"), quest) is None
    assert _make_memory_monitor(ns("STATIC"), quest) is None
