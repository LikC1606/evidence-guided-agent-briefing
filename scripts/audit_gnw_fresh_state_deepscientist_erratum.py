#!/usr/bin/env python3
"""Apply the narrow V2 predictive-state trace-audit erratum without replacing results."""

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

from scripts.analyze_gnw_fresh_state_deepscientist import _gate
from scripts.evidence_use_contracts import (
    validate_evidence_use_trace,
    validate_scientific_hypothesis,
)
from scripts.run_fixed_prior_agent_round import _condition_evidence_packet
from scripts.run_gnw_fresh_state_deepscientist import (
    CONTRACT_NAME,
    FACTOR_ID,
    TASK_ID,
    _cell,
    _cell_root,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


FROZEN_ANALYSIS_NAME = "DEEPSCIENTIST_STATE_V2_ANALYSIS_FROZEN.json"
OUTPUT_NAME = "DEEPSCIENTIST_STATE_V2_AUDIT_ERRATUM.json"
MARKDOWN_NAME = "DEEPSCIENTIST_STATE_V2_AUDIT_ERRATUM.md"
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


def _metric_surface(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "pairs": report["pairs"],
        "stratum_mean_system_utility_deltas": report[
            "stratum_mean_system_utility_deltas"
        ],
        "natural_stratum_weighted_system_utility_delta": report[
            "natural_stratum_weighted_system_utility_delta"
        ],
        "discordant_stratum_system_utility_delta": report[
            "discordant_stratum_system_utility_delta"
        ],
        "invalid_or_failed_count_by_arm": report["invalid_or_failed_count_by_arm"],
    }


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


def audit(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    frozen_path = root / FROZEN_ANALYSIS_NAME
    frozen = _load(frozen_path)
    if (
        frozen.get("status") != "public_gate_failed"
        or frozen.get("all_execution_and_trace_audits_passed") is not False
        or frozen.get("hidden_metrics_used") is not False
    ):
        raise ValueError("frozen V2 analysis is not the expected audit-only failure")
    frozen_cells = frozen.get("cells")
    rows = contract.get("rows")
    if not isinstance(frozen_cells, list) or not isinstance(rows, list):
        raise ValueError("frozen V2 cells or contract rows are missing")
    by_order = {int(cell["order"]): cell for cell in frozen_cells}
    if set(by_order) != {int(row["order"]) for row in rows}:
        raise ValueError("frozen analysis and contract order sets differ")
    if not narrow_erratum_applicable(frozen_cells):
        raise ValueError("frozen analysis contains an error outside the narrow erratum")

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
                "original_prior_contract": prior["contract_version"],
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
    counts = frozen["invalid_or_failed_count_by_arm"]
    corrected_gate = _gate(
        weighted_utility_delta=float(
            frozen["natural_stratum_weighted_system_utility_delta"]
        ),
        discordant_utility_delta=float(
            frozen["discordant_stratum_system_utility_delta"]
        ),
        literature_invalid_or_failed=int(counts["LITERATURE_PRIOR"]),
        uniform_invalid_or_failed=int(counts["UNIFORM_PRIOR"]),
        all_audits_passed=all_audits_passed,
    )
    metric_surface = _metric_surface(frozen)
    return {
        "contract_version": "egab.gnw_fresh_state_audit_erratum.v1",
        "status": (
            "development_gate_passed_after_audit_erratum"
            if corrected_gate["passed"]
            else "development_gate_failed_after_audit_erratum"
        ),
        "decision": (
            "require_fresh_independent_replication_before_hidden_evaluation"
            if corrected_gate["passed"]
            else "stop_state_delivery_route"
        ),
        "correction_scope": (
            "Replace only the trace validator's latent_prior argument: use the frozen "
            "predictive_prior_card exactly as runtime validation did; retain the "
            "predictive_state_card for sampled-state and evidence-conditioning audits."
        ),
        "correction_discovered_after_public_outcomes": True,
        "confirmatory_claim_allowed": False,
        "hidden_evaluation_allowed": False,
        "frozen_analysis_path": str(frozen_path),
        "frozen_analysis_sha256": _sha256(frozen_path),
        "frozen_analyzer_sha256": contract["analyzer_script_sha256"],
        "original_gate": frozen["public_gate"],
        "corrected_gate": corrected_gate,
        "metric_surface": metric_surface,
        "metric_surface_sha256": _canonical_sha256(metric_surface),
        "metrics_recomputed_or_changed": False,
        "corrected_cells": corrected_cells,
        "trace_audits": trace_audits,
        "all_corrected_trace_audits_passed": all(row["passed"] for row in trace_audits),
    }


def _markdown(report: dict[str, Any]) -> str:
    metrics = report["metric_surface"]
    lines = [
        "# Fresh GNW V2 Audit Erratum",
        "",
        f"Status: **{report['status']}**.",
        "",
        "The frozen analyzer passed the sampled-state card to a validator that accepts "
        "the original predictive-prior card. Runtime validation had correctly used the "
        "original card. This erratum changes only that validator input and preserves the "
        "frozen output and every metric.",
        "",
        f"- Corrected trace audits: `{sum(row['passed'] for row in report['trace_audits'])}/12` passed.",
        "- Natural-stratum weighted utility delta: "
        f"`{metrics['natural_stratum_weighted_system_utility_delta']:+.6f}`.",
        "- Discordant-stratum utility delta: "
        f"`{metrics['discordant_stratum_system_utility_delta']:+.6f}`.",
        "- Invalid or failed cells: Literature "
        f"`{metrics['invalid_or_failed_count_by_arm']['LITERATURE_PRIOR']}`, Uniform "
        f"`{metrics['invalid_or_failed_count_by_arm']['UNIFORM_PRIOR']}`.",
        "",
        "Because the correction was discovered after public outcomes, this remains "
        "development evidence. Independent replication is required before any hidden "
        "evaluation or confirmatory claim.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = audit(experiment_root=args.experiment_root)
    atomic_write_json(args.experiment_root / OUTPUT_NAME, report)
    (args.experiment_root / MARKDOWN_NAME).write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
