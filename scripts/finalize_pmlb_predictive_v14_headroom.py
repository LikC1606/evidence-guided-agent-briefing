#!/usr/bin/env python3
"""Finalize the Native-only V14 headroom gate before any treatment arms exist."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.task_prior_contracts import atomic_write_json


DECISION_CONTRACT = "egab.pmlb_predictive_v14_headroom_decision.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _screen_row(*, task_id: str, screen_root: Path) -> dict[str, object]:
    contract_path = screen_root / "SCREEN_CONTRACT.json"
    contract = _load(contract_path)
    if (
        contract.get("task_id") != task_id
        or contract.get("arm") != "NATIVE"
        or contract.get("rounds") != 1
        or contract.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError(f"invalid Native headroom contract: {task_id}")
    status_paths = list((screen_root / "campaigns" / "development").glob(
        "*/cell_status.json"
    ))
    if len(status_paths) != 1:
        raise ValueError(f"expected exactly one Native screen cell: {task_id}")
    status = _load(status_paths[0])
    if (
        status.get("status") != "complete"
        or status.get("task_id") != task_id
        or status.get("completed_rounds") != [1]
        or status.get("counted") is not False
    ):
        raise ValueError(f"Native headroom cell is incomplete: {task_id}")
    cell = status_paths[0].parent
    report_path = cell / "rounds" / "round_001" / "agent_report.json"
    hypothesis_path = cell / "rounds" / "round_001" / "scientific_hypothesis.json"
    report = _load(report_path)
    hypothesis = _load(hypothesis_path)
    selection = report.get("public_selection")
    if not isinstance(selection, dict) or selection.get("candidate_valid") is not True:
        raise ValueError(f"Native headroom candidate is invalid: {task_id}")
    baseline = float(contract["baseline_public_metric"])
    final = float(selection["final_metric"])
    saturation_threshold = float(contract["saturation_threshold"])
    remaining = 1.0 - final
    return {
        "task_id": task_id,
        "screen_contract_sha256": _sha256(contract_path),
        "cell_status_sha256": _sha256(status_paths[0]),
        "agent_report_sha256": _sha256(report_path),
        "hypothesis_sha256": _sha256(hypothesis_path),
        "baseline_public_roc_auc": baseline,
        "native_round1_public_roc_auc": final,
        "native_public_gain": final - baseline,
        "remaining_public_headroom": remaining,
        "saturation_threshold": saturation_threshold,
        "formal_saturation": final >= saturation_threshold,
        "near_ceiling": remaining <= 0.05,
        "hypothesis_id": hypothesis.get("hypothesis_id"),
        "hypothesis_statement": hypothesis.get("statement"),
        "candidate_method_sha256": selection.get("candidate_edit_sha256", {}).get(
            "method.py"
        ),
        "tool_audit_status": report.get("tool_audit", {}).get("status"),
        "hidden_metric_used": False,
    }


def finalize(
    *, suite_root: Path, screen_roots: dict[str, Path], output: Path
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    crn_path = suite / "PUBLIC_V14_CRN_PROTOCOL.json"
    suite_manifest = _load(suite_manifest_path)
    if suite_manifest.get("treatment_arms_generated") is not False:
        raise ValueError("headroom must be finalized before treatment generation")
    if suite_manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("headroom must be finalized before treatment outcomes")
    task_ids = suite_manifest.get("task_ids")
    if not isinstance(task_ids, list) or set(map(str, task_ids)) != set(screen_roots):
        raise ValueError("screen roots do not match the frozen suite tasks")
    rows = [
        _screen_row(task_id=str(task_id), screen_root=screen_roots[str(task_id)])
        for task_id in task_ids
    ]
    all_below_saturation = all(not bool(row["formal_saturation"]) for row in rows)
    all_have_headroom = all(not bool(row["near_ceiling"]) for row in rows)
    admitted = all_below_saturation and all_have_headroom
    crn_frozen = crn_path.is_file()
    decision: dict[str, object] = {
        "contract_version": DECISION_CONTRACT,
        "status": "admitted" if admitted else "rejected",
        "decision": (
            "allow_treatment_generation"
            if admitted
            else "reject_block_and_do_not_generate_treatment"
        ),
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_crn_protocol_sha256": _sha256(crn_path) if crn_frozen else None,
        "crn_frozen_before_headroom": crn_frozen,
        "task_ids": [str(value) for value in task_ids],
        "framework": "autoresearch",
        "screen_arm": "NATIVE",
        "screen_rounds": 1,
        "primary_gate": "every task remains below formal saturation with more than 0.05 public headroom",
        "all_tasks_below_formal_saturation": all_below_saturation,
        "all_tasks_have_more_than_0_05_headroom": all_have_headroom,
        "treatment_generation_allowed": admitted,
        "treatment_outcomes_seen": False,
        "hidden_metrics_used": False,
        "automatic_retry": False,
        "failure_layer": None if admitted else "benchmark_selection",
        "failure_mode": (
            None
            if admitted
            else "native_agent_immediately_recovers_the_state_conditioned_model_family"
        ),
        "next_action": (
            (
                "generate_v14_treatment_arms"
                if crn_frozen
                else "compile_source_prior_then_freeze_crn"
            )
            if admitted
            else "select tasks whose source-derived mechanism is not obvious from the starter and visible schema"
        ),
        "tasks": rows,
    }
    atomic_write_json(destination, decision)
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--screen", action="append", nargs=2, metavar=("TASK_ID", "ROOT"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.screen:
        raise ValueError("at least one --screen TASK_ID ROOT pair is required")
    screen_roots = {task_id: Path(root) for task_id, root in args.screen}
    if len(screen_roots) != len(args.screen):
        raise ValueError("screen task IDs must be unique")
    report = finalize(
        suite_root=args.suite_root, screen_roots=screen_roots, output=args.output
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
