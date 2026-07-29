#!/usr/bin/env python3
"""Analyze the V14 DeepScientist discordant framework-transfer pilot."""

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

from scripts.analyze_pmlb_ordered_shape_v14_pilot import _ordered_shape_hypothesis
from scripts.run_pmlb_ordered_shape_v14_deepscientist_pilot import (
    PILOT_NAME,
    PILOT_VERSION,
    _cell,
    _cell_root,
)
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is not finite")
    return number


def analyze(*, pilot_root: Path, output: Path) -> dict[str, object]:
    root = pilot_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    contract = _load(root / PILOT_NAME)
    if contract.get("contract_version") != PILOT_VERSION:
        raise ValueError("unsupported DeepScientist pilot contract")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist analyzer changed after freeze")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist pilot analysis requires public-only cells")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("DeepScientist pilot requires four cells")

    cells: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("DeepScientist pilot row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if status.get("status") != "complete" or status.get("completed_rounds") != [1]:
            raise ValueError(f"incomplete DeepScientist pilot cell: {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        evaluation = _load(round_root / "evaluation.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(
            cell_root / "controller_private" / "startup_predictive_state_audit.json"
        )
        errors = [
            *validate_predictive_state_card(card),
            *validate_predictive_state_audit(audit, state_card=card),
        ]
        if errors:
            raise ValueError("; ".join(errors))
        sampled_state = str(card["factors"][0]["sampled_state"])
        audit_factor = audit["factors"][0]
        if sampled_state != row["expected_sampled_state"]:
            raise ValueError(f"sampled state mismatch: {order}")
        if audit_factor["draw_sha256"] != row["draw_sha256"]:
            raise ValueError(f"frozen DeepScientist draw mismatch: {order}")
        setup = report.get("deepscientist_setup")
        stages = report.get("stages")
        metrics = evaluation.get("metrics")
        if (
            report.get("framework") != "deepscientist"
            or not isinstance(setup, dict)
            or setup.get("status") != "ok"
            or setup.get("profile") != "egab-startup-prior-research"
            or setup.get("workspace_mode") != "copilot"
            or not isinstance(stages, list)
            or len(stages) != 2
            or any(stage.get("return_code") != 0 for stage in stages)
        ):
            raise ValueError(f"real DeepScientist execution contract failed: {order}")
        if (
            evaluation.get("phase") != "development"
            or not isinstance(metrics, dict)
            or metrics.get("split") != "public"
        ):
            raise ValueError(f"non-public DeepScientist evaluation: {order}")
        if (
            report.get("proposal_space") != "open"
            or report.get("online_prior_update") is not False
            or trace.get("prior_decision") != "used"
            or trace.get("property_ids_used") != ["P001"]
        ):
            raise ValueError(f"DeepScientist mechanism contract failed: {order}")
        selection = report.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError(f"DeepScientist public selection missing: {order}")
        cells.append(
            {
                "order": order,
                "task_id": cell.task_id,
                "arm": cell.arm,
                "replicate_id": cell.seed,
                "sampled_state": sampled_state,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "ordered_shape_hypothesis": _ordered_shape_hypothesis(hypothesis),
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_roc_auc": _finite(
                    selection["candidate_metric"], label="candidate AUC"
                ),
                "final_public_roc_auc": _finite(
                    selection["final_metric"], label="final AUC"
                ),
                "deepscientist_profile": setup["profile"],
                "deepscientist_workspace_mode": setup["workspace_mode"],
                "input_tokens": int(report["usage"]["input_tokens"]),
                "output_tokens": int(report["usage"]["output_tokens"]),
                "evaluation_split": metrics["split"],
                "hidden_metric_used": False,
            }
        )

    pairs: list[dict[str, object]] = []
    for task_id in contract["task_ids"]:
        by_arm = {cell["arm"]: cell for cell in cells if cell["task_id"] == task_id}
        if set(by_arm) != {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
            raise ValueError(f"incomplete DeepScientist arm pair: {task_id}")
        uniform = by_arm["UNIFORM_PRIOR"]
        literature = by_arm["LITERATURE_PRIOR"]
        pairs.append(
            {
                "task_id": task_id,
                "replicate_id": uniform["replicate_id"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_ordered_shape_hypothesis": uniform[
                    "ordered_shape_hypothesis"
                ],
                "literature_ordered_shape_hypothesis": literature[
                    "ordered_shape_hypothesis"
                ],
                "uniform_candidate_public_roc_auc": uniform[
                    "candidate_public_roc_auc"
                ],
                "literature_candidate_public_roc_auc": literature[
                    "candidate_public_roc_auc"
                ],
                "candidate_auc_delta": float(literature["candidate_public_roc_auc"])
                - float(uniform["candidate_public_roc_auc"]),
                "uniform_final_public_roc_auc": uniform["final_public_roc_auc"],
                "literature_final_public_roc_auc": literature[
                    "final_public_roc_auc"
                ],
                "final_auc_delta": float(literature["final_public_roc_auc"])
                - float(uniform["final_public_roc_auc"]),
            }
        )
    gate = all(
        pair["uniform_state"] == "false"
        and pair["literature_state"] == "true"
        and pair["uniform_ordered_shape_hypothesis"] is False
        and pair["literature_ordered_shape_hypothesis"] is True
        and float(pair["candidate_auc_delta"]) > 0.0
        for pair in pairs
    ) and all(cell["candidate_valid"] for cell in cells)
    result: dict[str, object] = {
        "contract_version": "egab.pmlb_ordered_shape_v14_deepscientist_pilot_analysis.v1",
        "status": "framework_transfer_gate_passed" if gate else "framework_transfer_gate_failed",
        "framework_transfer_gate_passed": gate,
        "tier": contract["tier"],
        "task_count": len(pairs),
        "paired_block_count": len(pairs),
        "cell_count": len(cells),
        "cells": cells,
        "pairs": pairs,
        "mean_candidate_auc_delta": sum(
            float(pair["candidate_auc_delta"]) for pair in pairs
        )
        / len(pairs),
        "mean_final_auc_delta": sum(float(pair["final_auc_delta"]) for pair in pairs)
        / len(pairs),
        "invalid_cell_count": sum(not bool(cell["candidate_valid"]) for cell in cells),
        "real_deepscientist_cells": sum(
            cell["deepscientist_workspace_mode"] == "copilot" for cell in cells
        ),
        "hidden_metrics_used": False,
        "claim_boundary": (
            "This auxiliary two-pair result tests framework transfer on the same two "
            "Hill-Valley variants; it is not independent-domain or marginal-effect evidence."
        ),
        "next_action": (
            "run_full_frozen_deepscientist_crn_block"
            if gate
            else "stop_and_diagnose_framework_transfer_failure"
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
