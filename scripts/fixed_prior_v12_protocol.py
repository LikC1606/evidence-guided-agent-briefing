#!/usr/bin/env python3
"""Preregister and analyze complete V12 multi-round fixed-prior blocks."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from scripts.generate_fixed_prior_arms import ALL_ARMS, MAIN_ARMS
from scripts.task_belief_contracts import canonical_sha256


PROTOCOL_CONTRACT = "egab.fixed_prior_v12_protocol.v1"
ANALYSIS_CONTRACT = "egab.fixed_prior_v12_analysis.v1"
PHASES = {"mechanism_pilot", "paper"}
PRIMARY_CONTRASTS = (
    "LITERATURE_PRIOR-NATIVE",
    "LITERATURE_PRIOR-UNIFORM_PRIOR",
)
CORE_MECHANISM_CONTRASTS = (
    "EVIDENCE_ONLY-NATIVE",
    "UNIFORM_PRIOR-EVIDENCE_ONLY",
    "LITERATURE_PRIOR-UNIFORM_PRIOR",
)
ASSIGNMENT_SPECIFICITY_CONTRASTS = (
    "LITERATURE_PRIOR-PERMUTED_PRIOR",
)
MECHANISM_CONTRASTS = (
    *CORE_MECHANISM_CONTRASTS,
    *ASSIGNMENT_SPECIFICITY_CONTRASTS,
)
COST_METRICS = (
    "input_tokens",
    "wall_time_seconds",
    "startup_knowledge_bytes",
)


def build_v12_protocol(
    *,
    protocol_id: str,
    task_ids: list[str],
    frameworks: list[str],
    replicate_ids: list[int],
    rounds: int,
    phase: str,
    attrition_report: dict[str, Any],
    include_permuted: bool = False,
) -> dict[str, object]:
    arms = ALL_ARMS if include_permuted else MAIN_ARMS
    mechanism_contrasts = (
        MECHANISM_CONTRASTS if include_permuted else CORE_MECHANISM_CONTRASTS
    )
    result: dict[str, object] = {
        "contract_version": PROTOCOL_CONTRACT,
        "protocol_id": protocol_id,
        "phase": phase,
        "task_ids": task_ids,
        "frameworks": frameworks,
        "replicate_ids": replicate_ids,
        "rounds": rounds,
        "arms": list(arms),
        "primary_metric": "normalized_best_so_far_auc",
        "primary_contrasts": list(PRIMARY_CONTRASTS),
        "mechanism_contrasts": list(mechanism_contrasts),
        "cost_metrics": list(COST_METRICS),
        "invalid_run_policy": "intent_to_treat_zero_utility",
        "admission_policy": "conditional_novelty_and_decision_separation",
        "attrition_report_sha256": canonical_sha256(attrition_report),
    }
    errors = validate_v12_protocol(result, attrition_report=attrition_report)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_v12_protocol(
    payload: object, *, attrition_report: dict[str, Any] | None = None
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PROTOCOL_CONTRACT
    ):
        return ["invalid V12 protocol contract"]
    errors: list[str] = []
    expected = {
        "contract_version",
        "protocol_id",
        "phase",
        "task_ids",
        "frameworks",
        "replicate_ids",
        "rounds",
        "arms",
        "primary_metric",
        "primary_contrasts",
        "mechanism_contrasts",
        "cost_metrics",
        "invalid_run_policy",
        "admission_policy",
        "attrition_report_sha256",
    }
    if set(payload) != expected:
        errors.append("V12 protocol fields do not match the contract")
    phase = payload.get("phase")
    if phase not in PHASES:
        errors.append("V12 protocol phase is invalid")
    tasks = payload.get("task_ids")
    minimum_tasks = 3 if phase == "paper" else 2
    if not isinstance(tasks, list) or len(tasks) < minimum_tasks or len(tasks) != len(
        set(tasks)
    ):
        errors.append("V12 protocol has insufficient or duplicate tasks")
    frameworks = payload.get("frameworks")
    if not isinstance(frameworks, list) or not frameworks or not set(frameworks) <= {
        "autoresearch",
        "deepscientist",
    }:
        errors.append("V12 protocol frameworks are invalid")
    if phase == "paper" and set(frameworks or []) != {
        "autoresearch",
        "deepscientist",
    }:
        errors.append("paper V12 protocol requires both research agents")
    replicates = payload.get("replicate_ids")
    minimum_replicates = 6 if phase == "paper" else 3
    if (
        not isinstance(replicates, list)
        or len(replicates) < minimum_replicates
        or len(replicates) != len(set(replicates))
        or not all(type(value) is int and value >= 0 for value in replicates)
    ):
        errors.append("V12 protocol has insufficient or invalid replicates")
    if type(payload.get("rounds")) is not int or int(payload.get("rounds") or 0) < 3:
        errors.append("V12 protocol requires at least three rounds")
    arms = payload.get("arms")
    if arms not in (list(MAIN_ARMS), list(ALL_ARMS)):
        errors.append("V12 protocol arms must be the four core arms with optional Permuted")
    if payload.get("primary_metric") != "normalized_best_so_far_auc":
        errors.append("V12 protocol primary metric is invalid")
    if payload.get("primary_contrasts") != list(PRIMARY_CONTRASTS):
        errors.append("V12 protocol primary contrasts are invalid")
    expected_mechanism_contrasts = (
        list(MECHANISM_CONTRASTS)
        if arms == list(ALL_ARMS)
        else list(CORE_MECHANISM_CONTRASTS)
    )
    if payload.get("mechanism_contrasts") != expected_mechanism_contrasts:
        errors.append("V12 protocol mechanism contrasts are invalid")
    if payload.get("cost_metrics") != list(COST_METRICS):
        errors.append("V12 protocol cost metrics are incomplete")
    if payload.get("invalid_run_policy") != "intent_to_treat_zero_utility":
        errors.append("V12 protocol invalid-run policy is invalid")
    if (
        payload.get("admission_policy")
        != "conditional_novelty_and_decision_separation"
    ):
        errors.append("V12 protocol admission policy is invalid")
    if attrition_report is not None:
        if payload.get("attrition_report_sha256") != canonical_sha256(attrition_report):
            errors.append("V12 protocol attrition report hash mismatch")
        admitted = {
            str(row.get("task_id"))
            for row in attrition_report.get("tasks", [])
            if isinstance(row, dict) and row.get("decision") == "admitted"
        }
        if isinstance(tasks, list) and not set(tasks) <= admitted:
            errors.append("V12 protocol includes a task absent from admitted attrition rows")
    return errors


def build_attrition_report(audits: list[dict[str, Any]]) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for audit in audits:
        task_id = str(audit.get("task_id") or "")
        if not task_id or task_id in seen:
            raise ValueError("attrition audits require unique task IDs")
        if audit.get("status") not in {"admitted", "rejected"}:
            raise ValueError(f"attrition audit status is invalid for {task_id}")
        seen.add(task_id)
        rows.append(
            {
                "task_id": task_id,
                "decision": audit["status"],
                "reason_codes": audit.get("reason_codes", []),
                "eligible_factor_count": len(
                    audit.get("eligible_factor_ids", [])
                ),
                "admission_audit_sha256": canonical_sha256(audit),
            }
        )
    rows.sort(key=lambda row: str(row["task_id"]))
    return {
        "contract_version": "egab.fixed_prior_attrition.v1",
        "screened_task_count": len(rows),
        "admitted_task_count": sum(row["decision"] == "admitted" for row in rows),
        "rejected_task_count": sum(row["decision"] == "rejected" for row in rows),
        "tasks": rows,
    }


def _number(value: object, field: str, *, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or (nonnegative and number < 0.0):
        raise ValueError(f"{field} is invalid")
    return number


def analyze_v12_results(
    protocol: dict[str, Any], rows: list[dict[str, Any]]
) -> dict[str, object]:
    errors = validate_v12_protocol(protocol)
    if errors:
        raise ValueError("; ".join(errors))
    expected_keys = {
        (task, framework, replicate, arm, round_index)
        for task in protocol["task_ids"]
        for framework in protocol["frameworks"]
        for replicate in protocol["replicate_ids"]
        for arm in protocol["arms"]
        for round_index in range(1, int(protocol["rounds"]) + 1)
    }
    observed: dict[tuple[object, ...], dict[str, Any]] = {}
    required_fields = {
        "task_id",
        "framework",
        "replicate_id",
        "arm",
        "round",
        "normalized_utility",
        "valid",
        "input_tokens",
        "wall_time_seconds",
        "startup_knowledge_bytes",
    }
    for row in rows:
        if set(row) != required_fields:
            raise ValueError("V12 result row fields do not match the contract")
        key = (
            row["task_id"],
            row["framework"],
            row["replicate_id"],
            row["arm"],
            row["round"],
        )
        if key in observed:
            raise ValueError(f"duplicate V12 result row: {key}")
        if not isinstance(row["valid"], bool):
            raise ValueError("V12 result valid flag must be boolean")
        utility = _number(row["normalized_utility"], "normalized_utility")
        if not 0.0 <= utility <= 1.0:
            raise ValueError("normalized_utility must be in [0, 1]")
        for field in COST_METRICS:
            _number(row[field], field, nonnegative=True)
        observed[key] = row
    missing = expected_keys - set(observed)
    unexpected = set(observed) - expected_keys
    if missing or unexpected:
        raise ValueError(
            f"incomplete V12 block: missing={len(missing)}, unexpected={len(unexpected)}"
        )

    auc_by_block_arm: dict[tuple[str, str, int, str], float] = {}
    final_by_block_arm: dict[tuple[str, str, int, str], float] = {}
    costs: dict[str, dict[str, list[float]]] = {
        arm: {field: [] for field in COST_METRICS} for arm in protocol["arms"]
    }
    invalid_count = 0
    for task in protocol["task_ids"]:
        for framework in protocol["frameworks"]:
            for replicate in protocol["replicate_ids"]:
                for arm in protocol["arms"]:
                    best = 0.0
                    trajectory: list[float] = []
                    for round_index in range(1, int(protocol["rounds"]) + 1):
                        row = observed[(task, framework, replicate, arm, round_index)]
                        utility = (
                            float(row["normalized_utility"]) if row["valid"] else 0.0
                        )
                        invalid_count += int(not row["valid"])
                        best = max(best, utility)
                        trajectory.append(best)
                        for field in COST_METRICS:
                            costs[arm][field].append(float(row[field]))
                    auc_by_block_arm[(task, framework, replicate, arm)] = sum(
                        trajectory
                    ) / len(trajectory)
                    final_by_block_arm[(task, framework, replicate, arm)] = trajectory[-1]

    contrasts: dict[str, dict[str, object]] = {}
    for contrast in (*protocol["primary_contrasts"], *protocol["mechanism_contrasts"]):
        treatment, control = contrast.split("-")
        differences = [
            auc_by_block_arm[(task, framework, replicate, treatment)]
            - auc_by_block_arm[(task, framework, replicate, control)]
            for task in protocol["task_ids"]
            for framework in protocol["frameworks"]
            for replicate in protocol["replicate_ids"]
        ]
        contrasts[contrast] = {
            "mean_difference": sum(differences) / len(differences),
            "wins": sum(value > 0.0 for value in differences),
            "ties": sum(value == 0.0 for value in differences),
            "losses": sum(value < 0.0 for value in differences),
            "paired_differences": differences,
        }

    group_gates: list[dict[str, object]] = []
    required_wins = math.ceil(2 * len(protocol["replicate_ids"]) / 3)
    for task in protocol["task_ids"]:
        for framework in protocol["frameworks"]:
            checks: dict[str, object] = {}
            passed = True
            for control in ("NATIVE", "UNIFORM_PRIOR"):
                differences = [
                    auc_by_block_arm[
                        (task, framework, replicate, "LITERATURE_PRIOR")
                    ]
                    - auc_by_block_arm[(task, framework, replicate, control)]
                    for replicate in protocol["replicate_ids"]
                ]
                wins = sum(value > 0.0 for value in differences)
                mean = sum(differences) / len(differences)
                check_passed = mean > 0.0 and wins >= required_wins
                passed = passed and check_passed
                checks[control] = {
                    "mean_difference": mean,
                    "wins": wins,
                    "required_wins": required_wins,
                    "passed": check_passed,
                }
            group_gates.append(
                {
                    "task_id": task,
                    "framework": framework,
                    "passed": passed,
                    "checks": checks,
                }
            )
    cost_summary = {
        arm: {
            field: sum(values) / len(values)
            for field, values in arm_costs.items()
        }
        for arm, arm_costs in costs.items()
    }
    mechanism_passed = all(row["passed"] for row in group_gates)
    return {
        "contract_version": ANALYSIS_CONTRACT,
        "protocol_id": protocol["protocol_id"],
        "status": "complete",
        "claim_status": (
            "mechanism_pilot_supported"
            if mechanism_passed and protocol["phase"] == "mechanism_pilot"
            else "paper_efficacy_supported"
            if mechanism_passed and protocol["phase"] == "paper"
            else "not_supported"
        ),
        "block_count": len(auc_by_block_arm),
        "row_count": len(rows),
        "invalid_run_count": invalid_count,
        "invalid_run_rate": invalid_count / len(rows),
        "contrasts": contrasts,
        "task_framework_gates": group_gates,
        "cost_summary": cost_summary,
        "literature_mean_final_utility": sum(
            value
            for (*_, arm), value in final_by_block_arm.items()
            if arm == "LITERATURE_PRIOR"
        )
        / (
            len(protocol["task_ids"])
            * len(protocol["frameworks"])
            * len(protocol["replicate_ids"])
        ),
    }
