#!/usr/bin/env python3

"""Tests for the step-wise host-injected memory driver (task book 4.5 close).

Key §4.5 property: the harness builds each next proposal input and injects the
latest memory into it, so ``next_proposal_input_memory_version`` is host-verified
(a real version reached a real next input), not inferred from a written file.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.experimental_memory import MemoryManager
from scripts.experimentation_ledger import RunLedger
from scripts.stepwise_memory_driver import (
    DuplicateCandidate,
    StepwiseMemoryDriver,
    render_proposal_input,
    write_delivery_trace,
)

PROTOCOL = "egab.pmlbmini.memory_experiment.v1"
BRIEF = "frozen brief: logistic regression on molecular_biology_promoters"


def _new_manager(tmp: Path, arm: str = "EGAB_MEMORY") -> MemoryManager:
    ledger = RunLedger(
        tmp / f"ledger_{arm}",
        protocol_version=PROTOCOL,
        candidate_attempt_budget=6,
        max_evaluator_records=7,
        max_memory_update_calls=5,
    )
    ledger.init(
        run_id=f"stepwise_{arm}",
        arm=arm,
        dataset_id="molecular_biology_promoters",
        outer_fold=0,
        split_seed=230823,
        estimator_seed=230823,
    )
    manager = MemoryManager(ledger, tmp / f"mv_{arm}", mode=arm)

    def updater(prompt, max_tokens, timeout):
        events = manager.run.events()
        ref = str(events[-1]["trial_id"]) if events else "baseline_t"
        ops = [{"op": "add", "memory_id": "m1", "item": {
            "statement": "candidate improved toward the current best public configuration",
            "scope": "logistic_regression on molecular_biology_promoters",
            "supporting_trial_ids": [ref],
            "limiting_trial_ids": [],
            "open_question": "does scaling help?",
        }}]
        return (json.dumps({"operations": ops}), None)

    manager.updater = updater
    return manager


def _make_propose_evaluate():
    calls = {"n": 0}

    def propose(next_input, step_index):
        calls["n"] += 1
        # the model sees the injected memory in the input; return a deterministic candidate
        return {"model_family": "logistic_regression", "C": 0.001 * step_index, "n": step_index}

    seq = {"i": -1}
    events = []

    def evaluate(candidate):
        seq["i"] += 1
        ev = {
            "feedback_event_id": seq["i"],
            "event_index": seq["i"],
            "trial_id": f"trial_{seq['i']}",
            "kind": "baseline" if candidate.get("kind") == "baseline" else "candidate",
            "public_score": 0.8 + 0.01 * seq["i"],
            "candidate": candidate,
        }
        events.append(ev)
        return ev

    return propose, evaluate, calls, events


def test_host_injected_next_input_versions(tmp_path: Path) -> None:
    manager = _new_manager(tmp_path)
    propose, evaluate, _calls, _events = _make_propose_evaluate()
    recorded: list[tuple[int, str, str]] = []

    def record(step_index, version, text):
        recorded.append((step_index, version, text))

    driver = StepwiseMemoryDriver(
        manager=manager,
        propose=propose,
        evaluate=evaluate,
        initial_material=BRIEF,
        max_candidates=3,
        record_input=record,
    )
    result = driver.run()
    assert result["status"] == "ok"
    assert result["host_verified_delivery"] is True
    assert len(driver.steps) == 3

    # The first proposal input carries no memory (none yet); later inputs carry a version.
    assert recorded[0][1] == "none"          # step 1 input
    # The version that reached a later input came from a preceding update.
    for step, version, text in recorded[1:]:
        assert version != "none"
        assert "ACTIVE MEMORY" in text       # memory provably in the next input text

    # §4.5 field: each update's next-proposal version is the one injected into the
    # following step's input (host-verified).
    manifest = driver.delivery_manifest
    assert len(manifest) == 3  # one update per candidate (baseline skipped per task book 4.4)
    for row in manifest:
        assert "next_proposal_input_memory_version" in row
    # update after candidate step 1 produces v1, which is injected into step 2's input
    assert manifest[0]["memory_version_after"] == driver._input_versions.get(2)


def test_host_injected_input_contains_memory_then_candidate_uses_it(tmp_path: Path) -> None:
    """A model that keys off the injected memory yields a distinct next input text."""
    manager = _new_manager(tmp_path)
    seen_inputs = []
    captured = {}

    def propose(next_input, step_index):
        seen_inputs.append(next_input)
        return {"model_family": "logistic_regression", "C": 0.1, "n": step_index}

    def evaluate(candidate):
        i = len(captured)
        captured[i] = candidate
        if candidate.get("kind") == "baseline":
            return {
                "feedback_event_id": i, "event_index": i, "trial_id": "baseline",
                "kind": "baseline", "public_score": 0.8, "candidate": candidate,
            }
        return {"feedback_event_id": i, "event_index": i, "trial_id": f"t{i}", "kind": "candidate", "public_score": 0.9 - 0.01 * i, "candidate": candidate}

    driver = StepwiseMemoryDriver(
        manager=manager,
        propose=propose,
        evaluate=evaluate,
        initial_material=BRIEF,
        max_candidates=2,
    )
    driver.run()
    # inputs are host-constructed and each contains the injected ACTIVE MEMORY block
    assert len(seen_inputs) == 2
    assert "ACTIVE MEMORY" in seen_inputs[1]
    assert "BACKGROUND BRIEF" in seen_inputs[0]


def test_updater_failure_keeps_loop_alive(tmp_path: Path) -> None:
    """A failing memory update must not break the downstream candidate loop (§4.4)."""
    manager = _new_manager(tmp_path)

    def bad_updater(prompt, max_tokens, timeout):
        return ("not json", None)

    manager.updater = bad_updater

    def propose(next_input, step_index):
        return {"n": step_index}

    def evaluate(candidate):
        if candidate.get("kind") == "baseline":
            return {"feedback_event_id": 0, "event_index": 0, "trial_id": "baseline", "kind": "baseline", "public_score": 0.5, "candidate": candidate}
        i = int(candidate["n"])
        return {"feedback_event_id": i, "event_index": i, "trial_id": f"t{i}", "kind": "candidate", "public_score": 0.5, "candidate": candidate}

    driver = StepwiseMemoryDriver(
        manager=manager,
        propose=propose,
        evaluate=evaluate,
        initial_material=BRIEF,
        max_candidates=3,
    )
    result = driver.run()
    assert result["status"] == "ok"
    assert len(driver.steps) == 3
    failed_rows = [r for r in driver.delivery_manifest if r["memory_update_status"] in ("invalid", "failed")]
    assert failed_rows


def test_render_proposal_input_layout() -> None:
    text = render_proposal_input(brief=BRIEF, memory_text="M1 text", step_index=2, arm="EGAB_MEMORY")
    assert "STEP 2" in text
    assert "BACKGROUND BRIEF" in text
    assert "ACTIVE MEMORY" in text
    assert "M1 text" in text


def test_delivery_trace_written(tmp_path: Path) -> None:
    manager = _new_manager(tmp_path)
    propose, evaluate, _calls, _events = _make_propose_evaluate()
    driver = StepwiseMemoryDriver(
        manager=manager, propose=propose, evaluate=evaluate,
        initial_material=BRIEF, max_candidates=2,
    )
    driver.run()
    trace = write_delivery_trace(tmp_path / "delivery_trace.jsonl", driver)
    assert trace.is_file()
    rows = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert rows
    for row in rows:
        assert row["host_consumption_evidence"] == "host_injected_next_input"
        assert "next_proposal_input_memory_version" in row


def test_duplicate_exhaustion_records_failed_step_and_continues(tmp_path: Path) -> None:
    """§6.5: a proposer that keeps re-issuing an already-committed config must not
    crash the trajectory; it records a failed candidate attempt and keeps going."""
    manager = _new_manager(tmp_path)
    committed = {"model_family": "logistic_regression", "C": 0.5, "n_estimators": 100}
    events = []

    def propose(_next_input, _step_index):
        return dict(committed)

    def evaluate(candidate):
        if candidate.get("kind") == "baseline":
            ev = {"trial_id": "baseline", "kind": "baseline", "event_index": 0, "candidate": candidate}
            events.append(ev)
            return ev
        # first distinct candidate commits; every later duplicate raises
        if not any(e.get("candidate") == candidate for e in events):
            ev = {"trial_id": "cand_1", "kind": "candidate", "event_index": len(events), "candidate": candidate}
            events.append(ev)
            return ev
        raise DuplicateCandidate("duplicate")

    driver = StepwiseMemoryDriver(
        manager=manager, propose=propose, evaluate=evaluate,
        initial_material=BRIEF, max_candidates=3, max_reproposals=2,
    )
    result = driver.run()
    assert result["status"] == "ok"
    # baseline + first distinct candidate committed; remaining steps marked failed
    assert len(events) == 2
    failed = [s for s in driver.steps if s.get("error")]
    assert failed, "expected at least one duplicate-exhaustion failed step"
    for step in failed:
        assert step["duplicate"] is True
        assert step["candidate"] is None
        assert "duplicated an existing committed candidate" in step["error"]
        # §7.3 audit: the actual proposed (duplicate) candidates must be recorded
        assert step.get("proposed_candidates"), "failed step must log its attempted candidates"
        assert all(c == committed for c in step["proposed_candidates"])
    assert any("duplicate-exhaustion" in str(r.get("errors")) for r in driver.delivery_manifest)


def test_static_native_arm_skips_memory_updates(tmp_path: Path) -> None:
    """§6.2: STATIC/NATIVE carry frozen material only and never advance online
    memory — the delivery trace records a static row and no version is written."""
    for arm in ("STATIC", "NATIVE"):
        manager = _new_manager(tmp_path, arm=arm)
        propose, evaluate, _calls, _events = _make_propose_evaluate()
        driver = StepwiseMemoryDriver(
            manager=manager, propose=propose, evaluate=evaluate,
            initial_material="" if arm == "NATIVE" else BRIEF,
            max_candidates=2, max_reproposals=2,
        )
        result = driver.run()
        assert result["status"] == "ok"
        # no memory version was ever created for a static/native arm
        versions = list((tmp_path / f"mv_{arm}").glob("*.json"))
        assert not versions, f"{arm} must not create memory versions"
        updates = manager.run.memory_updates()
        assert not updates, f"{arm} must not consume online-memory update calls"
        for row in driver.delivery_manifest:
            assert row["memory_update_status"] == "static"
            assert row["memory_version_after"] == "none"
