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
    "brief_not_actionable",
    "brief_ignored",
    "invalid_proposal",
    "endpoint_variance",
    "negative_endpoint_effect",
    "treatment_underperformed_control",
    "post_hoc_contamination",
    "valid_run_curation_risk",
}
FAILURE_DIAGNOSIS_VERSION = "egab.failure_diagnosis.v1"

REPAIR_ACTIONS = {
    "retrieval_mismatch": {
        "action_type": "tighten_retrieval_queries",
        "priority": 10,
        "rationale": "Retrieved evidence appears off-task; rebuild query terms from task context and rejected-source reasons before generating a new brief.",
    },
    "weak_route_compilation": {
        "action_type": "strengthen_policy_route_clusters",
        "priority": 20,
        "rationale": "Policy IR has no strong route clusters; require route families to include task fit, implementation surface, risk controls, and evidence IDs.",
    },
    "brief_not_actionable": {
        "action_type": "increase_brief_actionability",
        "priority": 25,
        "rationale": "Pipeline gate reports a non-actionable route section; rewrite the agent brief with a concrete first implementation action, supporting evidence IDs, and pivot conditions.",
    },
    "brief_ignored": {
        "action_type": "increase_brief_actionability",
        "priority": 30,
        "rationale": "Treatment proposals did not follow policy routes; make the next brief more executable with explicit route priority and pivot conditions.",
    },
    "invalid_proposal": {
        "action_type": "add_constraint_and_pivot_rules",
        "priority": 40,
        "rationale": "Runs produced invalid or repeated failed proposals; add allowed-edit constraints, contraindications, and pivot rules to the policy.",
    },
    "endpoint_variance": {
        "action_type": "prioritize_process_metrics",
        "priority": 50,
        "rationale": "Endpoint differences may be variance-dominated; use route metrics and replicated matched seeds before changing endpoint claims.",
    },
    "negative_endpoint_effect": {
        "action_type": "open_future_only_outcome_failure_review",
        "priority": 55,
        "rationale": "Treatment lost on the declared endpoint. Use this only to design future pre-registered repairs; do not recompile artifacts for completed runs.",
    },
    "treatment_underperformed_control": {
        "action_type": "compare_control_winner_route_for_future_policy",
        "priority": 56,
        "rationale": "Control found a stronger candidate than treatment under the matched slot. Audit route choice, execution setup, and pivot behavior for the next run only.",
    },
    "post_hoc_contamination": {
        "action_type": "quarantine_leaky_feedback",
        "priority": 60,
        "rationale": "Local feedback references current ablation outcomes; quarantine it from treatment-brief compilation.",
    },
    "valid_run_curation_risk": {
        "action_type": "tighten_valid_run_filter",
        "priority": 70,
        "rationale": "Excluded or invalid runs dominate the evidence surface; strengthen inclusion rules before reporting endpoint comparisons.",
    },
}

REPAIR_SPECS = {
    "tighten_retrieval_queries": {
        "target_stage": "retrieval",
        "system_change": "Regenerate retrieval questions from benchmark name, task objective, metric direction, allowed edit surface, and rejected-source reasons.",
        "artifact_targets": ["search_plan.json", "evidence_cards.json", "rejected_sources.json"],
        "validation_gates": ["retrieval_quality", "pipeline_gate"],
        "next_run_signals": ["retrieval relevance", "evidence pool coverage", "off-task source rate"],
    },
    "strengthen_policy_route_clusters": {
        "target_stage": "policy_ir_compilation",
        "system_change": "Recompile route clusters around transferable mechanisms with evidence IDs, task fit, implementation surface, risk controls, and abstention consistency.",
        "artifact_targets": ["policy_ir.json", "agent_brief.md"],
        "validation_gates": ["validate_policy_ir", "verify_policy_ir", "brief_quality"],
        "next_run_signals": ["route adoption", "first-route execution", "mechanism-level outcome"],
    },
    "increase_brief_actionability": {
        "target_stage": "agent_brief_compilation",
        "system_change": "Rewrite the first route as a concrete executable step with evidence links, edit bounds, metric guard, pivot rule, risk control, and claim boundary.",
        "artifact_targets": ["agent_brief.md", "brief_quality_report.json"],
        "validation_gates": ["brief_quality", "pipeline_gate"],
        "next_run_signals": ["frontier adoption rate", "invalid proposal rate", "time to first valid candidate"],
    },
    "add_constraint_and_pivot_rules": {
        "target_stage": "policy_ir_compilation",
        "system_change": "Add task-local allowed edits, forbidden edits, contraindications, and pivot conditions before generating the next treatment artifact.",
        "artifact_targets": ["policy_ir.json", "agent_brief.md"],
        "validation_gates": ["validate_policy_ir", "brief_quality"],
        "next_run_signals": ["invalid proposal rate", "repeat failure rate", "pivot compliance"],
    },
    "prioritize_process_metrics": {
        "target_stage": "outcome_design",
        "system_change": "Add replicated matched seeds and mechanism/process metrics before interpreting noisy endpoint differences.",
        "artifact_targets": ["outcome_collection_plan.json", "outcome_bound_run_matrix.json"],
        "validation_gates": ["outcome_bindings_validate", "outcome_readiness"],
        "next_run_signals": ["matched seed count", "route entropy", "mechanism metric consistency"],
    },
    "open_future_only_outcome_failure_review": {
        "target_stage": "future_repair_review",
        "system_change": "Review the negative endpoint only to define future pre-registered repair hypotheses; do not alter artifacts for completed runs.",
        "artifact_targets": ["repair_plan.json", "future_repair_review.md"],
        "validation_gates": ["brief_quality_future_repair_boundary", "pipeline_gate"],
        "next_run_signals": ["future-only repair boundary", "pre-registration completeness", "matched rerun outcome"],
    },
    "compare_control_winner_route_for_future_policy": {
        "target_stage": "future_policy_review",
        "system_change": "Compare the control-winning route against the treatment route to identify missing transferable mechanisms for future policies only.",
        "artifact_targets": ["repair_plan.json", "future_policy_review.md"],
        "validation_gates": ["brief_quality_future_repair_boundary", "validate_policy_ir"],
        "next_run_signals": ["route selection change", "route adoption", "matched control comparison"],
    },
    "quarantine_leaky_feedback": {
        "target_stage": "feedback_filtering",
        "system_change": "Remove current-ablation endpoint feedback from any compilation input unless it is explicitly marked future-only and leakage safe.",
        "artifact_targets": ["local_feedback.json", "repair_plan.json"],
        "validation_gates": ["outcome_bank_from_runs", "brief_quality_future_repair_boundary"],
        "next_run_signals": ["leaky feedback count", "future-only boundary compliance"],
    },
    "tighten_valid_run_filter": {
        "target_stage": "outcome_curation",
        "system_change": "Tighten inclusion rules and rerun valid-run curation before using endpoint comparisons or route memories.",
        "artifact_targets": ["valid_run_summary.json", "outcome_memory_bank.json"],
        "validation_gates": ["valid_run_curation", "outcome_bank_from_runs", "effect_probability"],
        "next_run_signals": ["included row count", "excluded row reasons", "matched outcome completeness"],
    },
}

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


def list_strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def diagnose_pipeline_gate(gate_payload: Any, failures: list[dict[str, Any]]) -> None:
    if not isinstance(gate_payload, dict):
        return
    steps = gate_payload.get("steps")
    if not isinstance(steps, list):
        return
    for step in steps:
        if not isinstance(step, dict) or step.get("status") != "failed":
            continue
        step_name = str(step.get("name") or "")
        step_payload = step.get("payload")
        if not isinstance(step_payload, dict):
            step_payload = {}
        missing_checks = set(list_strings(step_payload.get("missing_checks")))
        mandatory_missing = set(list_strings(step_payload.get("mandatory_missing_checks")))
        failed_checks = missing_checks | mandatory_missing
        if step_name == "brief_quality" and "first_route_item_present" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing first_route_item_present",
                "high",
            )
        if step_name == "brief_quality" and "actionable_route_step" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing actionable_route_step",
                "high",
            )
        if step_name == "brief_quality" and "route_evidence_link" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_evidence_link",
                "high",
            )
        if step_name == "brief_quality" and "route_edit_surface_link" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_edit_surface_link",
                "high",
            )
        if step_name == "brief_quality" and "route_forbidden_surface_guard" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_forbidden_surface_guard",
                "high",
            )
        if step_name == "brief_quality" and "route_budget_guard" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_budget_guard",
                "high",
            )
        if step_name == "brief_quality" and "route_claim_boundary" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_claim_boundary",
                "high",
            )
        if step_name == "brief_quality" and "route_context_fit" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_context_fit",
                "high",
            )
        if step_name == "brief_quality" and "route_metric_guard" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_metric_guard",
                "high",
            )
        if step_name == "brief_quality" and "route_scope_guard" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_scope_guard",
                "high",
            )
        if step_name == "brief_quality" and "route_pivot_rule" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_pivot_rule",
                "high",
            )
        if step_name == "brief_quality" and "route_risk_control" in failed_checks:
            add_failure(
                failures,
                "brief_not_actionable",
                "pipeline_gate brief_quality missing route_risk_control",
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


def outcome_direction(payloads: list[dict[str, Any]]) -> str:
    for payload in payloads:
        direction = str(payload.get("metric_direction") or "").lower()
        if direction in {"min", "lower", "lower_is_better"}:
            return "lower"
        if direction in {"max", "higher", "higher_is_better"}:
            return "higher"
    return "higher"


def score_is_better(candidate: float, incumbent: float, direction: str) -> bool:
    return candidate < incumbent if direction == "lower" else candidate > incumbent


def normalized_improvement(candidate: float, control: float, direction: str) -> float:
    return control - candidate if direction == "lower" else candidate - control


def candidate_score(candidate: dict[str, Any], metric: str) -> float | None:
    for key in [metric, "score", "best_score"]:
        value = numeric(candidate.get(key))
        if value is not None:
            return value
    return None


def best_candidate_summary(payload: dict[str, Any], direction: str) -> dict[str, Any]:
    metric = str(payload.get("metric") or "")
    best_score = numeric(payload.get("best_score"))
    summary: dict[str, Any] = {
        "arm": payload.get("arm", ""),
        "best_score": best_score,
        "baseline_score": numeric(payload.get("baseline_score")),
        "metric": metric,
        "changed_files": payload.get("changed_files") if isinstance(payload.get("changed_files"), list) else [],
        "concise_notes": str(payload.get("concise_notes") or "")[:1000],
    }
    candidates = payload.get("candidates")
    if isinstance(candidates, list) and candidates:
        scored = []
        for candidate in candidates:
            if isinstance(candidate, dict):
                score = candidate_score(candidate, metric)
                if score is not None:
                    scored.append((score, candidate))
        if scored:
            selected_score, selected = min(scored, key=lambda item: item[0]) if direction == "lower" else max(scored, key=lambda item: item[0])
            summary.update(
                {
                    "candidate_name": selected.get("name", ""),
                    "candidate_score": selected_score,
                    "candidate_command": str(selected.get("command") or "")[:500],
                }
            )
            return summary
    candidate_scores = payload.get("candidate_scores")
    best_candidate = str(payload.get("best_candidate") or "")
    if isinstance(candidate_scores, list) and candidate_scores:
        selected = None
        if best_candidate:
            selected = next((row for row in candidate_scores if isinstance(row, dict) and row.get("name") == best_candidate), None)
        if selected is None:
            scored = [
                (candidate_score(row, metric), row)
                for row in candidate_scores
                if isinstance(row, dict) and candidate_score(row, metric) is not None
            ]
            clean_scored = [(score, row) for score, row in scored if score is not None]
            if clean_scored:
                _, selected = min(clean_scored, key=lambda item: item[0]) if direction == "lower" else max(clean_scored, key=lambda item: item[0])
        if isinstance(selected, dict):
            summary.update(
                {
                    "candidate_name": selected.get("name", ""),
                    "candidate_score": candidate_score(selected, metric),
                    "candidate_source": selected.get("source", ""),
                }
            )
    elif best_candidate:
        summary["candidate_name"] = best_candidate
    if payload.get("selected_artifact"):
        summary["selected_artifact"] = payload.get("selected_artifact")
    return summary


def diagnose_outcome_results(
    outcome_results: list[Any],
    *,
    control_arm: str,
    treatment_arm: str,
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    payloads = [payload for payload in outcome_results if isinstance(payload, dict) and payload.get("valid") is True]
    if not payloads:
        return {}
    by_arm = {str(payload.get("arm") or ""): payload for payload in payloads}
    control = by_arm.get(control_arm)
    treatment = by_arm.get(treatment_arm)
    if not isinstance(control, dict) or not isinstance(treatment, dict):
        return {}
    control_best = numeric(control.get("best_score"))
    treatment_best = numeric(treatment.get("best_score"))
    treatment_baseline = numeric(treatment.get("baseline_score"))
    if control_best is None or treatment_best is None:
        return {}
    direction = outcome_direction(payloads)
    improvement = normalized_improvement(treatment_best, control_best, direction)
    metric = str(treatment.get("metric") or control.get("metric") or "endpoint")
    comparison = {
        "control_arm": control_arm,
        "treatment_arm": treatment_arm,
        "metric": metric,
        "direction": direction,
        "normalized_improvement": improvement,
        "control_best": best_candidate_summary(control, direction),
        "treatment_best": best_candidate_summary(treatment, direction),
    }
    control_candidate = comparison["control_best"].get("candidate_name") if isinstance(comparison["control_best"], dict) else ""
    treatment_candidate = comparison["treatment_best"].get("candidate_name") if isinstance(comparison["treatment_best"], dict) else ""
    if improvement < 0:
        add_failure(
            failures,
            "treatment_underperformed_control",
            (
                f"{treatment_arm} best_score={treatment_best} underperformed {control_arm} "
                f"best_score={control_best} on {metric} ({direction}_is_better); normalized_improvement={improvement}; "
                f"control_candidate={control_candidate}; treatment_candidate={treatment_candidate}"
            ),
            "high",
        )
    if treatment_baseline is not None and not score_is_better(treatment_best, treatment_baseline, direction):
        add_failure(
            failures,
            "negative_endpoint_effect",
            (
                f"{treatment_arm} best_score={treatment_best} did not beat its baseline_score={treatment_baseline} "
                f"on {metric} ({direction}_is_better)"
            ),
            "high",
        )
    elif improvement < 0:
        add_failure(
            failures,
            "negative_endpoint_effect",
            (
                f"{treatment_arm} improved its own baseline but lost the matched control on {metric}; "
                "endpoint claim must remain negative for this slot"
            ),
            "medium",
        )
    return comparison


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


def build_repair_actions(failures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    actions_by_type: dict[str, dict[str, Any]] = {}
    for failure in failures:
        failure_type = str(failure.get("type", ""))
        template = REPAIR_ACTIONS.get(failure_type)
        if not template:
            continue
        action_type = template["action_type"]
        action = actions_by_type.setdefault(
            action_type,
            {
                "action_type": action_type,
                "priority": template["priority"],
                "rationale": template["rationale"],
                "repair_spec": {
                    **REPAIR_SPECS.get(
                        action_type,
                        {
                            "target_stage": "unknown",
                            "system_change": "Inspect related failures and define a future-only repair before rerun.",
                            "artifact_targets": [],
                            "validation_gates": [],
                            "next_run_signals": [],
                        },
                    ),
                    "generalization_guard": "Repair must be expressed in task-profile and transferable-mechanism terms, not benchmark-name keywords.",
                    "leakage_boundary": "May inspect completed outcomes for diagnosis only; may not use them to recompile artifacts for runs already counted in the current ablation.",
                    "pre_rerun_requirement": "Run the listed validation gates before launching the next treatment arm.",
                },
                "related_failure_types": [],
                "severity": "medium",
                "leakage_safe": True,
                "uses_current_endpoint_outcomes": False,
                "execution_boundary": "Apply only to future EGAB artifacts or pre-registered reruns; do not recompile treatment artifacts for completed runs.",
            },
        )
        action["related_failure_types"].append(failure_type)
        if failure.get("severity") == "high":
            action["severity"] = "high"
    for action in actions_by_type.values():
        action["related_failure_types"] = sorted(set(action["related_failure_types"]))
    return sorted(actions_by_type.values(), key=lambda item: (item["priority"], item["action_type"]))


def diagnose(args: argparse.Namespace) -> dict[str, Any]:
    failures: list[dict[str, Any]] = []
    policy_ir = read_json(args.policy_ir)
    rejected_sources = read_json(args.rejected_sources)
    pipeline_gate_report = read_json(args.pipeline_gate_report)
    route_summary = read_json(args.route_summary)
    valid_run_summary = read_json(args.valid_run_summary)
    local_feedback = read_json(args.local_feedback)
    outcome_results = [read_json(path) for path in (args.outcome_result or [])]

    diagnose_policy(policy_ir, rejected_sources, failures)
    diagnose_pipeline_gate(pipeline_gate_report, failures)
    diagnose_routes(route_summary, failures)
    diagnose_valid_curation(valid_run_summary, failures)
    diagnose_local_feedback(local_feedback, failures)
    outcome_comparison = diagnose_outcome_results(
        outcome_results,
        control_arm=args.control_arm,
        treatment_arm=args.treatment_arm,
        failures=failures,
    )
    failures = deduplicate(failures)

    return {
        "contract_version": FAILURE_DIAGNOSIS_VERSION,
        "status": "diagnosed",
        "failure_count": len(failures),
        "failures": failures,
        "repair_actions": build_repair_actions(failures),
        "outcome_comparison": outcome_comparison,
        "diagnostic_boundary": "Heuristic post-run diagnosis. Use for failure analysis, not as proof of endpoint causality.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-ir", type=Path)
    parser.add_argument("--rejected-sources", type=Path)
    parser.add_argument("--pipeline-gate-report", type=Path)
    parser.add_argument("--route-summary", type=Path)
    parser.add_argument("--valid-run-summary", type=Path)
    parser.add_argument("--local-feedback", type=Path)
    parser.add_argument("--outcome-result", type=Path, action="append", default=[])
    parser.add_argument("--control-arm", default="NO_BRIEF")
    parser.add_argument("--treatment-arm", default="VERIFIED_POLICY_BRIEF")
    parser.add_argument("--output", type=Path, help="Optional path for writing the JSON diagnosis and repair actions.")
    args = parser.parse_args()
    payload = diagnose(args)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
