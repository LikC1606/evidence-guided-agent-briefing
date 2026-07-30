#!/usr/bin/env python3
"""Analyze the independent glider AutoResearch replication."""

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
from scripts.run_fixed_prior_agent_round import _condition_evidence_packet
from scripts.run_glider_dynamics_fresh_state_autoresearch_replication import (
    ANALYZER_PATH,
    ARMS,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FACTOR_ID,
    FIXED_AGENT_PATH,
    FIXED_CAMPAIGN_PATH,
    RUNNER_PATH,
    STRATA,
    STRATUM_QUOTAS,
    TASK_ID,
    _cell,
    _cell_root,
    _validate_frozen_execution,
)
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


OUTPUT_NAME = "GLIDER_DYNAMICS_AUTORESEARCH_REPLICATION_ANALYSIS.json"
MARKDOWN_NAME = "GLIDER_DYNAMICS_AUTORESEARCH_REPLICATION_ANALYSIS.md"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _verified_starter(report: dict[str, Any]) -> float | None:
    validation = report.get("public_validation_before")
    if not isinstance(validation, dict) or not isinstance(
        validation.get("stdout"), str
    ):
        return None
    try:
        payload = json.loads(validation["stdout"])
    except json.JSONDecodeError:
        return None
    value = payload.get("mean_nmse") if isinstance(payload, dict) else None
    return float(value) if _finite(value) else None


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


def _gate(
    *,
    weighted_nmse_improvement: float,
    discordant_nmse_improvement: float,
    literature_invalid_or_failed: int,
    uniform_invalid_or_failed: int,
    all_audits_passed: bool,
) -> dict[str, Any]:
    checks = {
        "weighted_nmse_improvement_strictly_positive": (
            weighted_nmse_improvement > 0.0
        ),
        "discordant_nmse_improvement_strictly_positive": (
            discordant_nmse_improvement > 0.0
        ),
        "literature_invalid_or_failed_count_not_higher_than_uniform": (
            literature_invalid_or_failed <= uniform_invalid_or_failed
        ),
        "all_startup_state_and_public_execution_audits_pass": all_audits_passed,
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
        return (
            None,
            None,
            None,
            None,
            ["controller-private startup artifacts are missing"],
        )
    card = _load(card_path)
    audit = _load(audit_path)
    errors.extend(validate_predictive_state_card(card))
    errors.extend(validate_predictive_state_audit(audit, state_card=card))
    factor = card.get("factors", [{}])[0]
    audit_factor = audit.get("factors", [{}])[0]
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
    arm = str(row["arm"])
    prior = _load(root / "arms" / TASK_ID / arm / "task_start_prior.json")
    packet = _load(root / "arms" / TASK_ID / arm / "evidence_packet.json")
    conditioned = _condition_evidence_packet(packet, card)
    expected_hash = hashlib.sha256(canonical_json_bytes(conditioned)).hexdigest()
    return card, prior, conditioned, expected_hash, errors


def _trace_audit(
    *,
    hypothesis: dict[str, Any],
    trace: dict[str, Any],
    predictive_prior: dict[str, Any],
    conditioned_packet: dict[str, Any],
    arm: str,
) -> list[str]:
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
            latent_prior=predictive_prior,
            retrieval_results=conditioned_packet,
            task_id=TASK_ID,
            round_index=1,
            arm=arm,
        )
    )
    return errors


def analyze(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("status") != "frozen_before_autoresearch_replication"
        or contract.get("framework") != "autoresearch"
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("development_result_not_confirmatory") is not True
        or contract.get("source_deepscientist_outcomes_seen") is not True
        or contract.get("replication_crn_selection_depends_on_source_outcomes")
        is not False
    ):
        raise ValueError("glider AutoResearch replication is not frozen public-only")
    _validate_frozen_execution(root, contract)
    frozen_files = {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_AGENT_PATH: contract["fixed_prior_agent_round_sha256"],
        FIXED_CAMPAIGN_PATH: contract["fixed_prior_campaign_sha256"],
    }
    for path, expected in frozen_files.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen analysis file changed: {path.name}")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 2 * sum(STRATUM_QUOTAS.values()):
        raise ValueError("glider row count mismatch")

    cells: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("glider row must be an object")
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") not in {"complete", "failed"}
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
        ):
            raise ValueError(f"cell is not a counted terminal attempt: {row['order']}")
        card, prior, packet, expected_packet_hash, startup_errors = _startup_audit(
            root=root, cell_root=cell_root, row=row
        )
        trace: dict[str, Any] | None = None
        hypothesis: dict[str, Any] | None = None
        candidate_metric: float | None = None
        candidate_valid = False
        utility: float | None = None
        trace_errors: list[str] = []
        execution_errors = list(startup_errors)
        if status["status"] == "complete":
            round_root = cell_root / "rounds" / "round_001"
            report = _load(round_root / "agent_report.json")
            evaluation = _load(round_root / "evaluation.json")
            trace = _load(round_root / "evidence_use_trace.json")
            hypothesis = _load(round_root / "scientific_hypothesis.json")
            selection = report.get("public_selection")
            metrics = evaluation.get("metrics")
            if not isinstance(selection, dict) or not isinstance(metrics, dict):
                execution_errors.append("public selection or metrics are missing")
                selection = {}
                metrics = {}
            candidate_valid = selection.get("candidate_valid") is True and _finite(
                selection.get("candidate_metric")
            )
            if candidate_valid:
                candidate_metric = float(selection["candidate_metric"])
            if _finite(selection.get("final_metric")):
                utility = float(selection["final_metric"])
            else:
                execution_errors.append("selected final utility is missing")
            if (
                evaluation.get("phase") != "development"
                or evaluation.get("evaluation_route") != "local_workspace_public_only"
                or evaluation.get("split") != "public"
                or evaluation.get("task_id") != TASK_ID
                or evaluation.get("evaluator_sha256")
                != contract["public_evaluator_sha256"]
                or metrics.get("status") != "ok"
            ):
                execution_errors.append("evaluation is not the frozen public route")
        else:
            report = status.get("stage_report")
            if not isinstance(report, dict):
                raise ValueError(f"failed cell stage report missing: {row['order']}")
            utility = _verified_starter(report)
            if utility is None:
                execution_errors.append("failed cell lacks a verified starter utility")
            workspace = cell_root / "workspace"
            trace_path = workspace / "evidence_use_trace.json"
            hypothesis_path = workspace / "scientific_hypothesis.json"
            if trace_path.is_file() and hypothesis_path.is_file():
                trace = _load(trace_path)
                hypothesis = _load(hypothesis_path)
        if report.get("startup_evidence_packet_sha256") != expected_packet_hash:
            execution_errors.append("state-conditioned evidence hash mismatch")
        if (
            report.get("framework") != contract["framework"]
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
            trace is not None
            and hypothesis is not None
            and card is not None
            and prior is not None
            and packet is not None
        ):
            trace_errors.extend(
                _trace_audit(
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
        if utility is None:
            raise ValueError(f"system utility is unavailable: order {row['order']}")
        cells.append(
            {
                "order": int(row["order"]),
                "pair_id": row["pair_id"],
                "replicate_id": int(row["replicate_id"]),
                "arm": row["arm"],
                "stratum": row["stratum"],
                "sampled_state": row["expected_sampled_state"],
                "status": status["status"],
                "candidate_valid": candidate_valid,
                "candidate_mean_nmse": candidate_metric,
                "system_utility_mean_nmse": utility,
                "factor_used": factor_used,
                "trace_valid": not trace_errors,
                "trace_errors": trace_errors,
                "execution_audit_passed": not execution_errors,
                "execution_errors": execution_errors,
                "hypothesis_id": hypothesis.get("hypothesis_id")
                if hypothesis
                else None,
            }
        )

    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for cell in cells:
        by_pair.setdefault(str(cell["pair_id"]), {})[str(cell["arm"])] = cell
    pairs: list[dict[str, Any]] = []
    for pair_id, arm_rows in by_pair.items():
        if set(arm_rows) != set(ARMS):
            raise ValueError(f"incomplete paired block: {pair_id}")
        uniform = arm_rows["UNIFORM_PRIOR"]
        literature = arm_rows["LITERATURE_PRIOR"]
        if uniform["stratum"] != literature["stratum"]:
            raise ValueError(f"paired stratum mismatch: {pair_id}")
        candidate_improvement = (
            float(uniform["candidate_mean_nmse"])
            - float(literature["candidate_mean_nmse"])
            if _finite(literature["candidate_mean_nmse"])
            and _finite(uniform["candidate_mean_nmse"])
            else None
        )
        pairs.append(
            {
                "pair_id": pair_id,
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_system_utility_mean_nmse": uniform[
                    "system_utility_mean_nmse"
                ],
                "literature_system_utility_mean_nmse": literature[
                    "system_utility_mean_nmse"
                ],
                "literature_minus_uniform_system_utility_nmse_improvement": (
                    float(uniform["system_utility_mean_nmse"])
                    - float(literature["system_utility_mean_nmse"])
                ),
                "valid_candidate_nmse_improvement": candidate_improvement,
            }
        )
    pairs.sort(key=lambda row: int(row["replicate_id"]))
    probabilities = {
        str(key): float(value)
        for key, value in contract["estimator"]["stratum_probabilities"].items()
    }
    endpoint = "literature_minus_uniform_system_utility_nmse_improvement"
    stratum_means, weighted_improvement = weighted_effect(
        pairs, probabilities, key=endpoint
    )
    discordant_improvement = stratum_means["literature_only_true"]
    invalid_or_failed = {
        arm: sum(
            cell["status"] != "complete" or not cell["candidate_valid"]
            for cell in cells
            if cell["arm"] == arm
        )
        for arm in ARMS
    }
    all_audits_passed = all(
        cell["execution_audit_passed"] and cell["trace_valid"] for cell in cells
    )
    gate = _gate(
        weighted_nmse_improvement=weighted_improvement,
        discordant_nmse_improvement=discordant_improvement,
        literature_invalid_or_failed=invalid_or_failed["LITERATURE_PRIOR"],
        uniform_invalid_or_failed=invalid_or_failed["UNIFORM_PRIOR"],
        all_audits_passed=all_audits_passed,
    )
    result = {
        "contract_version": "egab.glider_dynamics_autoresearch_replication_analysis.v1",
        "status": (
            "replication_gate_passed" if gate["passed"] else "replication_gate_failed"
        ),
        "decision": (
            "eligible_to_freeze_hidden_evaluation_protocol"
            if gate["passed"]
            else "stop_state_delivery_route_and_report_nonreplication"
        ),
        "task_id": TASK_ID,
        "framework": "autoresearch",
        "independent_cross_framework_public_replication": True,
        "development_result_not_confirmatory": True,
        "hidden_metrics_used": False,
        "hidden_evaluation_allowed": False,
        "online_prior_update": False,
        "proposal_space": "open",
        "candidate_set_used": False,
        "weighted_literature_minus_uniform_system_utility_nmse_improvement": (
            weighted_improvement
        ),
        "discordant_literature_minus_uniform_system_utility_nmse_improvement": (
            discordant_improvement
        ),
        "stratum_mean_improvements": stratum_means,
        "invalid_or_failed": invalid_or_failed,
        "all_audits_passed": all_audits_passed,
        "gate": gate,
        "cells": cells,
        "pairs": pairs,
    }
    atomic_write_json(root / OUTPUT_NAME, result)
    lines = [
        "# Fresh Glider-Dynamics AutoResearch Replication",
        "",
        f"Decision: **{result['status']}**.",
        "",
        "## Primary Result",
        "",
        (
            "Natural-stratum weighted Literature-minus-Uniform public NMSE "
            f"improvement: `{weighted_improvement:+.6f}`."
        ),
        (
            "Discordant-stratum Literature-minus-Uniform public NMSE improvement: "
            f"`{discordant_improvement:+.6f}`."
        ),
        "",
        "Positive improvement means the Literature arm achieved lower NMSE.",
        "",
        "## Gate",
        "",
    ]
    for name, passed in gate["checks"].items():
        lines.append(f"- `{name}`: `{str(passed).lower()}`")
    lines.extend(
        [
            "",
            "This is an independently frozen cross-framework public replication. "
            "No hidden target metric was used.",
        ]
    )
    (root / MARKDOWN_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    result = analyze(experiment_root=args.experiment_root)
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
