#!/usr/bin/env python3
"""Apply the narrow predictive-state trace-validator erratum to the PMLB run."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_pmlb_gametes_fresh_state_deepscientist import (
    OUTPUT_NAME as FROZEN_ANALYSIS_NAME,
    _gate,
)
from scripts.evidence_use_contracts import (
    validate_evidence_use_trace,
    validate_scientific_hypothesis,
)
from scripts.run_fixed_prior_agent_round import _condition_evidence_packet
from scripts.run_pmlb_gametes_fresh_state_deepscientist import (
    CONTRACT_NAME,
    FACTOR_ID,
    TASK_ID,
    _cell,
    _cell_root,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


OUTPUT_NAME = "PMLB_GAMETES_FRESH_STATE_AUDIT_ERRATUM.json"
MARKDOWN_NAME = "PMLB_GAMETES_FRESH_STATE_AUDIT_ERRATUM.md"
KNOWN_ANALYZER_ERRORS = {
    "invalid latent scientific prior contract",
    "evidence-use trace references unavailable latent properties",
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def narrow_erratum_applicable(cells: object) -> bool:
    return (
        bool(cells)
        and isinstance(cells, list)
        and all(
            isinstance(cell, dict)
            and set(cell.get("trace_errors", [])) == KNOWN_ANALYZER_ERRORS
            and cell.get("execution_audit_passed") is True
            for cell in cells
        )
    )


def _metric_surface(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "pairs": report["pairs"],
        "stratum_mean_deltas": report["stratum_mean_deltas"],
        "weighted_literature_minus_uniform_system_utility_roc_auc": report[
            "weighted_literature_minus_uniform_system_utility_roc_auc"
        ],
        "discordant_literature_minus_uniform_system_utility_roc_auc": report[
            "discordant_literature_minus_uniform_system_utility_roc_auc"
        ],
        "invalid_or_failed": report["invalid_or_failed"],
    }


def audit(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    frozen_path = root / FROZEN_ANALYSIS_NAME
    frozen = _load(frozen_path)
    if (
        frozen.get("status") != "public_gate_failed"
        or frozen.get("all_audits_passed") is not False
        or frozen.get("hidden_metrics_used") is not False
    ):
        raise ValueError("frozen PMLB analysis is not the expected audit-only failure")
    frozen_cells = frozen.get("cells")
    rows = contract.get("rows")
    if not isinstance(frozen_cells, list) or not isinstance(rows, list):
        raise ValueError("frozen cells or contract rows are missing")
    by_order = {int(cell["order"]): cell for cell in frozen_cells}
    if set(by_order) != {int(row["order"]) for row in rows}:
        raise ValueError("frozen analysis and contract order sets differ")
    if not narrow_erratum_applicable(frozen_cells):
        raise ValueError("analysis contains an error outside the narrow erratum")

    corrected_cells: list[dict[str, Any]] = []
    trace_audits: list[dict[str, Any]] = []
    for row in rows:
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        round_root = cell_root / "rounds" / "round_001"
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        state_card = _load(
            cell_root / "controller_private" / "predictive_state_card.json"
        )
        prior = _load(root / "arms" / TASK_ID / cell.arm / "task_start_prior.json")
        packet = _load(root / "arms" / TASK_ID / cell.arm / "evidence_packet.json")
        conditioned_packet = _condition_evidence_packet(packet, state_card)
        errors = validate_scientific_hypothesis(
            hypothesis,
            task_id=TASK_ID,
            round_index=1,
            allowed_edit_surface=["method.py"],
        )
        errors.extend(
            validate_evidence_use_trace(
                trace,
                hypothesis=hypothesis,
                latent_prior=prior,
                retrieval_results=conditioned_packet,
                task_id=TASK_ID,
                round_index=1,
                arm=cell.arm,
            )
        )
        corrected = copy.deepcopy(by_order[order])
        corrected["trace_valid"] = not errors
        corrected["trace_errors"] = errors
        corrected_cells.append(corrected)
        trace_audits.append(
            {
                "order": order,
                "arm": cell.arm,
                "replicate_id": cell.seed,
                "sampled_state": row["expected_sampled_state"],
                "predictive_prior_contract": prior["contract_version"],
                "state_card_contract": state_card["contract_version"],
                "trace_contract": trace["contract_version"],
                "factor_id": FACTOR_ID,
                "trace_errors": errors,
                "passed": not errors,
            }
        )
    all_audits_passed = all(
        cell["execution_audit_passed"] and cell["trace_valid"]
        for cell in corrected_cells
    )
    counts = frozen["invalid_or_failed"]
    corrected_gate = _gate(
        weighted_utility_delta=float(
            frozen["weighted_literature_minus_uniform_system_utility_roc_auc"]
        ),
        discordant_utility_delta=float(
            frozen["discordant_literature_minus_uniform_system_utility_roc_auc"]
        ),
        literature_invalid_or_failed=int(counts["LITERATURE_PRIOR"]),
        uniform_invalid_or_failed=int(counts["UNIFORM_PRIOR"]),
        all_audits_passed=all_audits_passed,
    )
    metric_surface = _metric_surface(frozen)
    report = {
        "contract_version": "egab.pmlb_gametes_fresh_state_audit_erratum.v1",
        "status": (
            "public_gate_passed_after_audit_erratum"
            if corrected_gate["passed"]
            else "public_gate_failed_after_audit_erratum"
        ),
        "decision": (
            "freeze_second_framework_and_hidden_block"
            if corrected_gate["passed"]
            else "stop_and_report_negative_prospective_replication"
        ),
        "correction_scope": (
            "Replace only the trace validator latent_prior argument with the frozen "
            "predictive-prior card. Retain the predictive-state card for sampled-state "
            "and evidence-conditioning audits."
        ),
        "correction_discovered_after_public_outcomes": True,
        "confirmatory_claim_allowed": False,
        "hidden_evaluation_allowed": False,
        "frozen_analysis_path": str(frozen_path),
        "frozen_analysis_sha256": _sha256(frozen_path),
        "frozen_analyzer_sha256": contract["analyzer_script_sha256"],
        "original_gate": frozen["gate"],
        "corrected_gate": corrected_gate,
        "metric_surface": metric_surface,
        "metric_surface_sha256": _canonical_sha256(metric_surface),
        "metrics_recomputed_or_changed": False,
        "all_corrected_trace_audits_passed": all(row["passed"] for row in trace_audits),
        "corrected_cells": corrected_cells,
        "trace_audits": trace_audits,
    }
    atomic_write_json(root / OUTPUT_NAME, report)
    lines = [
        "# Fresh PMLB GAMETES Audit Erratum",
        "",
        f"Status: **{report['status']}**.",
        "",
        "The frozen analyzer passed the sampled-state card to a validator that accepts "
        "the original predictive-prior card. This erratum changes only that validator "
        "input and preserves every frozen metric.",
        "",
        f"- Corrected trace audits: `{sum(row['passed'] for row in trace_audits)}/12` passed.",
        "- Weighted Literature-minus-Uniform utility: "
        f"`{metric_surface['weighted_literature_minus_uniform_system_utility_roc_auc']:+.6f}`.",
        "- Discordant Literature-minus-Uniform utility: "
        f"`{metric_surface['discordant_literature_minus_uniform_system_utility_roc_auc']:+.6f}`.",
        "",
        "The audit correction does not change the negative public gate decision.",
        "",
    ]
    (root / MARKDOWN_NAME).write_text("\n".join(lines), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = audit(experiment_root=args.experiment_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
