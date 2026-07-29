#!/usr/bin/env python3
"""Analyze FD002 replications without reading any hidden endpoint."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.build_cmapss_fd002_fixed_prior_replication import ARMS, PROTOCOL_ID
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _cell_root(root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def _replicate(root: Path, replicate_id: int) -> dict[str, Any]:
    protocol = _load(root / "REPLICATION_PROTOCOL.json")
    execution = _load(root / "execution_manifest.json")
    expected_hash = execution["evaluator_sha256"][TASK_ID]
    rows = [
        row
        for row in protocol["rows"]
        if isinstance(row, dict) and int(row["replicate_id"]) == replicate_id
    ]
    results: dict[str, Any] = {}
    all_valid = True
    all_traces_valid = True
    for row in rows:
        arm = str(row["arm"])
        rounds = int(row["rounds"])
        cell_id = (
            f"{PROTOCOL_ID}|development|counted=true|{TASK_ID}|deepscientist|"
            f"{arm}|replicate_id={replicate_id}|rounds={rounds}|attempt=1"
        )
        cell = _cell_root(root, cell_id)
        status = _load(cell / "cell_status.json")
        if status.get("status") != "complete":
            raise ValueError(f"incomplete replication cell: {arm}")
        round_rows = []
        for round_index in status["completed_rounds"]:
            frozen = cell / "rounds" / f"round_{int(round_index):03d}"
            report = _load(frozen / "fixed_prior_agent_round_status.json")
            trace = _load(frozen / "evidence_use_trace.json")
            metrics = _load(cell / "evaluations" / f"round_{int(round_index):03d}" / "metrics.json")
            selection = report["public_selection"]
            valid = bool(selection["candidate_valid"])
            trace_valid = not report.get("errors") and report.get("tool_audit", {}).get("status") == "ok"
            if metrics.get("split") != "public" or metrics.get("evaluator_sha256") != expected_hash:
                raise ValueError(f"invalid public evaluation: {arm} round {round_index}")
            if not math.isclose(float(metrics["rmse"]), float(selection["final_metric"]), rel_tol=0.0, abs_tol=0.0):
                raise ValueError(f"metric mismatch: {arm} round {round_index}")
            all_valid = all_valid and valid
            all_traces_valid = all_traces_valid and trace_valid
            round_rows.append(
                {
                    "round": int(round_index),
                    "rmse": float(metrics["rmse"]),
                    "candidate_valid": valid,
                    "candidate_promoted": bool(selection["candidate_promoted"]),
                    "prior_decision": trace["prior_decision"],
                    "property_ids_used": trace["property_ids_used"],
                    "startup_context_injected": bool(report["startup_context_injected"]),
                    "trace_valid": trace_valid,
                }
            )
        results[arm] = {
            "best_public_rmse": float(status["last_metric"]),
            "rounds": round_rows,
        }
    if set(results) != set(ARMS):
        raise ValueError("replication does not contain all four arms")
    literature = results["LITERATURE_PRIOR"]["best_public_rmse"]
    beats = {
        arm: literature < results[arm]["best_public_rmse"]
        for arm in ARMS
        if arm != "LITERATURE_PRIOR"
    }
    direction_pass = all(beats.values())
    return {
        "replicate_id": replicate_id,
        "hidden_evaluation_performed": False,
        "all_candidates_valid": all_valid,
        "all_traces_valid": all_traces_valid,
        "literature_beats": beats,
        "direction_pass": direction_pass,
        "literature_minus_native_rmse": literature - results["NATIVE"]["best_public_rmse"],
        "arms": results,
    }


def analyze(*, experiment_root: Path, replicate_id: int, pilot_root: Path | None = None) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    current = _replicate(root, replicate_id)
    report: dict[str, Any] = {
        "contract_version": "egab.cmapss_fd002_replication_analysis.v1",
        "status": "complete",
        "replicate": current,
    }
    if replicate_id == 2:
        passed = (
            current["direction_pass"]
            and current["all_candidates_valid"]
            and current["all_traces_valid"]
        )
        gate = {
            "contract_version": "egab.cmapss_fd002_replicate_2_gate.v1",
            "decision": "continue_to_replicate_3" if passed else "stop_inconclusive",
            "hidden_evaluation_performed": False,
            "checks": {
                "literature_beats_every_control": current["direction_pass"],
                "all_candidates_valid": current["all_candidates_valid"],
                "all_traces_valid": current["all_traces_valid"],
            },
        }
        atomic_write_json(root / "REPLICATE_2_GATE.json", gate)
        report["gate"] = gate
    elif replicate_id == 3:
        if pilot_root is None:
            raise ValueError("pilot_root is required for the three-replicate aggregate")
        replicate_2 = _replicate(root, 2)
        pilot = _load(pilot_root.expanduser().resolve() / "DEVELOPMENT_PILOT_ANALYSIS.json")
        pilot_best = pilot["best_public_rmse"]
        pilot_wins = all(
            float(pilot_best["LITERATURE_PRIOR"]) < float(pilot_best[arm])
            for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR")
        )
        deltas = [
            float(pilot_best["LITERATURE_PRIOR"]) - float(pilot_best["NATIVE"]),
            float(replicate_2["literature_minus_native_rmse"]),
            float(current["literature_minus_native_rmse"]),
        ]
        wins = [pilot_wins, replicate_2["direction_pass"], current["direction_pass"]]
        valid = (
            replicate_2["all_candidates_valid"]
            and current["all_candidates_valid"]
            and replicate_2["all_traces_valid"]
            and current["all_traces_valid"]
        )
        fd004 = sum(wins) >= 2 and sum(deltas) / len(deltas) < 0 and valid
        aggregate = {
            "replicate_count": 3,
            "literature_wins_every_control": wins,
            "literature_minus_native_rmse": deltas,
            "mean_literature_minus_native_rmse": sum(deltas) / len(deltas),
            "decision": "proceed_to_fd004" if fd004 else "stop_inconclusive",
            "statistical_claim_supported": False,
            "reason": "Three development replicates can gate FD004 but cannot establish significance.",
        }
        atomic_write_json(root / "THREE_REPLICATE_ANALYSIS.json", aggregate)
        report["aggregate"] = aggregate
    atomic_write_json(root / f"REPLICATE_{replicate_id}_ANALYSIS.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--replicate-id", required=True, type=int)
    parser.add_argument("--pilot-root", type=Path)
    args = parser.parse_args(argv)
    report = analyze(
        experiment_root=args.experiment_root,
        replicate_id=args.replicate_id,
        pilot_root=args.pilot_root,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
