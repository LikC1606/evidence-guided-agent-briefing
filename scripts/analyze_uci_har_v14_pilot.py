#!/usr/bin/env python3
"""Analyze the public-only discordant UCI HAR V14 mechanism pilot."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_uci_har_v14_pilot import _cell, _cell_root, _load
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is not finite")
    return number


def _signal_structure_hypothesis(hypothesis: dict[str, Any]) -> bool:
    text = " ".join(
        str(hypothesis.get(field) or "").casefold()
        for field in ("statement", "mechanism", "isolation_reason")
    )
    channel = any(
        term in text
        for term in ("channel", "axis", "triaxial", "three contiguous", "128-sample")
    )
    dynamics = any(
        term in text
        for term in (
            "frequency",
            "spectral",
            "fft",
            "temporal",
            "derivative",
            "magnitude",
            "autocorrelation",
        )
    )
    return channel and dynamics


def analyze(*, pilot_root: Path, output: Path) -> dict[str, object]:
    root = pilot_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    contract = _load(root / "PILOT_CONTRACT.json")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("analysis requires a public-only pilot")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("discordant pilot requires four cells")

    cells: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("pilot row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if status.get("status") != "complete" or status.get("completed_rounds") != [1]:
            raise ValueError(f"pilot cell is incomplete: order {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(
            cell_root / "controller_private" / "startup_predictive_state_audit.json"
        )
        card_errors = validate_predictive_state_card(card)
        audit_errors = validate_predictive_state_audit(audit, state_card=card)
        if card_errors or audit_errors:
            raise ValueError("; ".join([*card_errors, *audit_errors]))
        factor = card["factors"][0]
        audit_factor = audit["factors"][0]
        sampled_state = str(factor["sampled_state"])
        if sampled_state != row["expected_sampled_state"]:
            raise ValueError(f"sampled state mismatch: order {order}")
        if not math.isclose(
            float(audit_factor["common_random_number"]),
            float(row["common_random_number"]),
            rel_tol=0.0,
            abs_tol=1e-15,
        ):
            raise ValueError(f"frozen common random number mismatch: order {order}")
        selection = report.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError(f"public selection is missing: order {order}")
        if trace.get("prior_decision") != "used" or trace.get("property_ids_used") != [
            "P001"
        ]:
            raise ValueError(f"state card was not used: order {order}")
        cells.append(
            {
                "order": order,
                "task_id": cell.task_id,
                "arm": cell.arm,
                "replicate_id": cell.seed,
                "startup_seed": report["startup_seed"],
                "common_random_number": audit_factor["common_random_number"],
                "common_draw_sha256": audit_factor["draw_sha256"],
                "sampled_state": sampled_state,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "signal_structure_hypothesis": _signal_structure_hypothesis(hypothesis),
                "prior_decision": trace["prior_decision"],
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_macro_roc_auc": _finite(
                    selection["candidate_metric"], label="candidate metric"
                ),
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "final_public_macro_roc_auc": _finite(
                    selection["final_metric"], label="final metric"
                ),
                "baseline_public_macro_roc_auc": cell.baseline_metric,
                "input_tokens": int(report["usage"]["input_tokens"]),
                "output_tokens": int(report["usage"]["output_tokens"]),
                "hidden_metric_used": False,
            }
        )

    pairs: list[dict[str, object]] = []
    for task_id in contract["task_ids"]:
        task_cells = {row["arm"]: row for row in cells if row["task_id"] == task_id}
        if set(task_cells) != {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
            raise ValueError(f"task does not have one paired arm block: {task_id}")
        uniform = task_cells["UNIFORM_PRIOR"]
        literature = task_cells["LITERATURE_PRIOR"]
        if uniform["startup_seed"] != literature["startup_seed"]:
            raise ValueError(f"paired startup seed mismatch: {task_id}")
        if uniform["common_draw_sha256"] != literature["common_draw_sha256"]:
            raise ValueError(f"paired common draw mismatch: {task_id}")
        pairs.append(
            {
                "task_id": task_id,
                "replicate_id": uniform["replicate_id"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_signal_structure_hypothesis": uniform[
                    "signal_structure_hypothesis"
                ],
                "literature_signal_structure_hypothesis": literature[
                    "signal_structure_hypothesis"
                ],
                "uniform_candidate_public_macro_roc_auc": uniform[
                    "candidate_public_macro_roc_auc"
                ],
                "literature_candidate_public_macro_roc_auc": literature[
                    "candidate_public_macro_roc_auc"
                ],
                "paired_candidate_auc_delta": round(
                    float(literature["candidate_public_macro_roc_auc"])
                    - float(uniform["candidate_public_macro_roc_auc"]),
                    12,
                ),
                "uniform_final_public_macro_roc_auc": uniform[
                    "final_public_macro_roc_auc"
                ],
                "literature_final_public_macro_roc_auc": literature[
                    "final_public_macro_roc_auc"
                ],
                "paired_final_auc_delta": round(
                    float(literature["final_public_macro_roc_auc"])
                    - float(uniform["final_public_macro_roc_auc"]),
                    12,
                ),
            }
        )
    mechanism_gate = all(
        pair["uniform_state"] == "false"
        and pair["literature_state"] == "true"
        and pair["uniform_signal_structure_hypothesis"] is False
        and pair["literature_signal_structure_hypothesis"] is True
        and float(pair["paired_candidate_auc_delta"]) > 0.0
        for pair in pairs
    )
    result: dict[str, object] = {
        "contract_version": "egab.uci_har_v14_pilot_analysis.v1",
        "status": "mechanism_gate_passed" if mechanism_gate else "mechanism_gate_failed",
        "tier": "auxiliary_development_mechanism_pilot",
        "primary_endpoint": contract["primary_endpoint"],
        "mechanism_gate_passed": mechanism_gate,
        "task_count": len(pairs),
        "paired_block_count": len(pairs),
        "cells": cells,
        "pairs": pairs,
        "mean_paired_candidate_auc_delta": round(
            sum(float(row["paired_candidate_auc_delta"]) for row in pairs) / len(pairs),
            12,
        ),
        "literature_candidate_wins": sum(
            float(row["paired_candidate_auc_delta"]) > 0.0 for row in pairs
        ),
        "literature_signal_structure_hits": sum(
            row["literature_signal_structure_hypothesis"] is True for row in pairs
        ),
        "uniform_signal_structure_hits": sum(
            row["uniform_signal_structure_hypothesis"] is True for row in pairs
        ),
        "invalid_cell_count": sum(not bool(row["candidate_valid"]) for row in cells),
        "hidden_metrics_used": False,
        "claim_boundary": (
            "This selected discordant public pilot tests the probability-to-state-to-"
            "open-hypothesis mechanism. It does not estimate the marginal treatment effect."
        ),
        "next_action": (
            "run_all_six_frozen_crn_replicates_public_only"
            if mechanism_gate
            else "stop_and_diagnose_failed_mechanism_link"
        ),
    }
    atomic_write_json(destination, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(pilot_root=args.pilot_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["mechanism_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
