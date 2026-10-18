"""Replay saved feedback before recovery without model calls or candidate execution."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import run_prior_vectorization_autoresearch as harness
from scripts.adaptive_prior import initial_candidate_portfolio, initial_runtime_state
from scripts.prior_protocol import read_json, sha256_file, sha256_payload
from scripts.prior_study import apply_study_feedback, initial_feedback_binding, initial_public_state


def audit(recovery: Path):
    inventory = read_json(recovery / "pre_resume_inventory.json")
    search = Path(inventory["search_root"])
    plan = read_json(search / "search_plan.json")
    assert plan["freeze_hash"] == inventory["freeze_hash"]
    assert not (search / "search_complete.json").exists()
    for relative, expected in inventory["immutable_artifact_hashes"].items():
        assert sha256_file(search / relative) == expected, relative
    bundle = read_json(harness.DEFAULT_PRIOR_ROOT / "prior_cards.json")
    manifest = read_json(harness.DEFAULT_PRIOR_ROOT / "prior_manifest.json")
    adapter = read_json(harness.DEFAULT_PRIOR_ROOT / "public_feedback_adapter.json")
    replayed = 0
    for repeat in range(1, plan["repeats"] + 1):
        repeat_root = search / "runs" / f"repeat-{repeat:02d}"
        baseline = read_json(repeat_root / "shared-baseline/baseline_result.json")
        for arm in harness.ARMS:
            arm_root = repeat_root / harness.arm_slug(arm)
            state = initial_public_state(
                task_id=harness.TASK_ID, run_id=f"vectorization-autoresearch-repeat-{repeat:02d}",
                budget=float(bundle["runtime"]["budget"]), budget_unit=bundle["runtime"]["budget_unit"],
                score_direction="higher", baseline_score=baseline["public_score"],
                baseline_artifact_ref="workspace/solution.py", baseline_artifact_hash=baseline["solution_hash"],
            )
            runtime = portfolio = None
            if arm == "ADAPTIVE_PRIOR":
                portfolio = initial_candidate_portfolio(
                    bundle, manifest, score_direction="higher", baseline_score=baseline["public_score"],
                    baseline_artifact_ref="workspace/solution.py", baseline_artifact_hash=baseline["solution_hash"],
                )
                runtime = initial_runtime_state(bundle, manifest, portfolio)
            binding = initial_feedback_binding(
                state, arm=arm, adapter_id=adapter["adapter_id"], adapter_version=adapter["adapter_version"],
                executable_hash=plan["adapter_executable_hash"],
                configuration_hash=plan["frozen_prior_hashes"]["public_feedback_adapter.json"],
                runtime_state=runtime, portfolio=portfolio,
            )
            for round_index in range(1, plan["rounds_per_arm"] + 1):
                round_root = arm_root / f"round-{round_index:02d}"
                result_path = round_root / "round_result.json"
                if not result_path.is_file():
                    break
                result = read_json(result_path)
                envelope = read_json(round_root / "public_feedback_envelope.json")
                state, binding, runtime, portfolio, event = apply_study_feedback(
                    state, binding, envelope, runtime_state=runtime, portfolio=portfolio,
                )
                for field, payload in [
                    ("public_state_hash_after", state), ("binding_hash_after", binding),
                    ("runtime_state_hash_after", runtime), ("candidate_portfolio_hash_after", portfolio),
                ]:
                    assert result[field] == (sha256_payload(payload) if payload is not None else None), (result_path, field)
                if event is not None:
                    assert event == read_json(round_root / "prior_runtime_event.json"), result_path
                replayed += 1
    assert replayed == inventory["completed_before"]
    failed = search / inventory["failed_round"]
    arm_root = failed.parent
    state = read_json(arm_root / "public/public_run_state.json")
    binding = read_json(arm_root / "feedback-binding/public_feedback_binding.json")
    runtime = read_json(arm_root / "adaptive/prior_runtime_state.json")
    portfolio = read_json(arm_root / "adaptive/candidate_portfolio.json")
    envelope = read_json(failed / "public_feedback_envelope.json")
    before = sha256_payload([state, binding, runtime, portfolio, envelope])
    spec = importlib.util.spec_from_file_location("pre_recovery_prior_study", recovery / "prior_study.before.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    try:
        old.apply_study_feedback(state, binding, envelope, runtime_state=runtime, portfolio=portfolio)
    except ValueError as exc:
        assert "cannot support a card from state contradicted" in str(exc)
        original_error = str(exc)
    else:
        raise AssertionError("Saved original code did not reproduce the failure")
    next_state, _, next_runtime, next_portfolio, event = apply_study_feedback(
        state, binding, envelope, runtime_state=runtime, portfolio=portfolio,
    )
    assert before == sha256_payload([state, binding, runtime, portfolio, envelope])
    assert next_state["round"] == next_runtime["round"] == 3
    assert next_state["budget"]["consumed"] == next_runtime["budget"]["consumed"] == 3
    assert next_state["incumbent_candidate_id"] == next_portfolio["incumbent_candidate_id"]
    old_cards = {c["card_id"]: c for c in runtime["cards"]}
    next_cards = {c["card_id"]: c for c in next_runtime["cards"]}
    mapped = []
    for raw, outcome in zip(envelope["card_signals"], event["card_outcomes"]):
        if raw != outcome:
            card_id = raw["card_id"]
            assert outcome["outcome"] == "no_change"
            assert old_cards[card_id]["state"] == next_cards[card_id]["state"] == "contradicted"
            assert next_cards[card_id]["influence"] == 0
            mapped.append({"card_id": card_id, "adapter_outcome": raw["outcome"], "runtime_outcome": outcome["outcome"]})
    assert mapped
    result = {
        "status": "ok", "freeze_hash": plan["freeze_hash"],
        "immutable_files_verified": len(inventory["immutable_artifact_hashes"]),
        "completed_rounds_replayed": replayed, "completed_round_hashes_unchanged": True,
        "original_failure_reproduced": original_error,
        "failed_precommit_replayed_in_memory": True, "mapped_outcomes": mapped,
        "model_calls": 0, "candidate_executions": 0, "endpoint_opened": False,
    }
    harness.atomic_write_json(recovery / "pre_resume_audit.json", result)
    return result


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]).resolve()), sort_keys=True))
