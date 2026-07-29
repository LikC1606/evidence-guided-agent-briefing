#!/usr/bin/env python3
"""Audit and summarize the frozen fresh-GNW DeepScientist public gate."""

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

from scripts.build_gnw_fresh_deepscientist_experiment import (
    ARMS,
    ARM_ORDERS,
    PROTOCOL_ID,
    REPLICATE_IDS,
    ROUNDS,
)
from scripts.build_gnw_fresh_prior import TASK_ID
from scripts.evidence_use_contracts import (
    validate_evidence_use_trace,
    validate_scientific_hypothesis,
)
from scripts.task_prior_contracts import atomic_write_json


FACTOR_ID = "P_nonlinear_directed_response"
MAPPING_REVIEW_CONTRACT = "egab.gnw_fresh_source_mapping_review.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _optional_load(path: Path) -> dict[str, Any] | None:
    return _load(path) if path.is_file() else None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _normalized_best_so_far_area(values: list[float], baseline: float) -> float:
    if len(values) != ROUNDS or not all(_finite(value) for value in values):
        raise ValueError(f"normalized area requires {ROUNDS} finite round values")
    if not 0.0 <= baseline < 1.0:
        raise ValueError("AUPRC baseline must be in [0, 1)")
    best = -math.inf
    normalized: list[float] = []
    for value in values:
        best = max(best, float(value))
        normalized.append((best - baseline) / (1.0 - baseline))
    return statistics.mean(normalized)


def _paired_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    by_key = {(int(cell["replicate_id"]), str(cell["arm"])): cell for cell in cells}
    expected = {(replicate, arm) for replicate in REPLICATE_IDS for arm in ARMS}
    if set(by_key) != expected:
        raise ValueError("cells do not match the frozen paired design")
    pairs: list[dict[str, Any]] = []
    for replicate in REPLICATE_IDS:
        literature = by_key[(replicate, "LITERATURE_PRIOR")]
        uniform = by_key[(replicate, "UNIFORM_PRIOR")]
        literature_round_one = (
            literature["rounds"][0].get("candidate_auprc")
            if literature.get("rounds")
            else None
        )
        uniform_round_one = (
            uniform["rounds"][0].get("candidate_auprc")
            if uniform.get("rounds")
            else None
        )
        round_one_delta = (
            float(literature_round_one) - float(uniform_round_one)
            if _finite(literature_round_one) and _finite(uniform_round_one)
            else None
        )
        literature_area = literature.get("normalized_best_so_far_area")
        uniform_area = uniform.get("normalized_best_so_far_area")
        area_delta = (
            float(literature_area) - float(uniform_area)
            if _finite(literature_area) and _finite(uniform_area)
            else None
        )
        pairs.append(
            {
                "replicate_id": replicate,
                "uniform_round_1_candidate_auprc": uniform_round_one,
                "literature_round_1_candidate_auprc": literature_round_one,
                "literature_minus_uniform_round_1_auprc": round_one_delta,
                "winner": (
                    "LITERATURE_PRIOR"
                    if _finite(round_one_delta) and float(round_one_delta) > 0.0
                    else "UNIFORM_PRIOR"
                    if _finite(round_one_delta) and float(round_one_delta) < 0.0
                    else "TIE"
                    if _finite(round_one_delta)
                    else "INVALID"
                ),
                "uniform_normalized_best_so_far_area": uniform_area,
                "literature_normalized_best_so_far_area": literature_area,
                "literature_minus_uniform_normalized_area": area_delta,
            }
        )
    primary = [
        float(row["literature_minus_uniform_round_1_auprc"])
        for row in pairs
        if _finite(row["literature_minus_uniform_round_1_auprc"])
    ]
    persistence = [
        float(row["literature_minus_uniform_normalized_area"])
        for row in pairs
        if _finite(row["literature_minus_uniform_normalized_area"])
    ]
    return {
        "pairs": pairs,
        "observed_pair_count": len(primary),
        "primary_endpoint_complete": len(primary) == len(REPLICATE_IDS),
        "mean_literature_minus_uniform_round_1_auprc": (
            statistics.mean(primary) if len(primary) == len(REPLICATE_IDS) else None
        ),
        "median_literature_minus_uniform_round_1_auprc": (
            statistics.median(primary) if len(primary) == len(REPLICATE_IDS) else None
        ),
        "observed_mean_literature_minus_uniform_round_1_auprc": (
            statistics.mean(primary) if primary else None
        ),
        "literature_wins": sum(row["winner"] == "LITERATURE_PRIOR" for row in pairs),
        "uniform_wins": sum(row["winner"] == "UNIFORM_PRIOR" for row in pairs),
        "ties": sum(row["winner"] == "TIE" for row in pairs),
        "persistence_endpoint_complete": len(persistence) == len(REPLICATE_IDS),
        "mean_literature_minus_uniform_normalized_area": (
            statistics.mean(persistence)
            if len(persistence) == len(REPLICATE_IDS)
            else None
        ),
        "observed_mean_literature_minus_uniform_normalized_area": (
            statistics.mean(persistence) if persistence else None
        ),
    }


def _mapping_review(
    path: Path | None, literature_round_one: list[dict[str, Any]]
) -> dict[str, Any]:
    used = {
        (int(row["replicate_id"]), str(row["hypothesis_id"])): row
        for row in literature_round_one
        if row["factor_used"]
    }
    if path is None or not path.is_file():
        return {
            "status": "pending",
            "path": str(path) if path is not None else None,
            "required_review_count": len(used),
            "reviewed_count": 0,
            "all_used_factor_hypotheses_pass": False,
            "errors": ["source/task mapping review is absent"],
        }
    payload = _load(path)
    errors: list[str] = []
    if payload.get("contract_version") != MAPPING_REVIEW_CONTRACT:
        errors.append("mapping review contract mismatch")
    if payload.get("status") != "complete":
        errors.append("mapping review status is not complete")
    reviews = payload.get("reviews")
    if not isinstance(reviews, list):
        reviews = []
        errors.append("mapping reviews must be a list")
    indexed: dict[tuple[int, str], dict[str, Any]] = {}
    for review in reviews:
        if not isinstance(review, dict):
            errors.append("mapping review row is not an object")
            continue
        try:
            key = (int(review["replicate_id"]), str(review["hypothesis_id"]))
        except (KeyError, TypeError, ValueError):
            errors.append("mapping review row has an invalid identity")
            continue
        if key in indexed:
            errors.append(f"duplicate mapping review: {key}")
        indexed[key] = review
    for key in used:
        review = indexed.get(key)
        if review is None:
            errors.append(f"missing used-factor mapping review: {key}")
            continue
        if review.get("factor_used") is not True:
            errors.append(f"mapping review factor-use mismatch: {key}")
        if review.get("exact_source_facts_preserved") is not True:
            errors.append(f"source facts not preserved: {key}")
        if review.get("task_mapping_valid") is not True:
            errors.append(f"task mapping invalid: {key}")
        if review.get("passed") is not True:
            errors.append(f"mapping review did not pass: {key}")
        if not str(review.get("rationale") or "").strip():
            errors.append(f"mapping review rationale is absent: {key}")
    unexpected = set(indexed) - {
        (int(row["replicate_id"]), str(row["hypothesis_id"]))
        for row in literature_round_one
    }
    if unexpected:
        errors.append(
            f"mapping review references unknown hypotheses: {sorted(unexpected)}"
        )
    return {
        "status": "complete" if not errors else "invalid",
        "path": str(path.resolve()),
        "required_review_count": len(used),
        "reviewed_count": sum(key in indexed for key in used),
        "all_used_factor_hypotheses_pass": not errors,
        "errors": errors,
        "reviews": reviews,
    }


def _gate(
    *,
    paired: dict[str, Any],
    all_candidates_valid: bool,
    all_traces_valid: bool,
    factor_use_count: int,
    mapping_review_passed: bool,
    execution_integrity_passed: bool,
) -> dict[str, Any]:
    checks = {
        "mean_round_1_literature_minus_uniform_at_least_0_02": _finite(
            paired["mean_literature_minus_uniform_round_1_auprc"]
        )
        and float(paired["mean_literature_minus_uniform_round_1_auprc"]) >= 0.02,
        "literature_wins_at_least_2_of_3": int(paired["literature_wins"]) >= 2,
        "all_candidates_valid": all_candidates_valid,
        "all_evidence_use_traces_valid": all_traces_valid,
        "at_least_2_literature_round_1_hypotheses_use_factor": factor_use_count >= 2,
        "all_used_factor_hypotheses_pass_exact_mapping_review": mapping_review_passed,
        "execution_matches_frozen_public_protocol": execution_integrity_passed,
    }
    return {
        "policy": "all_frozen_public_checks_and_execution_integrity_must_pass",
        "checks": checks,
        "passed": all(checks.values()),
    }


def _round_row(
    *,
    experiment_root: Path,
    cell_root: Path,
    arm: str,
    replicate_id: int,
    round_index: int,
    execution: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    round_root = cell_root / "rounds" / f"round_{round_index:03d}"
    report = _load(round_root / "agent_report.json")
    evaluation = _load(round_root / "evaluation.json")
    manifest = _load(round_root / "round_manifest.json")
    hypothesis = _load(round_root / "scientific_hypothesis.json")
    trace = _load(round_root / "evidence_use_trace.json")
    implementation = _load(round_root / "implementation_trace.json")
    arm_bundle = experiment_root / "arms" / TASK_ID / arm
    prior_path = arm_bundle / "task_start_prior.json"
    evidence_path = arm_bundle / "evidence_packet.json"
    prior = (
        _optional_load(prior_path) if report.get("prior_available") is True else None
    )
    evidence = (
        _optional_load(evidence_path)
        if report.get("retrieval_available") is True
        else None
    )
    selection = report.get("public_selection")
    metrics = evaluation.get("metrics")
    prefix = f"{arm}:replicate={replicate_id}:round={round_index}"
    violations: list[str] = []
    if not isinstance(selection, dict):
        raise ValueError(f"public selection missing: {round_root}")
    if not isinstance(metrics, dict):
        raise ValueError(f"evaluation metrics missing: {round_root}")
    hypothesis_errors = validate_scientific_hypothesis(
        hypothesis,
        task_id=TASK_ID,
        round_index=round_index,
        allowed_edit_surface=["method.py"],
    )
    trace_errors = validate_evidence_use_trace(
        trace,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=evidence,
        task_id=TASK_ID,
        round_index=round_index,
        arm=arm,
    )
    if hypothesis.get("hypothesis_id") != implementation.get("hypothesis_id"):
        violations.append(f"{prefix}:hypothesis_implementation_identity")
    checks = {
        "agent_status": report.get("status") == "ok" and not report.get("errors"),
        "arm_round_identity": report.get("arm") == arm
        and report.get("round") == round_index
        and manifest.get("arm") == arm
        and manifest.get("round") == round_index,
        "framework": report.get("framework") == "deepscientist"
        and manifest.get("framework") == "deepscientist",
        "model": report.get("model") == execution["execution_model"]
        and report.get("reasoning_effort") == execution["execution_reasoning_effort"],
        "open_generation": report.get("proposal_space") == "open"
        and report.get("proposal_mechanism")
        == "single_open_generation_without_controller_candidates",
        "startup_only_prior": report.get("online_prior_update") is False
        and manifest.get("online_prior_update") is False,
        "startup_mount_schedule": (
            report.get("prior_available")
            is (round_index == 1 and arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"})
            and report.get("retrieval_available")
            is (round_index == 1 and arm != "NATIVE")
        ),
        "startup_artifact_identity": (
            (not prior_path.is_file() and report.get("task_start_prior_sha256") is None)
            or (
                prior_path.is_file()
                and report.get("task_start_prior_sha256") == _sha256(prior_path)
                and manifest.get("task_start_prior_sha256") == _sha256(prior_path)
            )
        )
        and (
            (
                not evidence_path.is_file()
                and report.get("evidence_packet_sha256") is None
            )
            or (
                evidence_path.is_file()
                and report.get("evidence_packet_sha256") == _sha256(evidence_path)
                and manifest.get("evidence_packet_sha256") == _sha256(evidence_path)
            )
        ),
        "no_retry": report.get("automatic_retry") is False
        and evaluation.get("automatic_retry") is False,
        "public_only": evaluation.get("phase") == "development"
        and metrics.get("split") == "public"
        and metrics.get("case_id") == "case-002",
        "evaluator_identity": metrics.get("evaluator_sha256")
        == execution["evaluator_sha256"][TASK_ID]
        and manifest.get("evaluator_sha256") == execution["evaluator_sha256"][TASK_ID],
        "runner_identity": manifest.get("runner_code_sha256")
        == execution["runner_code_sha256"]
        and manifest.get("campaign_code_sha256") == execution["campaign_code_sha256"]
        and manifest.get("prompt_template_sha256")
        == execution["prompt_template_sha256"],
        "trace_runner_acceptance": report.get("proposal_trace_invalid_after_correction")
        is False,
    }
    violations.extend(
        f"{prefix}:{name}" for name, passed in checks.items() if not passed
    )
    for error in hypothesis_errors:
        violations.append(f"{prefix}:hypothesis:{error}")
    for error in trace_errors:
        violations.append(f"{prefix}:trace:{error}")
    for audit_name in (
        "tool_audit",
        "open-proposal_tool_audit",
        "frozen-hypothesis-execution_tool_audit",
        "metric-blind-implementation-repair_tool_audit",
    ):
        audit = report.get(audit_name)
        if (
            audit is None
            and audit_name == "metric-blind-implementation-repair_tool_audit"
        ):
            continue
        if (
            not isinstance(audit, dict)
            or audit.get("status") != "ok"
            or audit.get("violations")
        ):
            violations.append(f"{prefix}:{audit_name}")
    candidate_metric = selection.get("candidate_metric")
    final_metric = selection.get("final_metric")
    candidate_valid = selection.get("candidate_valid") is True and _finite(
        candidate_metric
    )
    final_valid = metrics.get("status") == "ok" and _finite(final_metric)
    if not final_valid:
        violations.append(f"{prefix}:final_metric_invalid")
    trace_valid = (
        not trace_errors
        and report.get("proposal_trace_invalid_after_correction") is False
    )
    factor_used = trace.get("prior_decision") in {
        "used",
        "modified",
    } and FACTOR_ID in trace.get("property_ids_used", [])
    return (
        {
            "round": round_index,
            "hypothesis_id": hypothesis.get("hypothesis_id"),
            "hypothesis_statement": hypothesis.get("statement"),
            "hypothesis_mechanism": hypothesis.get("mechanism"),
            "prior_decision": trace.get("prior_decision"),
            "retrieval_decision": trace.get("retrieval_decision"),
            "factor_ids_used": trace.get("property_ids_used"),
            "factor_used": factor_used,
            "candidate_auprc": (
                float(candidate_metric) if _finite(candidate_metric) else None
            ),
            "candidate_valid": candidate_valid,
            "candidate_promoted": selection.get("candidate_promoted") is True,
            "final_auprc": float(final_metric) if _finite(final_metric) else None,
            "final_valid": final_valid,
            "trace_valid": trace_valid,
            "trace_errors": trace_errors,
            "model_tokens": int(report.get("model_tokens") or 0),
            "wall_time_seconds": float(report.get("wall_time_seconds") or 0.0),
            "evaluation_split": metrics.get("split"),
        },
        violations,
    )


def _failed_cell_row(
    *,
    experiment_root: Path,
    cell_root: Path,
    arm: str,
    replicate_id: int,
    execution: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    status = _load(cell_root / "cell_status.json")
    report = status.get("stage_report")
    if not isinstance(report, dict):
        raise ValueError(f"failed cell stage report missing: {cell_root}")
    workspace = cell_root / "workspace"
    hypothesis = _load(workspace / "scientific_hypothesis.json")
    trace = _load(workspace / "evidence_use_trace.json")
    arm_bundle = experiment_root / "arms" / TASK_ID / arm
    prior = _optional_load(arm_bundle / "task_start_prior.json")
    evidence = _optional_load(arm_bundle / "evidence_packet.json")
    hypothesis_errors = validate_scientific_hypothesis(
        hypothesis,
        task_id=TASK_ID,
        round_index=1,
        allowed_edit_surface=["method.py"],
    )
    trace_errors = validate_evidence_use_trace(
        trace,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=evidence,
        task_id=TASK_ID,
        round_index=1,
        arm=arm,
    )
    runner_errors = [str(error) for error in report.get("errors", [])]
    trace_errors = [*trace_errors, *runner_errors]
    prefix = f"{arm}:replicate={replicate_id}:terminal_failure"
    checks = {
        "failed_status": status.get("status") == "failed"
        and report.get("status") == "failed",
        "agent_stage": status.get("failure_stage") == "agent",
        "no_retry": status.get("automatic_retry") is False
        and report.get("automatic_retry") is False
        and report.get("agent_process_failure_policy") == "fatal_no_automatic_retry",
        "no_completed_round": status.get("completed_rounds") == [],
        "model": report.get("model") == execution["execution_model"]
        and report.get("reasoning_effort") == execution["execution_reasoning_effort"],
        "open_generation": report.get("proposal_space") == "open"
        and report.get("proposal_mechanism")
        == "single_open_generation_without_controller_candidates",
        "startup_only_prior": report.get("online_prior_update") is False
        and report.get("startup_context_injected") is True,
        "tool_audit": isinstance(report.get("open-proposal_tool_audit"), dict)
        and report["open-proposal_tool_audit"].get("status") == "ok"
        and not report["open-proposal_tool_audit"].get("violations"),
    }
    violations = [f"{prefix}:{name}" for name, passed in checks.items() if not passed]
    violations.extend(f"{prefix}:hypothesis:{error}" for error in hypothesis_errors)
    factor_used = trace.get("prior_decision") in {
        "used",
        "modified",
    } and FACTOR_ID in trace.get("property_ids_used", [])
    starter: float | None = None
    validation = report.get("public_validation_before")
    if isinstance(validation, dict) and isinstance(validation.get("stdout"), str):
        try:
            payload = json.loads(validation["stdout"])
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict) and _finite(payload.get("auprc")):
            starter = float(payload["auprc"])
    return (
        {
            "replicate_id": replicate_id,
            "arm": arm,
            "status": "failed",
            "cell_root": str(cell_root),
            "failure_stage": status.get("failure_stage"),
            "failure_errors": runner_errors,
            "frozen_baseline_auprc": float(execution["baseline_metric"][TASK_ID]),
            "observed_round_1_incumbent_auprc": starter,
            "rounds": [
                {
                    "round": 1,
                    "proposal_only": True,
                    "hypothesis_id": hypothesis.get("hypothesis_id"),
                    "hypothesis_statement": hypothesis.get("statement"),
                    "hypothesis_mechanism": hypothesis.get("mechanism"),
                    "prior_decision": trace.get("prior_decision"),
                    "retrieval_decision": trace.get("retrieval_decision"),
                    "factor_ids_used": trace.get("property_ids_used"),
                    "factor_used": factor_used,
                    "candidate_auprc": None,
                    "candidate_valid": False,
                    "candidate_promoted": False,
                    "final_auprc": None,
                    "final_valid": False,
                    "trace_valid": False,
                    "trace_errors": trace_errors,
                    "model_tokens": int(report.get("model_tokens") or 0),
                    "wall_time_seconds": float(report.get("wall_time_seconds") or 0.0),
                    "evaluation_split": None,
                }
            ],
            "normalized_best_so_far_area": None,
        },
        violations,
    )


def analyze(
    experiment_root: Path, *, mapping_review_path: Path | None = None
) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    protocol = _load(root / "FORMAL_PROTOCOL.json")
    execution = _load(root / "execution_manifest.json")
    if (
        protocol.get("protocol_id") != PROTOCOL_ID
        or protocol.get("status") != "frozen_before_deepscientist_outcomes"
        or protocol.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError("fresh GNW formal protocol is not frozen public-only")
    if protocol.get("rows") is None or len(protocol["rows"]) != len(ARMS) * len(
        REPLICATE_IDS
    ):
        raise ValueError("frozen GNW protocol row count mismatch")
    baseline = float(execution["baseline_metric"][TASK_ID])
    expected_keys = {(replicate, arm) for replicate in REPLICATE_IDS for arm in ARMS}
    cells_by_key: dict[tuple[int, str], Path] = {}
    status_by_key: dict[tuple[int, str], dict[str, Any]] = {}
    violations: list[str] = []
    for status_path in (root / "campaigns" / "development").glob(
        "cell-*/cell_status.json"
    ):
        status = _load(status_path)
        key = (int(status.get("replicate_id") or -1), str(status.get("arm")))
        if key not in expected_keys:
            continue
        if key in cells_by_key:
            raise ValueError(f"duplicate fresh GNW cell: {key}")
        if (
            status.get("status") not in {"complete", "failed"}
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
        ):
            raise ValueError(f"nonterminal or ineligible fresh GNW cell: {key}")
        if status.get("status") == "complete" and status.get(
            "completed_rounds"
        ) != list(range(1, ROUNDS + 1)):
            raise ValueError(f"completed fresh GNW cell has missing rounds: {key}")
        cells_by_key[key] = status_path.parent
        status_by_key[key] = status
    ledger_by_replicate: dict[int, dict[str, Any]] = {}
    for replicate in REPLICATE_IDS:
        ledger = _load(root / f"REPLICATE_{replicate}_RUN_LEDGER.json")
        ledger_by_replicate[replicate] = ledger
        ledger_rows = ledger.get("cells")
        if not isinstance(ledger_rows, list) or not ledger_rows:
            raise ValueError(f"replicate {replicate} ledger has no terminal rows")
        ledger_arms = [str(row.get("arm")) for row in ledger_rows]
        expected_order = list(ARM_ORDERS[replicate])
        if ledger.get("status") == "complete":
            if ledger_arms != expected_order or any(
                not isinstance(row.get("status"), dict)
                or row["status"].get("status") != "complete"
                for row in ledger_rows
            ):
                violations.append(f"replicate={replicate}:complete_ledger_mismatch")
        elif ledger.get("status") == "failed":
            prefix = expected_order[: len(ledger_rows)]
            last = ledger_rows[-1].get("status")
            if (
                ledger_arms != prefix
                or not isinstance(last, dict)
                or last.get("status") != "failed"
                or last.get("automatic_retry") is not False
            ):
                violations.append(f"replicate={replicate}:failed_ledger_mismatch")
        else:
            raise ValueError(f"replicate {replicate} ledger is not terminal")

    cells: list[dict[str, Any]] = []
    for replicate in REPLICATE_IDS:
        ledger = ledger_by_replicate[replicate]
        ledger_arms = [str(row.get("arm")) for row in ledger["cells"]]
        for arm in ARM_ORDERS[replicate]:
            key = (replicate, arm)
            status = status_by_key.get(key)
            if status is None:
                if ledger.get("status") != "failed" or arm in ledger_arms:
                    raise ValueError(f"unexplained missing fresh GNW cell: {key}")
                cells.append(
                    {
                        "replicate_id": replicate,
                        "arm": arm,
                        "status": "not_run_after_terminal_failure",
                        "cell_root": None,
                        "frozen_baseline_auprc": baseline,
                        "observed_round_1_incumbent_auprc": None,
                        "rounds": [],
                        "normalized_best_so_far_area": None,
                    }
                )
                continue
            if status.get("status") == "failed":
                cell, failed_violations = _failed_cell_row(
                    experiment_root=root,
                    cell_root=cells_by_key[key],
                    arm=arm,
                    replicate_id=replicate,
                    execution=execution,
                )
                cells.append(cell)
                violations.extend(failed_violations)
                continue
            round_rows: list[dict[str, Any]] = []
            for round_index in range(1, ROUNDS + 1):
                row, round_violations = _round_row(
                    experiment_root=root,
                    cell_root=cells_by_key[key],
                    arm=arm,
                    replicate_id=replicate,
                    round_index=round_index,
                    execution=execution,
                )
                round_rows.append(row)
                violations.extend(round_violations)
            final_values = [float(row["final_auprc"]) for row in round_rows]
            cells.append(
                {
                    "replicate_id": replicate,
                    "arm": arm,
                    "status": "complete",
                    "cell_root": str(cells_by_key[key]),
                    "frozen_baseline_auprc": baseline,
                    "observed_round_1_incumbent_auprc": float(
                        _load(
                            cells_by_key[key]
                            / "rounds"
                            / "round_001"
                            / "agent_report.json"
                        )["public_selection"]["incumbent_metric"]
                    ),
                    "rounds": round_rows,
                    "normalized_best_so_far_area": _normalized_best_so_far_area(
                        final_values, baseline
                    ),
                }
            )
    paired = _paired_summary(cells)
    all_rounds = [row for cell in cells for row in cell["rounds"]]
    schedule_complete = all(cell["status"] == "complete" for cell in cells)
    terminal_failures = [cell for cell in cells if cell["status"] == "failed"]
    literature_round_one = [
        {
            "replicate_id": int(cell["replicate_id"]),
            **cell["rounds"][0],
        }
        for cell in cells
        if cell["arm"] == "LITERATURE_PRIOR"
    ]
    factor_claim_count = sum(bool(row["factor_used"]) for row in literature_round_one)
    factor_use_count = sum(
        bool(row["factor_used"]) and bool(row["trace_valid"])
        for row in literature_round_one
    )
    review = _mapping_review(mapping_review_path, literature_round_one)
    execution_integrity_passed = not violations
    all_candidates_valid = schedule_complete and all(
        bool(row["candidate_valid"]) for row in all_rounds
    )
    all_traces_valid = schedule_complete and all(
        bool(row["trace_valid"]) for row in all_rounds
    )
    gate = _gate(
        paired=paired,
        all_candidates_valid=all_candidates_valid,
        all_traces_valid=all_traces_valid,
        factor_use_count=factor_use_count,
        mapping_review_passed=bool(review["all_used_factor_hypotheses_pass"]),
        execution_integrity_passed=execution_integrity_passed,
    )
    starters = [
        float(cell["observed_round_1_incumbent_auprc"])
        for cell in cells
        if _finite(cell["observed_round_1_incumbent_auprc"])
    ]
    return {
        "contract_version": "egab.gnw_fresh_deepscientist_analysis.v1",
        "status": "public_gate_passed" if gate["passed"] else "public_gate_failed",
        "protocol_id": PROTOCOL_ID,
        "task_id": TASK_ID,
        "framework": "deepscientist",
        "model": execution["execution_model"],
        "reasoning_effort": execution["execution_reasoning_effort"],
        "hidden_metrics_used": False,
        "candidate_metric_imputation_used": False,
        "schedule_complete": schedule_complete,
        "terminal_failure_count": len(terminal_failures),
        "terminal_failures": [
            {
                "replicate_id": cell["replicate_id"],
                "arm": cell["arm"],
                "failure_stage": cell["failure_stage"],
                "failure_errors": cell["failure_errors"],
            }
            for cell in terminal_failures
        ],
        "frozen_baseline_auprc": baseline,
        "observed_round_1_incumbent_auprc_values": starters,
        "maximum_absolute_starter_drift": max(
            abs(value - baseline) for value in starters
        ),
        "cells": cells,
        "paired_comparison": paired,
        "all_candidates_valid": all_candidates_valid,
        "all_evidence_use_traces_valid": all_traces_valid,
        "literature_round_1_factor_use_count": factor_use_count,
        "literature_round_1_factor_claim_count": factor_claim_count,
        "literature_round_1_hypotheses": literature_round_one,
        "source_task_mapping_review": review,
        "execution_integrity": {
            "passed": execution_integrity_passed,
            "violations": violations,
            "terminal_failure_was_not_retried": all(
                cell["status"] != "failed"
                or status_by_key[(int(cell["replicate_id"]), str(cell["arm"]))].get(
                    "automatic_retry"
                )
                is False
                for cell in cells
            ),
        },
        "public_gate": gate,
        "decision": (
            "advance_to_autoresearch"
            if gate["passed"]
            else "stop_before_autoresearch_and_report_negative"
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    def metric(value: object, *, signed: bool = False) -> str:
        if not _finite(value):
            return "INVALID"
        return f"{float(value):+.6f}" if signed else f"{float(value):.6f}"

    paired = report["paired_comparison"]
    lines = [
        "# Fresh GNW DeepScientist Public Gate",
        "",
        f"Decision: **{report['decision']}**.",
        "",
        "| Replicate | Uniform round 1 | Literature round 1 | L-U | Winner | L-U area |",
        "|---:|---:|---:|---:|---|---:|",
    ]
    for row in paired["pairs"]:
        lines.append(
            f"| {row['replicate_id']} | "
            f"{metric(row['uniform_round_1_candidate_auprc'])} | "
            f"{metric(row['literature_round_1_candidate_auprc'])} | "
            f"{metric(row['literature_minus_uniform_round_1_auprc'], signed=True)} | "
            f"{row['winner']} | "
            f"{metric(row['literature_minus_uniform_normalized_area'], signed=True)} |"
        )
    lines.extend(
        [
            "",
            f"Mean round-1 L-U: "
            f"`{metric(paired['mean_literature_minus_uniform_round_1_auprc'], signed=True)}`; "
            f"Literature wins: `{paired['literature_wins']}/3`; mean normalized-area "
            f"L-U: "
            f"`{metric(paired['mean_literature_minus_uniform_normalized_area'], signed=True)}`.",
            f"Observed complete pairs: `{paired['observed_pair_count']}/3`; observed-only "
            f"round-1 mean L-U: "
            f"`{metric(paired['observed_mean_literature_minus_uniform_round_1_auprc'], signed=True)}`. "
            "Observed-only summaries are descriptive and do not replace the frozen endpoint.",
            "",
            "## Frozen Gate",
            "",
        ]
    )
    for name, passed in report["public_gate"]["checks"].items():
        lines.append(f"- [{'x' if passed else ' '}] `{name}`")
    if report["terminal_failures"]:
        lines.extend(["", "## Terminal Failure", ""])
        for failure in report["terminal_failures"]:
            lines.append(
                f"- Replicate `{failure['replicate_id']}` `{failure['arm']}` failed at "
                f"`{failure['failure_stage']}`: "
                + "; ".join(str(error) for error in failure["failure_errors"])
            )
    lines.extend(
        [
            "",
            "No hidden case or metric was generated or used. Round-1 candidate metrics are raw "
            "controller evaluations, including rejected candidates; no metric was imputed. The "
            f"maximum observed starter drift from the frozen baseline was "
            f"`{report['maximum_absolute_starter_drift']:.9f}`.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--mapping-review", type=Path)
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--markdown-output", type=Path)
    args = parser.parse_args(argv)
    report = analyze(
        args.experiment_root,
        mapping_review_path=args.mapping_review,
    )
    json_output = (
        args.json_output or args.experiment_root / "DEEPSCIENTIST_ANALYSIS.json"
    )
    markdown_output = (
        args.markdown_output or args.experiment_root / "DEEPSCIENTIST_ANALYSIS.md"
    )
    atomic_write_json(json_output, report)
    markdown_output.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
