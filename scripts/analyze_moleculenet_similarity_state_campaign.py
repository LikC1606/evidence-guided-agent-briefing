#!/usr/bin/env python3
"""Analyze the frozen two-task MoleculeNet sampled-state campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evidence_use_contracts import (
    validate_evidence_use_trace,
    validate_scientific_hypothesis,
)
from scripts.moleculenet_similarity_contract import (
    ARMS,
    FACTOR_ID,
    STRATUM_QUOTAS,
    TASKS_BY_ID,
)
from scripts.run_fixed_prior_agent_round import _condition_evidence_packet
from scripts.run_moleculenet_similarity_state_campaign import (
    ANALYSIS_NAME,
    ANALYZER_PATH,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FIXED_RUNNER_PATH,
    FRAMEWORKS,
    RUNNER_PATH,
    TASK_ORDER,
    _cell,
    _cell_root,
    _load,
    _sha256,
    _validate_frozen_inputs,
)
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


MARKDOWN_NAME = "MOLECULENET_SIMILARITY_STATE_PUBLIC_ANALYSIS.md"
STRATA = tuple(STRATUM_QUOTAS)


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def weighted_effect(
    pairs: list[dict[str, Any]], probabilities: dict[str, float], *, key: str
) -> tuple[dict[str, float], float]:
    means: dict[str, float] = {}
    for stratum in STRATA:
        values = [float(row[key]) for row in pairs if row["stratum"] == stratum]
        if len(values) != STRATUM_QUOTAS[stratum]:
            raise ValueError(f"stratum quota mismatch: {stratum}")
        means[stratum] = statistics.mean(values)
    return means, sum(float(probabilities[name]) * means[name] for name in STRATA)


def public_gate(
    *,
    family_weighted_delta: float | None,
    family_literature_only_delta: float | None,
    all_candidates_valid: bool,
    all_audits_passed: bool,
    outcome_based_task_replacement: bool = False,
) -> dict[str, Any]:
    checks = {
        "family_weighted_raw_candidate_delta_strictly_positive": (
            family_weighted_delta is not None and family_weighted_delta > 0.0
        ),
        "family_literature_only_true_delta_strictly_positive": (
            family_literature_only_delta is not None
            and family_literature_only_delta > 0.0
        ),
        "all_candidates_valid": all_candidates_valid,
        "all_startup_trace_evaluator_and_frozen_input_audits_pass": (all_audits_passed),
        "no_outcome_based_task_replacement": not outcome_based_task_replacement,
    }
    return {"checks": checks, "passed": all(checks.values())}


def _startup_audit(
    *, root: Path, cell_root: Path, row: dict[str, Any]
) -> tuple[
    dict[str, Any] | None,
    dict[str, Any] | None,
    dict[str, Any] | None,
    str | None,
    list[str],
]:
    errors: list[str] = []
    private = cell_root / "controller_private"
    card_path = private / "predictive_state_card.json"
    audit_path = private / "startup_predictive_state_audit.json"
    if not card_path.is_file() or not audit_path.is_file():
        return None, None, None, None, ["controller-private startup state missing"]
    card = _load(card_path)
    audit = _load(audit_path)
    errors.extend(validate_predictive_state_card(card))
    errors.extend(validate_predictive_state_audit(audit, state_card=card))
    factors = card.get("factors")
    audit_factors = audit.get("factors")
    factor = factors[0] if isinstance(factors, list) and factors else {}
    audit_factor = (
        audit_factors[0] if isinstance(audit_factors, list) and audit_factors else {}
    )
    if factor.get("factor_id") != FACTOR_ID:
        errors.append("startup factor identity mismatch")
    if factor.get("sampled_state") != row["expected_sampled_state"]:
        errors.append("sampled state mismatch")
    if audit_factor.get("draw_sha256") != row["draw_sha256"]:
        errors.append("startup draw hash mismatch")
    draw = audit_factor.get("common_random_number")
    if not _finite(draw) or not math.isclose(
        float(draw), float(row["common_random_number"]), rel_tol=0.0, abs_tol=1e-15
    ):
        errors.append("startup common random number mismatch")
    task_id = str(row["task_id"])
    arm = str(row["arm"])
    prior = _load(root / "arms" / task_id / arm / "task_start_prior.json")
    packet = _load(root / "arms" / task_id / arm / "evidence_packet.json")
    conditioned = _condition_evidence_packet(packet, card)
    expected_hash = hashlib.sha256(canonical_json_bytes(conditioned)).hexdigest()
    return card, prior, conditioned, expected_hash, errors


def _trace_audit(
    *,
    task_id: str,
    hypothesis: dict[str, Any],
    trace: dict[str, Any],
    predictive_prior: dict[str, Any],
    conditioned_packet: dict[str, Any],
    arm: str,
) -> list[str]:
    errors = validate_scientific_hypothesis(
        hypothesis,
        task_id=task_id,
        round_index=1,
        allowed_edit_surface=["method.py"],
    )
    errors.extend(
        validate_evidence_use_trace(
            trace,
            hypothesis=hypothesis,
            latent_prior=predictive_prior,
            retrieval_results=conditioned_packet,
            task_id=task_id,
            round_index=1,
            arm=arm,
        )
    )
    return errors


def _cell_evidence(
    *, root: Path, contract: dict[str, Any], row: dict[str, Any]
) -> dict[str, Any]:
    cell = _cell(row, contract)
    cell_root = _cell_root(root, cell)
    status_path = cell_root / "cell_status.json"
    if not status_path.is_file():
        raise ValueError(f"cell status is missing: order {row['order']}")
    status = _load(status_path)
    if (
        status.get("status") not in {"complete", "failed"}
        or status.get("counted") is not True
        or status.get("automatic_retry") is not False
    ):
        raise ValueError(f"cell is not a counted terminal attempt: {row['order']}")
    card, prior, packet, expected_packet_hash, startup_errors = _startup_audit(
        root=root, cell_root=cell_root, row=row
    )
    execution_errors = list(startup_errors)
    trace_errors: list[str] = []
    candidate_metric: float | None = None
    candidate_valid = False
    hypothesis: dict[str, Any] | None = None
    trace: dict[str, Any] | None = None
    report = status.get("stage_report")
    if status["status"] == "complete":
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        evaluation = _load(round_root / "evaluation.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        selection = report.get("public_selection")
        metrics = evaluation.get("metrics")
        if not isinstance(selection, dict) or not isinstance(metrics, dict):
            execution_errors.append("public selection or evaluation metrics missing")
            selection = {}
            metrics = {}
        candidate_valid = selection.get("candidate_valid") is True and _finite(
            selection.get("candidate_metric")
        )
        if candidate_valid:
            candidate_metric = float(selection["candidate_metric"])
        task = contract["tasks"][str(row["task_id"])]
        if (
            evaluation.get("phase") != "development"
            or metrics.get("split") != "public"
            or metrics.get("task_id") != row["task_id"]
            or metrics.get("evaluator_sha256") != task["evaluator_sha256"]
            or metrics.get("submission_valid") is not True
        ):
            execution_errors.append("evaluation is not the frozen public route")
    else:
        if not isinstance(report, dict):
            report = {}
        workspace = cell_root / "workspace"
        hypothesis_path = workspace / "scientific_hypothesis.json"
        trace_path = workspace / "evidence_use_trace.json"
        if hypothesis_path.is_file() and trace_path.is_file():
            hypothesis = _load(hypothesis_path)
            trace = _load(trace_path)
        execution_errors.append("agent cell failed before a valid raw candidate")

    if not isinstance(report, dict):
        report = {}
    if report.get("startup_evidence_packet_sha256") != expected_packet_hash:
        execution_errors.append("state-conditioned startup evidence hash mismatch")
    if (
        report.get("framework") != contract["framework"]
        or report.get("startup_seed") != int(row["startup_seed"])
        or report.get("proposal_space") != "open"
        or report.get("proposal_mechanism")
        != "single_open_generation_without_controller_candidates"
        or report.get("online_prior_update") is not False
        or report.get("automatic_retry") is not False
        or report.get("model") != contract["model"]
        or report.get("reasoning_effort") != contract["reasoning_effort"]
    ):
        execution_errors.append("agent execution contract mismatch")
    if (
        hypothesis is not None
        and trace is not None
        and card is not None
        and prior is not None
        and packet is not None
    ):
        trace_errors.extend(
            _trace_audit(
                task_id=str(row["task_id"]),
                hypothesis=hypothesis,
                trace=trace,
                predictive_prior=prior,
                conditioned_packet=packet,
                arm=str(row["arm"]),
            )
        )
    else:
        trace_errors.append("proposal trace is unavailable")
    factor_used = bool(
        trace
        and trace.get("prior_decision") in {"used", "modified"}
        and FACTOR_ID in trace.get("property_ids_used", [])
    )
    return {
        "order": int(row["order"]),
        "task_name": row["task_name"],
        "task_id": row["task_id"],
        "pair_id": row["pair_id"],
        "replicate_id": int(row["replicate_id"]),
        "arm": row["arm"],
        "stratum": row["stratum"],
        "sampled_state": row["expected_sampled_state"],
        "status": status["status"],
        "candidate_valid": candidate_valid,
        "raw_candidate_roc_auc": candidate_metric,
        "factor_used": factor_used,
        "trace_valid": not trace_errors,
        "trace_errors": trace_errors,
        "execution_audit_passed": not execution_errors,
        "execution_errors": execution_errors,
        "hypothesis_id": hypothesis.get("hypothesis_id") if hypothesis else None,
    }


def analyze(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("status") != "frozen_before_public_agent_execution"
        or contract.get("framework") not in FRAMEWORKS
        or contract.get("task_names") != list(TASK_ORDER)
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("outcome_based_task_replacement_allowed") is not False
    ):
        raise ValueError("MoleculeNet campaign is not a frozen two-task public block")
    for path, expected in {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_RUNNER_PATH: contract["fixed_prior_agent_round_sha256"],
    }.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen campaign file changed: {path.name}")
    _validate_frozen_inputs(root, contract)
    rows = contract.get("rows")
    expected_cells = len(TASK_ORDER) * 2 * sum(STRATUM_QUOTAS.values())
    if not isinstance(rows, list) or len(rows) != expected_cells:
        raise ValueError("MoleculeNet campaign row count mismatch")
    cells = [
        _cell_evidence(root=root, contract=contract, row=row)
        for row in rows
        if isinstance(row, dict)
    ]
    if len(cells) != expected_cells:
        raise ValueError("MoleculeNet campaign contains non-object rows")

    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for cell in cells:
        by_pair.setdefault(str(cell["pair_id"]), {})[str(cell["arm"])] = cell
    pairs: list[dict[str, Any]] = []
    for pair_id, arms in by_pair.items():
        if set(arms) != set(ARMS):
            raise ValueError(f"incomplete paired block: {pair_id}")
        uniform = arms["UNIFORM_PRIOR"]
        literature = arms["LITERATURE_PRIOR"]
        if (
            uniform["task_id"] != literature["task_id"]
            or uniform["stratum"] != literature["stratum"]
        ):
            raise ValueError(f"paired identity mismatch: {pair_id}")
        delta = None
        if uniform["candidate_valid"] and literature["candidate_valid"]:
            delta = float(literature["raw_candidate_roc_auc"]) - float(
                uniform["raw_candidate_roc_auc"]
            )
        pairs.append(
            {
                "task_name": uniform["task_name"],
                "task_id": uniform["task_id"],
                "pair_id": pair_id,
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_raw_candidate_roc_auc": uniform["raw_candidate_roc_auc"],
                "literature_raw_candidate_roc_auc": literature["raw_candidate_roc_auc"],
                "literature_minus_uniform_raw_candidate_roc_auc": delta,
            }
        )
    pairs.sort(key=lambda row: (str(row["task_name"]), int(row["replicate_id"])))

    probabilities = {
        str(key): float(value)
        for key, value in contract["estimator"]["stratum_probabilities"].items()
    }
    all_candidates_valid = all(cell["candidate_valid"] for cell in cells)
    task_results: dict[str, dict[str, Any]] = {}
    if all_candidates_valid:
        for task_name in TASK_ORDER:
            task_pairs = [row for row in pairs if row["task_name"] == task_name]
            means, weighted = weighted_effect(
                task_pairs,
                probabilities,
                key="literature_minus_uniform_raw_candidate_roc_auc",
            )
            task_results[task_name] = {
                "stratum_mean_raw_candidate_deltas": means,
                "natural_stratum_weighted_raw_candidate_delta": weighted,
                "literature_only_true_raw_candidate_delta": means[
                    "literature_only_true"
                ],
            }
        family_weighted: float | None = statistics.mean(
            result["natural_stratum_weighted_raw_candidate_delta"]
            for result in task_results.values()
        )
        family_literature_only: float | None = statistics.mean(
            result["literature_only_true_raw_candidate_delta"]
            for result in task_results.values()
        )
    else:
        family_weighted = None
        family_literature_only = None
        for task_name in TASK_ORDER:
            task_results[task_name] = {
                "stratum_mean_raw_candidate_deltas": None,
                "natural_stratum_weighted_raw_candidate_delta": None,
                "literature_only_true_raw_candidate_delta": None,
                "reason": "at least one campaign candidate was invalid",
            }
    all_audits_passed = all(
        cell["execution_audit_passed"] and cell["trace_valid"] for cell in cells
    )
    gate = public_gate(
        family_weighted_delta=family_weighted,
        family_literature_only_delta=family_literature_only,
        all_candidates_valid=all_candidates_valid,
        all_audits_passed=all_audits_passed,
    )
    report = {
        "contract_version": "egab.moleculenet_similarity_state_public_analysis.v1",
        "status": "public_gate_passed" if gate["passed"] else "public_gate_failed",
        "decision": (
            "prepare_deepscientist_public_replication"
            if gate["passed"] and contract["framework"] == "autoresearch"
            else (
                "freeze_hidden_methods_without_new_model_calls"
                if gate["passed"]
                else "stop_before_hidden_and_report_public_failure"
            )
        ),
        "framework": contract["framework"],
        "task_names": list(TASK_ORDER),
        "hidden_metrics_used": False,
        "hidden_evaluation_allowed": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "outcome_based_task_replacement": False,
        "cell_count": len(cells),
        "pair_count": len(pairs),
        "cells": cells,
        "pairs": pairs,
        "task_results": task_results,
        "family_weighted_raw_candidate_roc_auc_delta": family_weighted,
        "family_literature_only_true_raw_candidate_roc_auc_delta": (
            family_literature_only
        ),
        "all_candidates_valid": all_candidates_valid,
        "invalid_candidate_count_by_arm": {
            arm: sum(
                not cell["candidate_valid"] for cell in cells if cell["arm"] == arm
            )
            for arm in ARMS
        },
        "factor_use_count_by_arm": {
            arm: sum(cell["factor_used"] for cell in cells if cell["arm"] == arm)
            for arm in ARMS
        },
        "all_audits_passed": all_audits_passed,
        "public_gate": gate,
    }
    atomic_write_json(root / ANALYSIS_NAME, report)
    (root / MARKDOWN_NAME).write_text(_markdown(report), encoding="utf-8")
    return report


def _fmt(value: object) -> str:
    return "NA" if value is None else f"{float(value):+.6f}"


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# MoleculeNet Similarity-State Public Analysis",
        "",
        f"- Framework: `{report['framework']}`",
        f"- Status: `{report['status']}`",
        f"- All 24 candidates valid: `{report['all_candidates_valid']}`",
        f"- All audits passed: `{report['all_audits_passed']}`",
        "- Hidden metrics used: `False`",
        "",
        "| Endpoint | Literature - Uniform raw ROC-AUC |",
        "|---|---:|",
    ]
    for task_name in TASK_ORDER:
        result = report["task_results"][task_name]
        lines.append(
            f"| {task_name.upper()} | "
            f"{_fmt(result['natural_stratum_weighted_raw_candidate_delta'])} |"
        )
    lines.extend(
        [
            f"| Equal-task family | {_fmt(report['family_weighted_raw_candidate_roc_auc_delta'])} |",
            "",
            "The gate passes only when the family effect and literature-only-true "
            "effect are positive and every candidate and audit is valid.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = analyze(experiment_root=args.experiment_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["status"] == "public_gate_passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
