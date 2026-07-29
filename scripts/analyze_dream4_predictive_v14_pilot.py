#!/usr/bin/env python3
"""Analyze the excluded DREAM4 V14 discordant development pilot."""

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

from scripts.run_dream4_predictive_v14_pilot import CONTRACT_NAME, _cell, _cell_root, _load
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def _hypothesis_text(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True).lower()


def analyze(*, pilot_root: Path, output: Path) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    cells: list[dict[str, Any]] = []
    for row in contract["rows"]:
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        report = _load(cell_root / "rounds" / "round_001" / "agent_report.json")
        hypothesis = _load(
            cell_root / "rounds" / "round_001" / "scientific_hypothesis.json"
        )
        trace = _load(cell_root / "rounds" / "round_001" / "evidence_use_trace.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(cell_root / "controller_private" / "predictive_state_audit.json")
        errors = [
            *validate_predictive_state_card(card),
            *validate_predictive_state_audit(audit, state_card=card),
        ]
        if status.get("status") != "complete":
            errors.append("cell_not_complete")
        sampled_state = str(card["factors"][0]["sampled_state"])
        if sampled_state != row["expected_sampled_state"]:
            errors.append("sampled_state_mismatch")
        selection = report.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError("DREAM4 pilot public selection is missing")
        candidate = _finite(selection.get("candidate_metric"), label="candidate AUPRC")
        final = _finite(selection.get("final_metric"), label="final AUPRC")
        hidden_used = bool(
            report.get("hidden_metric_available")
            or report.get("hidden_metrics_used")
            or report.get("phase") == "confirmatory"
        )
        if hidden_used:
            errors.append("hidden_metric_used")
        trace_text = _hypothesis_text(trace)
        if "p001" not in trace_text:
            errors.append("state_card_not_traced")
        text = _hypothesis_text(hypothesis)
        nonlinear = any(
            token in text
            for token in ("nonlinear", "extra", "forest", "tree", "interaction")
        )
        cells.append(
            {
                "arm": row["arm"],
                "sampled_state": sampled_state,
                "candidate_public_auprc": candidate,
                "final_public_auprc": final,
                "candidate_valid": not errors,
                "errors": errors,
                "hypothesis_sha256": canonical_sha256(hypothesis),
                "nonlinear_hypothesis": nonlinear,
                "hidden_metric_used": hidden_used,
            }
        )
    by_arm = {row["arm"]: row for row in cells}
    if set(by_arm) != {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
        raise ValueError("DREAM4 pilot arm set is incomplete")
    uniform = by_arm["UNIFORM_PRIOR"]
    literature = by_arm["LITERATURE_PRIOR"]
    candidate_delta = (
        literature["candidate_public_auprc"] - uniform["candidate_public_auprc"]
    )
    final_delta = literature["final_public_auprc"] - uniform["final_public_auprc"]
    distinct = literature["hypothesis_sha256"] != uniform["hypothesis_sha256"]
    gate = bool(
        all(row["candidate_valid"] for row in cells)
        and distinct
        and candidate_delta > 0.0
        and literature["nonlinear_hypothesis"]
    )
    result = {
        "contract_version": "egab.dream4_predictive_v14_pilot_analysis.v1",
        "status": "mechanism_gate_passed" if gate else "mechanism_gate_failed",
        "task_id": contract["task_id"],
        "framework": contract["framework"],
        "cell_count": len(cells),
        "candidate_public_auprc_delta": candidate_delta,
        "final_public_auprc_delta": final_delta,
        "hypotheses_distinct": distinct,
        "literature_nonlinear_hypothesis": literature["nonlinear_hypothesis"],
        "hidden_metrics_used": any(row["hidden_metric_used"] for row in cells),
        "mechanism_gate_passed": gate,
        "cells": cells,
        "source_contract_sha256": hashlib.sha256(
            (root / CONTRACT_NAME).read_bytes()
        ).hexdigest(),
        "next_action": (
            "freeze_and_run_two_task_public_confirmatory_block"
            if gate
            else "stop_and_reassess_state_semantics_without_using_reserved_tasks"
        ),
    }
    atomic_write_json(destination, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    result = analyze(pilot_root=args.pilot_root, output=args.output)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
