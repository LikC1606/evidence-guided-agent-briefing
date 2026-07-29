#!/usr/bin/env python3
"""Audit and analyze a public-only ADBench fixed-prior canary."""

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

from scripts.fixed_prior_v9_statistics import paired_arm_comparisons
from scripts.task_prior_contracts import atomic_write_json


GATE_CONTROLS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _factor_text_signature(payload: dict[str, Any]) -> str:
    normalized = json.loads(json.dumps(payload))
    for row in normalized.get("factors", []):
        if not isinstance(row, dict):
            continue
        row["probability_true"] = None
        row["probability_false"] = None
        row["log_odds_true"] = None
    return _canonical_sha256(normalized)


def analyze(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    plan = _load(experiment / "PUBLIC_DEVELOPMENT_PLAN.json")
    task_ids = execution.get("task_ids")
    if (
        not isinstance(task_ids, list)
        or len(task_ids) != 1
        or not isinstance(task_ids[0], str)
    ):
        raise ValueError("ADBench canary requires exactly one task ID")
    task_id = task_ids[0]
    arms = [str(value) for value in execution["arms"]]
    replicates = [str(value) for value in execution["formal_replicate_ids"]]
    expected = {(arm, replicate) for arm in arms for replicate in replicates}
    planned = {
        (str(row["arm"]), str(row["replicate_id"]))
        for row in plan["rows"]
        if isinstance(row, dict)
    }
    if planned != expected or len(plan["rows"]) != len(expected):
        raise ValueError("ADBench canary plan does not match the frozen factorial design")

    protocol = str(execution["protocol_id"])
    cells: dict[tuple[str, str], Path] = {}
    for status_path in (experiment / "campaigns" / "development").glob("cell-*/cell_status.json"):
        status = _load(status_path)
        if not str(status.get("cell_id") or "").startswith(protocol + "|"):
            continue
        key = (str(status.get("arm")), str(status.get("replicate_id")))
        if key in cells:
            raise ValueError(f"duplicate ADBench canary cell: {key}")
        cells[key] = status_path.parent
    if set(cells) != expected:
        raise ValueError("ADBench canary cells do not match the frozen plan")

    evaluator = str(execution["evaluator_sha256"][task_id])
    expected_rows = int(execution["public_row_count"])
    endpoint_rows: list[dict[str, Any]] = []
    validity_rows: list[dict[str, Any]] = []
    draw_audit: dict[str, Any] = {}
    prior_context_audit: dict[str, Any] = {}
    agent_reports: dict[tuple[str, str], dict[str, Any]] = {}
    violations: list[str] = []
    continuous_prior = (
        execution.get("prior_use_policy")
        == "continuous_expected_utility_open_proposal_space"
    )
    for arm, replicate in sorted(expected):
        cell = cells[(arm, replicate)]
        status = _load(cell / "cell_status.json")
        round_root = cell / "rounds" / "round_001"
        agent = _load(round_root / "agent_report.json")
        agent_reports[(arm, replicate)] = agent
        evaluation = _load(round_root / "evaluation.json")
        trace = _load(round_root / "evidence_use_trace.json")
        metrics = evaluation.get("metrics")
        selection = agent.get("public_selection")
        checks = {
            "complete": status.get("status") == "complete" and status.get("completed_rounds") == [1],
            "agent": agent.get("status") == "ok" and agent.get("model_invocations") == 1,
            "mechanism": agent.get("proposal_space") == "open" and agent.get("online_prior_update") is False,
            "selection": isinstance(selection, dict),
            "metrics": isinstance(metrics, dict)
            and metrics.get("status") == "ok"
            and metrics.get("submission_valid") is True
            and metrics.get("split") == "public"
            and metrics.get("row_count") == expected_rows
            and metrics.get("evaluator_sha256") == evaluator
            and _finite(metrics.get("average_precision")),
        }
        if arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"}:
            checks["prior_conditioned"] = (
                trace.get("prior_read") is True
                and trace.get("prior_decision") in {"used", "modified", "rejected"}
            )
            if continuous_prior:
                checks["continuous_prior"] = (
                    agent.get("prior_conditioning_mode")
                    == "continuous_expected_utility"
                    and agent.get("startup_draw_sha256") is None
                    and isinstance(agent.get("startup_prior_context_sha256"), str)
                    and len(agent["startup_prior_context_sha256"]) == 64
                )
        violations.extend(
            f"{arm}:{replicate}:{name}" for name, passed in checks.items() if not passed
        )
        if checks["metrics"] and isinstance(selection, dict):
            endpoint_rows.append(
                {
                    "framework": "autoresearch",
                    "arm": arm,
                    "replicate_id": replicate,
                    "average_precision": float(metrics["average_precision"]),
                    "candidate_promoted": selection.get("candidate_promoted") is True,
                    "method_sha256": hashlib.sha256(
                        (round_root / "method.py").read_bytes()
                    ).hexdigest(),
                }
            )
        validity_rows.append(
            {
                "arm": arm,
                "replicate_id": replicate,
                "candidate_valid": checks["agent"] and checks["metrics"],
            }
        )

    prior_arms = ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    if continuous_prior:
        contexts: dict[tuple[str, str], dict[str, Any]] = {}
        for replicate in replicates:
            for arm in prior_arms:
                round_root = cells[(arm, replicate)] / "rounds" / "round_001"
                payload = _load(round_root / "task_start_prior.json")
                contexts[(arm, replicate)] = payload
                digest = _canonical_sha256(payload)
                if digest != agent_reports[(arm, replicate)].get(
                    "startup_prior_context_sha256"
                ):
                    violations.append(f"{arm}:{replicate}:prior_context_hash")
                if (round_root / "startup_prior_draw.json").exists():
                    violations.append(f"{arm}:{replicate}:legacy_startup_draw")
                if (
                    payload.get("conditioning_mode")
                    != "continuous_expected_utility"
                    or payload.get("joint_model")
                    != "independent_bernoulli_maximum_entropy"
                ):
                    violations.append(f"{arm}:{replicate}:prior_context_contract")
        invariant = {
            arm: len(
                {
                    _canonical_sha256(contexts[(arm, replicate)])
                    for replicate in replicates
                }
            )
            == 1
            for arm in prior_arms
        }
        exemplar = {arm: contexts[(arm, replicates[0])] for arm in prior_arms}
        factor_text_matched = len(
            {_factor_text_signature(payload) for payload in exemplar.values()}
        ) == 1
        assignments = {
            arm: tuple(
                float(row["probability_true"]) for row in payload["factors"]
            )
            for arm, payload in exemplar.items()
        }
        assignments_distinct = len(set(assignments.values())) == len(prior_arms)
        prior_context_audit = {
            "conditioning_mode": "continuous_expected_utility",
            "replicate_invariant_by_arm": invariant,
            "factor_text_matched": factor_text_matched,
            "probability_assignments_distinct": assignments_distinct,
            "probability_assignments": assignments,
            "legacy_startup_draw_absent": True,
        }
        if not all(invariant.values()):
            violations.append("continuous_prior:replicate_variation")
        if not factor_text_matched:
            violations.append("continuous_prior:factor_text_mismatch")
        if not assignments_distinct:
            violations.append("continuous_prior:probability_assignments")
    else:
        for replicate in replicates:
            draws: dict[str, list[float]] = {}
            for arm in prior_arms:
                path = cells[(arm, replicate)] / "rounds" / "round_001" / "startup_prior_draw.json"
                payload = _load(path)
                draws[arm] = [float(row["draw"]) for row in payload["factors"]]
            matched = len({tuple(value) for value in draws.values()}) == 1
            draw_audit[replicate] = {"matched": matched, "draws": draws}
            if not matched:
                violations.append(f"replicate-{replicate}:common_random_numbers")
    if violations or len(endpoint_rows) != len(expected):
        raise ValueError("ADBench canary audit failed: " + ", ".join(violations))

    comparisons = paired_arm_comparisons(
        endpoint_rows,
        treatment="LITERATURE_PRIOR",
        controls=tuple(arm for arm in arms if arm != "LITERATURE_PRIOR"),
        metric_field="average_precision",
        metric_direction="increase",
    )
    gate_checks = {
        control: {
            "passed": float(comparisons[control]["mean_difference"]) > 0.0
            and int(comparisons[control]["wins"]) > int(comparisons[control]["losses"]),
            "mean_difference": comparisons[control]["mean_difference"],
            "wins": comparisons[control]["wins"],
            "losses": comparisons[control]["losses"],
        }
        for control in GATE_CONTROLS
    }
    passed = all(row["passed"] for row in gate_checks.values())
    summary = {
        arm: {
            "values": [
                row["average_precision"] for row in endpoint_rows if row["arm"] == arm
            ],
            "mean": statistics.mean(
                row["average_precision"] for row in endpoint_rows if row["arm"] == arm
            ),
        }
        for arm in arms
    }
    report = {
        "contract_version": (
            "egab.adbench_fixed_prior_canary.v2"
            if continuous_prior
            else "egab.adbench_fixed_prior_canary.v1"
        ),
        "status": "complete",
        "task_id": task_id,
        "decision": (
            "expand_same_frozen_protocol" if passed else "stop_canary_efficacy_gate_failed"
        ),
        "claim_status": "promising_public_canary" if passed else "not_supported_on_public_canary",
        "cell_count": len(endpoint_rows),
        "valid_cell_count": sum(row["candidate_valid"] for row in validity_rows),
        "arm_summary": summary,
        "literature_paired_comparisons": comparisons,
        "continuation_gate": {
            "policy": "positive_paired_mean_and_more_wins_than_losses_against_each_primary_control",
            "controls": list(GATE_CONTROLS),
            "checks": gate_checks,
            "passed": passed,
        },
        "common_random_number_audit": draw_audit,
        "prior_context_audit": prior_context_audit,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
    }
    atomic_write_json(experiment / "PUBLIC_CANARY_ANALYSIS.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(args.root)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
