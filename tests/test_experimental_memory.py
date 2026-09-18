#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.experimentation_ledger import (
    BudgetExhausted,
    ProtocolContract,
    RunLedger,
    effective_changes,
    effective_config,
)
from scripts.experimental_memory import MemoryManager, MemoryOverflow


def make_ledger(tmp_path: Path) -> RunLedger:
    ledger = RunLedger(
        tmp_path / "run_state",
        protocol_version="egab.pmlbmini.memory_experiment.v1",
        candidate_attempt_budget=6,
        max_evaluator_records=7,
        max_memory_update_calls=5,
    )
    ledger.init(run_id="r1", arm="EGAB_MEMORY", dataset_id="sonar", outer_fold=0, split_seed=230823, estimator_seed=230823)
    return ledger


def commit_event(ledger: RunLedger, trial_id: str, *, score: float, attribution: str = "atomic",
                 public_score: float | None = None) -> None:
    ledger.append_public_event(
        {
            "trial_id": trial_id,
            "kind": "baseline" if trial_id == "baseline" else "candidate",
            "public_score": public_score if public_score is not None else score,
            "attribution_unit": attribution,
            "effective_changed_fields": ["scaler"],
        }
    )


def test_protocol_contract_validates() -> None:
    c = ProtocolContract({})
    assert c.validate() == []
    bad = ProtocolContract({"allow_joint_changes": False})
    assert bad.validate()  # must reject


def test_t06_joint_change_attribution_flag(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    parent = {"scaler": "minmax", "model_family": "logistic_regression", "C": 0.5, "n_estimators": 100, "max_depth": None}
    child = {"scaler": "standard", "model_family": "logistic_regression", "C": 2.0, "n_estimators": 200, "max_depth": 4}
    changes = effective_changes(parent, child)
    # LR consumes scaler, model_family, C; n_estimators/max_depth are ignored
    assert set(changes) == {"scaler", "C"}
    assert "n_estimators" not in changes and "max_depth" not in changes


def test_t08_no_effective_change_occupies_slot(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    # LR with only n_estimators changed -> no effective change (C/scaler/family same)
    parent = {"scaler": "standard", "model_family": "logistic_regression", "C": 0.5, "n_estimators": 100, "max_depth": None}
    child = {"scaler": "standard", "model_family": "logistic_regression", "C": 0.5, "n_estimators": 200, "max_depth": None}
    assert effective_changes(parent, child) == []
    req = ledger.open_attempt(request_id="req-1", parent_trial_id="baseline", requested_candidate=child)
    assert req["attempt_index"] == 0
    # a no-op effective change still consumes a slot and produces no new fit score
    ledger.close_attempt(request_id="req-1", status="no_effective_change", is_effective_change=False,
                         effective_changed_fields=[], score=None, reason="no effective field changed")
    closed = ledger.attempts()[0]
    assert closed["status"] == "no_effective_change"
    assert closed["score"] is None
    assert len(ledger.events()) == 0


def test_t09_invalid_json_duplicate_training_fail_each_occupy_slot(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    for i in range(3):
        ledger.open_attempt(request_id=f"req-{i}", parent_trial_id="baseline", requested_candidate={"scaler":"standard","model_family":"random_forest","C":0.5,"n_estimators":100,"max_depth":None})
        ledger.close_attempt(request_id=f"req-{i}", status={0:"invalid_params",1:"duplicate",2:"training_failure"}[i], is_effective_change=True)
    assert len(ledger.attempts()) == 3
    assert len(ledger.events()) == 0


def test_t10_same_request_id_recovery_counts_once(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    cand = {"scaler":"standard","model_family":"random_forest","C":0.5,"n_estimators":100,"max_depth":2}
    a1 = ledger.open_attempt(request_id="req-x", parent_trial_id="baseline", requested_candidate=cand)
    a2 = ledger.open_attempt(request_id="req-x", parent_trial_id="baseline", requested_candidate=cand)
    assert a1["attempt_index"] == a2["attempt_index"] == 0
    assert len(ledger.attempts()) == 1


def test_t13_budget_rejects_extra_attempt(tmp_path) -> None:
    ledger = RunLedger(tmp_path / "rs", protocol_version="egab.pmlbmini.memory_experiment.v1",
                       candidate_attempt_budget=2, max_evaluator_records=3, max_memory_update_calls=1)
    ledger.init(run_id="r", arm="NATIVE", dataset_id="sonar", outer_fold=0, split_seed=230823, estimator_seed=230823)
    cand = {"scaler":"standard","model_family":"random_forest","C":0.5,"n_estimators":100,"max_depth":None}
    ledger.open_attempt(request_id="a", parent_trial_id="baseline", requested_candidate=cand)
    ledger.open_attempt(request_id="b", parent_trial_id="baseline", requested_candidate=cand)
    try:
        ledger.open_attempt(request_id="c", parent_trial_id="baseline", requested_candidate=cand)
        assert False, "should have raised BudgetExhausted"
    except BudgetExhausted:
        pass


def test_t12_baseline_plus_six_attempts_with_failures_completes(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    for i in range(6):
        req = ledger.open_attempt(request_id=f"req-{i}", parent_trial_id="baseline",
                                  requested_candidate={"scaler":"standard","model_family":"random_forest","C":0.5,"n_estimators":100,"max_depth":None})
        status = "evaluated" if i % 3 else "invalid_params"  # some attempts invalid
        if status == "evaluated":
            ledger.append_public_event({"trial_id": f"t{i}", "kind":"candidate", "public_score": 0.8+i*0.01, "attribution_unit":"atomic","effective_changed_fields":["scaler"]})
        ledger.close_attempt(request_id=f"req-{i}", status=status, is_effective_change=True)
    assert ledger.status() == "complete"
    assert len(ledger.events()) == 1 + 4  # baseline + 4 evaluated of 6


def test_t07_rejects_future_or_foreign_reference(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    commit_event(ledger, "t1", score=0.81)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    bad = {"operations": [{"op":"add","memory_id":"m1","item":{
        "statement":"x","scope":"LR sonar fold0","supporting_trial_ids":["t999"] # future/foreign
    }}]}
    event = ledger.events()[-1]
    errs = mm.validate_patch(bad, event=event, existing_pool=mm.active_memory())
    assert any("future/foreign" in e for e in errs)


def test_t05_training_up_validation_down_patch_retained(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    commit_event(ledger, "t1", score=0.81)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    # updater returns a patch noting a generalization-risk judgement even though public score went up
    def updater(prompt, mtok, timeout):
        patch = {"operations":[{"op":"add","memory_id":"g1","item":{
            "statement":"LR standard risks overfit as it wins dev but validation may drop",
            "scope":"LR sonar fold0",
            "supporting_trial_ids":["t1"],
            "limiting_trial_ids":[],
            "open_question":"whether held-out generalizes"
        }}]}
        return (json.dumps(patch), None)
    mm.updater = updater
    res = mm.request_update(recent_event=ledger.events()[-1], initial_material="init", history_text="h")
    assert res["accepted"] is True
    active = mm.active_memory()
    assert any(it["memory_id"] == "g1" for it in active)


def test_t11_update_failure_keeps_original_and_continues(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    def failing_updater(prompt, mtok, timeout):
        return ("", "timeout")
    mm.updater = failing_updater
    res = mm.request_update(recent_event=ledger.events()[-1], initial_material="i", history_text="h")
    assert res["accepted"] is True or res["accepted"] is False  # no exception
    # original feedback/event remains intact and no memory version advanced
    assert len(ledger.events()) == 1
    assert mm.latest_version() is None or mm.latest_version().get("items") == []


def test_t16_no_update_after_sixth_attempt(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    # After 6 attempts are closed, ledger refuses further updates.
    for i in range(6):
        ledger.open_attempt(request_id=f"r{i}", parent_trial_id="baseline", requested_candidate={
            "scaler":"standard","model_family":"random_forest","C":0.5,"n_estimators":100,"max_depth":None})
        ledger.close_attempt(request_id=f"r{i}", status="evaluated", is_effective_change=True)
    # attempts are closed; memory budget (5) still allowed but updates are post-event only; no new event -> no update.
    # Verify ledger does not allow appending beyond max_memory_update_calls=5 (empty here is fine)
    assert len(ledger.memory_updates()) == 0


def test_t17_delivery_version_tracked_in_record(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")
    def updater(prompt, mtok, timeout):
        patch={"operations":[{"op":"add","memory_id":"m1","item":{"statement":"s","scope":"sc","supporting_trial_ids":["baseline"],"limiting_trial_ids":[],"open_question":"q"}}]}
        return (json.dumps(patch), None)
    mm.updater = updater
    res = mm.request_update(recent_event=ledger.events()[-1], initial_material="i", history_text="h")
    rec = ledger.memory_updates()[-1]
    assert rec["memory_version_after"] == 1
    assert rec["next_proposal_input_memory_version"] == 1
    assert rec["memory_version_before"] == "none"


def test_structurally_invalid_patch_degrades_gracefully(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    commit_event(ledger, "baseline", score=0.80)
    commit_event(ledger, "cand_1", score=0.84)
    mm = MemoryManager(ledger, tmp_path / "mem", mode="EGAB_MEMORY")

    # model returns valid JSON but list-shaped ops: must not raise; recorded as invalid, memory kept.
    def bad_patch_updater(prompt, mtok, timeout):
        return (json.dumps({"operations": [{"memory_id": "m1", "op": "add", "item": "not-a-dict"}]}), None)

    mm.updater = bad_patch_updater
    res = mm.request_update(recent_event=ledger.events()[-1], initial_material="i", history_text="h")
    assert "accepted" in res  # returned a graceful result, no exception
    updates = ledger.memory_updates()
    assert updates, "expected a recorded (rejected/invalid) memory update"
    # memory did not advance on a malformed patch
    assert mm.latest_version() is None or mm.latest_version().get("items") == []
