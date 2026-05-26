#!/usr/bin/env python3
"""Diagnose EGAB failure modes from artifacts and post-run logs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


FAILURE_TYPES = {
    "retrieval_mismatch",
    "weak_route_compilation",
    "brief_ignored",
    "invalid_proposal",
    "endpoint_variance",
    "post_hoc_contamination",
    "valid_run_curation_risk",
}
FAILURE_DIAGNOSIS_VERSION = "egab.failure_diagnosis.v1"

OFFTASK_TERMS = {
    "quantum",
    "protein",
    "robotics",
    "diffusion",
    "vision",
    "asr",
    "hallucination",
}


def read_json(path: Path | None) -> Any:
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def add_failure(failures: list[dict[str, Any]], failure_type: str, evidence: str, severity: str = "medium") -> None:
    if failure_type not in FAILURE_TYPES:
        raise ValueError(f"unknown failure type: {failure_type}")
    failures.append({"type": failure_type, "severity": severity, "evidence": evidence})


def text_blob(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False).lower()


def route_runs(route_payload: Any) -> list[dict[str, Any]]:
    if isinstance(route_payload, dict):
        runs = route_payload.get("runs")
        return runs if isinstance(runs, list) else []
    if isinstance(route_payload, list):
        return route_payload
    return []


def diagnose_policy(policy_ir: Any, rejected_sources: Any, failures: list[dict[str, Any]]) -> None:
    if isinstance(policy_ir, dict):
        route_clusters = policy_ir.get("route_clusters") if isinstance(policy_ir.get("route_clusters"), list) else []
        abstention = policy_ir.get("abstention") if isinstance(policy_ir.get("abstention"), dict) else {}
        evidence_text = text_blob(policy_ir.get("evidence_cards", []))
        if route_clusters == [] or abstention.get("no_strong_route_available") is True:
            add_failure(
                failures,
                "weak_route_compilation",
                "policy_ir has no route clusters or abstains with no_strong_route_available=true",
                "high",
            )
        if any(term in evidence_text for term in OFFTASK_TERMS):
            add_failure(
                failures,
                "retrieval_mismatch",
                "policy_ir evidence cards contain off-task terms",
                "high",
            )
    rejected_text = text_blob(rejected_sources)
    if rejected_sources and ("off-task" in rejected_text or "mismatch" in rejected_text or any(term in rejected_text for term in OFFTASK_TERMS)):
        add_failure(
            failures,
            "retrieval_mismatch",
            "rejected sources indicate off-task or mismatched retrieval",
            "high",
        )


def diagnose_routes(route_payload: Any, failures: list[dict[str, Any]]) -> None:
    runs = route_runs(route_payload)
    if not runs:
        return
    for run in runs:
        arm = str(run.get("arm", "")).lower()
        frontier_adoption = numeric(run.get("frontier_adoption_rate"))
        invalid_rate = numeric(run.get("invalid_proposal_rate"))
        repeat_rate = numeric(run.get("repeat_failure_rate"))
        rounds = numeric(run.get("rounds"))
        time_to_best = numeric(run.get("time_to_best_round"))
        if arm in {"egab", "full_brief_free", "treatment"} and frontier_adoption is not None and frontier_adoption <= 0.05:
            add_failure(
                failures,
                "brief_ignored",
                f"{run.get('arm')} frontier_adoption_rate={frontier_adoption}",
                "high",
            )
        if invalid_rate is not None and invalid_rate >= 0.3:
            add_failure(
                failures,
                "invalid_proposal",
                f"{run.get('arm')} invalid_proposal_rate={invalid_rate}",
                "high",
            )
        if repeat_rate is not None and repeat_rate >= 0.3:
            add_failure(
                failures,
                "invalid_proposal",
                f"{run.get('arm')} repeat_failure_rate={repeat_rate}",
                "medium",
            )
        if arm in {"egab", "full_brief_free", "treatment"} and rounds and time_to_best and time_to_best / rounds >= 0.8:
            add_failure(
                failures,
                "endpoint_variance",
                f"{run.get('arm')} time_to_best_round={time_to_best} late in {rounds} rounds",
                "medium",
            )

    control_runs = [run for run in runs if str(run.get("arm", "")).lower() in {"control", "control_free"}]
    treatment_runs = [run for run in runs if str(run.get("arm", "")).lower() in {"egab", "full_brief_free", "treatment"}]
    if control_runs and treatment_runs:
        control_entropy = average_metric(control_runs, "route_entropy")
        treatment_entropy = average_metric(treatment_runs, "route_entropy")
        control_invalid = average_metric(control_runs, "invalid_proposal_rate")
        treatment_invalid = average_metric(treatment_runs, "invalid_proposal_rate")
        if control_entropy is not None and treatment_entropy is not None and abs(control_entropy - treatment_entropy) <= 0.05:
            if control_invalid == treatment_invalid:
                add_failure(
                    failures,
                    "endpoint_variance",
                    "control and treatment have similar route entropy and invalid proposal rates; endpoint differences may be variance-dominated",
                    "medium",
                )


def diagnose_valid_curation(valid_payload: Any, failures: list[dict[str, Any]]) -> None:
    if not isinstance(valid_payload, dict):
        return
    tables = valid_payload.get("tables")
    if not isinstance(tables, dict):
        return
    for table_name, table in tables.items():
        if not isinstance(table, dict):
            continue
        excluded = numeric(table.get("excluded_rows")) or 0
        included = numeric(table.get("included_rows")) or 0
        if excluded > included:
            add_failure(
                failures,
                "valid_run_curation_risk",
                f"{table_name} excluded_rows={excluded} exceeds included_rows={included}",
                "medium",
            )


def diagnose_local_feedback(local_feedback: Any, failures: list[dict[str, Any]]) -> None:
    if not isinstance(local_feedback, dict):
        return
    feedback_text = text_blob(local_feedback)
    leakage_safe = local_feedback.get("leakage_safe") is True
    if not leakage_safe and any(term in feedback_text for term in ["current ablation", "control won", "treatment", "matched control"]):
        add_failure(
            failures,
            "post_hoc_contamination",
            "local_feedback references current ablation/control/treatment results without leakage_safe=true",
            "high",
        )


def numeric(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def average_metric(rows: list[dict[str, Any]], key: str) -> float | None:
    values = [numeric(row.get(key)) for row in rows]
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def deduplicate(failures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    output = []
    for failure in failures:
        key = (str(failure["type"]), str(failure["evidence"]))
        if key in seen:
            continue
        seen.add(key)
        output.append(failure)
    return output


def diagnose(args: argparse.Namespace) -> dict[str, Any]:
    failures: list[dict[str, Any]] = []
    policy_ir = read_json(args.policy_ir)
    rejected_sources = read_json(args.rejected_sources)
    route_summary = read_json(args.route_summary)
    valid_run_summary = read_json(args.valid_run_summary)
    local_feedback = read_json(args.local_feedback)

    diagnose_policy(policy_ir, rejected_sources, failures)
    diagnose_routes(route_summary, failures)
    diagnose_valid_curation(valid_run_summary, failures)
    diagnose_local_feedback(local_feedback, failures)
    failures = deduplicate(failures)

    return {
        "contract_version": FAILURE_DIAGNOSIS_VERSION,
        "status": "diagnosed",
        "failure_count": len(failures),
        "failures": failures,
        "diagnostic_boundary": "Heuristic post-run diagnosis. Use for failure analysis, not as proof of endpoint causality.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-ir", type=Path)
    parser.add_argument("--rejected-sources", type=Path)
    parser.add_argument("--route-summary", type=Path)
    parser.add_argument("--valid-run-summary", type=Path)
    parser.add_argument("--local-feedback", type=Path)
    args = parser.parse_args()
    print(json.dumps(diagnose(args), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
