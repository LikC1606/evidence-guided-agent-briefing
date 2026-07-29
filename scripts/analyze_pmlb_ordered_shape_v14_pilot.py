#!/usr/bin/env python3
"""Analyze the public-only discordant V14 ordered-shape mechanism pilot."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_pmlb_ordered_shape_v14_pilot import (
    _cell,
    _cell_root,
    _effective_attempt,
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


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is not finite")
    return number


def _ordered_shape_hypothesis(hypothesis: dict[str, Any]) -> bool:
    positive_text = " ".join(
        str(hypothesis.get(field) or "").casefold()
        for field in ("statement", "mechanism", "isolation_reason")
    )
    return "level-relative" in positive_text and any(
        term in positive_text
        for term in ("ordered-shape", "ordered-excursion", "coordinate order is a trace")
    )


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
        attempt = _effective_attempt(root, order)
        cell = _cell(row, contract, attempt=attempt)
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
                "attempt": attempt,
                "startup_seed": report["startup_seed"],
                "startup_audit_sha256": report["startup_draw_sha256"],
                "common_random_number": audit_factor["common_random_number"],
                "common_draw_sha256": audit_factor["draw_sha256"],
                "sampled_state": sampled_state,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "ordered_shape_hypothesis": _ordered_shape_hypothesis(hypothesis),
                "prior_decision": trace["prior_decision"],
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_roc_auc": _finite(
                    selection["candidate_metric"], label="candidate metric"
                ),
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "final_public_roc_auc": _finite(
                    selection["final_metric"], label="final metric"
                ),
                "baseline_public_roc_auc": cell.baseline_metric,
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
                "paired_candidate_auc_delta": round(
                    float(literature["candidate_public_roc_auc"])
                    - float(uniform["candidate_public_roc_auc"]),
                    12,
                ),
                "uniform_final_public_roc_auc": uniform["final_public_roc_auc"],
                "literature_final_public_roc_auc": literature[
                    "final_public_roc_auc"
                ],
                "paired_final_auc_delta": round(
                    float(literature["final_public_roc_auc"])
                    - float(uniform["final_public_roc_auc"]),
                    12,
                ),
                "literature_gain_over_baseline": round(
                    float(literature["final_public_roc_auc"])
                    - float(literature["baseline_public_roc_auc"]),
                    12,
                ),
            }
        )
    mechanism_gate = all(
        pair["uniform_state"] == "false"
        and pair["literature_state"] == "true"
        and pair["uniform_ordered_shape_hypothesis"] is False
        and pair["literature_ordered_shape_hypothesis"] is True
        and float(pair["paired_candidate_auc_delta"]) > 0.0
        for pair in pairs
    )
    result: dict[str, object] = {
        "contract_version": "egab.pmlb_ordered_shape_v14_pilot_analysis.v1",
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
        "literature_ordered_shape_hits": sum(
            row["literature_ordered_shape_hypothesis"] is True for row in pairs
        ),
        "uniform_ordered_shape_hits": sum(
            row["uniform_ordered_shape_hypothesis"] is True for row in pairs
        ),
        "invalid_cell_count": sum(not bool(row["candidate_valid"]) for row in cells),
        "hidden_metrics_used": False,
        "claim_boundary": (
            "Supports the probability-to-state-to-open-hypothesis mechanism on two "
            "selected discordant public blocks; does not estimate the marginal average "
            "treatment effect and is not paper-confirmatory evidence."
        ),
        "next_action": (
            "run_all_six_frozen_crn_replicates_public_only"
            if mechanism_gate
            else "stop_and_diagnose_failed_mechanism_link"
        ),
    }
    atomic_write_json(destination, result)
    return result


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 Ordered-Shape Discordant Pilot",
        "",
        f"Status: **{report['status']}**",
        "",
        "| Task | Uniform state | Literature state | Uniform candidate AUC | Literature candidate AUC | Paired delta | Final delta |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for row in report["pairs"]:
        lines.append(
            f"| {row['task_id']} | {row['uniform_state']} | {row['literature_state']} | "
            f"{row['uniform_candidate_public_roc_auc']:.6f} | "
            f"{row['literature_candidate_public_roc_auc']:.6f} | "
            f"{row['paired_candidate_auc_delta']:+.6f} | "
            f"{row['paired_final_auc_delta']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            f"- Mean paired raw-candidate AUC delta: `{report['mean_paired_candidate_auc_delta']:+.6f}`.",
            f"- Literature candidate wins: `{report['literature_candidate_wins']}/{report['paired_block_count']}`.",
            f"- Ordered-shape hypothesis hits: Literature `{report['literature_ordered_shape_hits']}`, Uniform `{report['uniform_ordered_shape_hits']}`.",
            f"- Invalid cells: `{report['invalid_cell_count']}`; hidden metrics used: `{str(report['hidden_metrics_used']).lower()}`.",
            "",
            report["claim_boundary"],
            "",
            f"Next action: `{report['next_action']}`.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    report = analyze(pilot_root=args.pilot_root, output=args.output)
    if args.markdown is not None:
        markdown = args.markdown.expanduser().resolve()
        if markdown.exists():
            raise FileExistsError(markdown)
        markdown.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["mechanism_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
