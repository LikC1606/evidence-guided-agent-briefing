#!/usr/bin/env python3
"""Audit the frozen C-MAPSS FD002 matched fixed-prior development pilot."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


ARM_ORDER = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _cell_rows(root: Path, execution: dict[str, Any]) -> list[dict[str, object]]:
    expected_hash = execution["evaluator_sha256"][
        "anon-sequential-horizon-fd2-v0"
    ]
    rows: list[dict[str, object]] = []
    for cell in sorted((root / "campaigns" / "development").glob("cell-*")):
        status_path = cell / "cell_status.json"
        if not status_path.is_file():
            continue
        status = _load(status_path)
        arm = str(status.get("arm") or "")
        if arm not in ARM_ORDER or status.get("counted") is not True:
            continue
        if status.get("status") != "complete":
            raise ValueError(f"incomplete counted cell: {cell}")
        round_rows: list[dict[str, object]] = []
        for round_index in status["completed_rounds"]:
            frozen = cell / "rounds" / f"round_{int(round_index):03d}"
            report = _load(frozen / "fixed_prior_agent_round_status.json")
            hypothesis = _load(frozen / "scientific_hypothesis.json")
            trace = _load(frozen / "evidence_use_trace.json")
            metrics = _load(
                cell / "evaluations" / f"round_{int(round_index):03d}" / "metrics.json"
            )
            selection = report["public_selection"]
            if metrics.get("evaluator_sha256") != expected_hash:
                raise ValueError(f"evaluator hash mismatch: {cell} round {round_index}")
            if metrics.get("split") != "public" or metrics.get("status") != "ok":
                raise ValueError(f"non-public or invalid metrics: {cell} round {round_index}")
            if not math.isclose(
                float(metrics["rmse"]),
                float(selection["final_metric"]),
                rel_tol=0.0,
                abs_tol=0.0,
            ):
                raise ValueError(f"final metric mismatch: {cell} round {round_index}")
            round_rows.append(
                {
                    "round": int(round_index),
                    "hypothesis_id": hypothesis["hypothesis_id"],
                    "statement": hypothesis["statement"],
                    "candidate_rmse": float(selection["candidate_metric"]),
                    "final_rmse": float(selection["final_metric"]),
                    "candidate_valid": bool(selection["candidate_valid"]),
                    "candidate_promoted": bool(selection["candidate_promoted"]),
                    "startup_context_injected": bool(
                        report["startup_context_injected"]
                    ),
                    "prior_decision": trace["prior_decision"],
                    "retrieval_decision": trace["retrieval_decision"],
                    "property_ids_used": trace["property_ids_used"],
                    "citation_count": len(trace["citations"]),
                    "metric": {
                        "rmse": float(metrics["rmse"]),
                        "mae": float(metrics["mae"]),
                        "nasa_score": float(metrics["nasa_score"]),
                        "r2": float(metrics["r2"]),
                    },
                    "trace_valid": not report.get("errors")
                    and report.get("tool_audit", {}).get("status") == "ok",
                }
            )
        rows.append(
            {
                "arm": arm,
                "replicate_id": status["replicate_id"],
                "best_public_rmse": float(status["last_metric"]),
                "rounds": round_rows,
            }
        )
    if {str(row["arm"]) for row in rows} != set(ARM_ORDER):
        raise ValueError("the matched five-arm pilot is incomplete")
    return sorted(rows, key=lambda row: ARM_ORDER.index(str(row["arm"])))


def analyze(root: Path) -> dict[str, object]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    protocol = _load(experiment / "DEVELOPMENT_PROTOCOL.json")
    rows = _cell_rows(experiment, execution)
    baseline = float(execution["baseline_metric"]["anon-sequential-horizon-fd2-v0"])
    by_arm = {str(row["arm"]): row for row in rows}
    best = {arm: float(by_arm[arm]["best_public_rmse"]) for arm in ARM_ORDER}
    improvement = {arm: baseline - value for arm, value in best.items()}
    literature_relative = 100.0 * improvement["LITERATURE_PRIOR"] / baseline
    all_rounds = [round_row for row in rows for round_row in row["rounds"]]
    one_shot_checks = {
        arm: [
            bool(round_row["startup_context_injected"])
            == (arm != "NATIVE" and int(round_row["round"]) == 1)
            for round_row in by_arm[arm]["rounds"]
        ]
        for arm in ARM_ORDER
    }
    literature_round_one = by_arm["LITERATURE_PRIOR"]["rounds"][0]
    gates = {
        "literature_beats_native": best["LITERATURE_PRIOR"] < best["NATIVE"],
        "literature_beats_evidence_only": (
            best["LITERATURE_PRIOR"] < best["EVIDENCE_ONLY"]
        ),
        "literature_beats_uniform": (
            best["LITERATURE_PRIOR"] < best["UNIFORM_PRIOR"]
        ),
        "literature_minimum_effect": (
            improvement["LITERATURE_PRIOR"]
            >= float(protocol["minimum_effect"]["absolute_public_rmse"])
        ),
        "permuted_does_not_reproduce_full_gain": (
            best["PERMUTED_PRIOR"] > best["LITERATURE_PRIOR"]
        ),
        "literature_used_frozen_factor": (
            literature_round_one["prior_decision"] == "used"
            and literature_round_one["property_ids_used"]
            == ["P_regime_baseline_shift"]
        ),
        "literature_cited_frozen_evidence": (
            literature_round_one["retrieval_decision"] == "used"
            and int(literature_round_one["citation_count"]) >= 1
            and bool(literature_round_one["trace_valid"])
        ),
        "all_candidates_valid": all(
            bool(round_row["candidate_valid"]) for round_row in all_rounds
        ),
        "one_shot_context_contract": all(
            all(values) for values in one_shot_checks.values()
        ),
    }
    probability_values = _load(
        experiment
        / "arms"
        / "anon-sequential-horizon-fd2-v0"
        / "LITERATURE_PRIOR"
        / "task_start_prior.json"
    )["factors"]
    probability_spread = max(
        float(row["probability_true"]) for row in probability_values
    ) - min(float(row["probability_true"]) for row in probability_values)
    result: dict[str, object] = {
        "contract_version": "egab.cmapss_fd002_development_analysis.v1",
        "status": "promising_development_signal" if all(gates.values()) else "inconclusive",
        "counted": True,
        "development_only": True,
        "hidden_evaluation_performed": False,
        "replicate_count_per_arm": 1,
        "round_count_per_arm": 2,
        "primary_metric": "public_rmse",
        "metric_direction": "decrease",
        "starter_public_rmse": baseline,
        "best_public_rmse": best,
        "absolute_improvement_vs_starter": improvement,
        "literature_relative_improvement_percent": literature_relative,
        "literature_minus_permuted_rmse": (
            best["LITERATURE_PRIOR"] - best["PERMUTED_PRIOR"]
        ),
        "valid_candidate_rate": sum(
            bool(round_row["candidate_valid"]) for round_row in all_rounds
        )
        / len(all_rounds),
        "gates": gates,
        "one_shot_checks": one_shot_checks,
        "probability_binding_assessment": {
            "status": "inconclusive",
            "reason": (
                "The two positive probabilities differ by only "
                f"{probability_spread:.6f}; permutation preserved the same preferred "
                "regime mechanism, so this arm is a weak binding negative control."
            ),
        },
        "claim_update": {
            "supported": (
                "A source-grounded one-shot startup prior produced a larger public RMSE "
                "improvement than Native, evidence-only, uniform, and permuted controls in "
                "one FD002 development replicate."
            ),
            "not_supported_yet": (
                "General efficacy, probability-to-factor binding, statistical reliability, "
                "and hidden-task generalization."
            ),
        },
        "next_action": (
            "Replicate the five-arm FD002 development block before touching reserved FD004; "
            "do not inspect FD002 hidden labels yet."
        ),
        "cells": rows,
    }
    atomic_write_json(experiment / "DEVELOPMENT_PILOT_ANALYSIS.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment_root", type=Path)
    args = parser.parse_args(argv)
    report = analyze(args.experiment_root)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0 if report["status"] == "promising_development_signal" else 1


if __name__ == "__main__":
    raise SystemExit(main())
