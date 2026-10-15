"""Audit the transport continuation and bind its provenance before endpoint opening."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from paper.analysis.finalize_vectorization_westlake import finalize, verify_recovery
from scripts import run_prior_vectorization_autoresearch as harness
from scripts.adaptive_prior import initial_candidate_portfolio, initial_runtime_state
from scripts.prior_protocol import read_json, sha256_file, sha256_payload
from scripts.prior_study import apply_study_feedback, initial_feedback_binding, initial_public_state


def audit(recovery: Path):
    inventory = read_json(recovery / "pre_resume_inventory.json")
    search = Path(inventory["search_root"])
    verify_recovery(Path(inventory["parent_recovery_root"]), search)
    for relative, expected in inventory["immutable_artifact_hashes"].items():
        assert sha256_file(search / relative) == expected, relative
    assert not (search / "search_complete.json").exists()
    plan = read_json(search / "search_plan.json")
    assert plan["freeze_hash"] == inventory["freeze_hash"]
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
            for index in range(1, plan["rounds_per_arm"] + 1):
                round_root = arm_root / f"round-{index:02d}"
                result_path = round_root / "round_result.json"
                if not result_path.is_file():
                    break
                result = read_json(result_path)
                state, binding, runtime, portfolio, event = apply_study_feedback(
                    state, binding, read_json(round_root / "public_feedback_envelope.json"),
                    runtime_state=runtime, portfolio=portfolio,
                )
                for key, payload in [("public_state_hash_after", state), ("binding_hash_after", binding),
                                     ("runtime_state_hash_after", runtime), ("candidate_portfolio_hash_after", portfolio)]:
                    assert result[key] == (sha256_payload(payload) if payload is not None else None), (str(result_path), key)
                if event is not None:
                    assert event == read_json(round_root / "prior_runtime_event.json")
                replayed += 1
    assert replayed == inventory["completed_before"]
    failed = search / inventory["failed_round"]
    assert not (failed / "round_precommit.json").exists()
    assert read_json(failed / "infrastructure_failure.json")["error"] == "Westlake transport failure: TimeoutError"
    attempts = read_json(failed / "proposal_attempts.json")
    assert attempts["maximum_attempts"] == len(attempts["attempts"]) == 1
    assert attempts["attempts"][0]["payload_present"] is False
    stream = failed / "proposal-attempt-01/raw_response.sse"
    summary = {"events": 0, "content_characters": 0, "reasoning_characters": 0,
               "done": False, "finish_reason": None, "usage_reported": False}
    with stream.open() as handle:
        for line in handle:
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                summary["done"] = True
                continue
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            summary["events"] += 1
            summary["usage_reported"] |= bool(chunk.get("usage"))
            for choice in chunk.get("choices", []):
                delta = choice.get("delta") or {}
                summary["content_characters"] += len(delta.get("content") or "")
                summary["reasoning_characters"] += len(delta.get("reasoning") or delta.get("reasoning_content") or "")
                summary["finish_reason"] = choice.get("finish_reason") or summary["finish_reason"]
    assert summary["done"] is False and summary["finish_reason"] is None
    result = {
        "status": "ok", "freeze_hash": plan["freeze_hash"], "endpoint_opened": False,
        "immutable_files_verified": len(inventory["immutable_artifact_hashes"]),
        "completed_rounds_replayed": replayed, "completed_round_hashes_unchanged": True,
        "original_failure_retained": True, "parent_recovery_verified": True,
        "model_calls": 0, "candidate_executions": 0, "failed_stream": summary,
    }
    harness.atomic_write_json(recovery / "pre_resume_audit.json", result)
    return result


def finish(recovery: Path, materialized: Path, endpoint: Path, control: Path):
    record = read_json(recovery / "recovery_record.json")
    search = Path(record["search_root"])
    verify_recovery(Path(record["parent_recovery_root"]), search)
    verify_recovery(recovery, search)
    while not (recovery / "process_exit.json").is_file():
        pid = read_json(recovery / "launch_record.json")["wrapper_pid"]
        os.kill(pid, 0)
        time.sleep(30)
    if read_json(recovery / "process_exit.json")["returncode"] != 0:
        raise ValueError("Transport continuation failed; endpoint remains sealed")
    assert read_json(search / "execution_amendment.json") == record
    complete = read_json(search / "search_complete.json")
    assert complete["execution_amendment"]["sha256"] == sha256_file(search / "execution_amendment.json")
    requests = list((search / "runs").rglob("request.json"))
    rounds = list((search / "runs").rglob("round_result.json"))
    assert len(requests) == len(rounds) == record["planned_proposals"] == 288
    failures = 0
    for round_result in rounds:
        root = round_result.parent
        attempts = read_json(root / "proposal_attempts.json")
        assert attempts["maximum_attempts"] == len(attempts["attempts"]) == 1
        consumed = root / "transport_failure_consumed.json"
        if consumed.is_file():
            result = read_json(round_result)
            trace = read_json(consumed)
            assert not result["proposal_valid"] and not result["kept"]
            assert result["active_solution_hash_before"] == result["active_solution_hash_after"]
            assert trace["replacement_request_sent"] is False and trace["candidate_executed"] is False
            assert trace["original_failure_hash"] == sha256_file(root / "infrastructure_failure.json")
            assert trace["execution_amendment_hash"] == sha256_file(recovery / "recovery_record.json")
            failures += 1
    assert failures == complete["transport_failure_slot_count"]
    harness.atomic_write_json(control / "transport_denominator_audit.json", {
        "status": "ok", "request_count": len(requests), "completed_slot_count": len(rounds),
        "transport_failure_slots": failures, "replacement_requests": 0, "endpoint_opened": False,
        "effective_provider": record["effective_proposal_provider"],
    })
    return finalize(search, materialized, endpoint, control, recovery)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery-root", type=Path, required=True)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--materialized-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--control-root", type=Path)
    args = parser.parse_args()
    try:
        if args.audit:
            result = audit(args.recovery_root.resolve())
        else:
            if any(p is None for p in (args.materialized_root, args.output_root, args.control_root)):
                parser.error("Finalization requires materialization, output, and control roots")
            args.control_root.mkdir(parents=True, exist_ok=True)
            result = finish(args.recovery_root.resolve(), args.materialized_root.resolve(),
                            args.output_root.resolve(), args.control_root.resolve())
    except (OSError, ValueError, RuntimeError, KeyError, AssertionError) as exc:
        result = {"status": "failed", "error": str(exc), "endpoint_opened": False}
        if args.control_root is not None:
            harness.atomic_write_json(args.control_root / "followup_failure.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
        raise SystemExit(1)
    print(json.dumps(result, sort_keys=True), flush=True)
