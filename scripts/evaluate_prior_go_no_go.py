#!/usr/bin/env python3
"""Evaluate pre-registered prior-experiment go/no-go gates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import read_json, write_json
    from scripts.prior_statistics import load_paired_rows, probability_mean_above, summarize_paired_rows
except ModuleNotFoundError:
    from prior_protocol import read_json, write_json
    from prior_statistics import load_paired_rows, probability_mean_above, summarize_paired_rows


GATE_VERSION = "egab.prior_go_no_go.v1"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate contract, development, pilot, confirmatory, or replication gates.")
    parser.add_argument("--stage", choices=["pilot", "confirmatory", "replication"], required=True)
    parser.add_argument("--paired-deltas", type=Path, required=True)
    parser.add_argument("--contract-report", type=Path, required=True)
    parser.add_argument("--development-report", type=Path)
    parser.add_argument("--analysis-report", type=Path, help="Frozen prior-confirmatory output.")
    parser.add_argument(
        "--endpoint-report",
        type=Path,
        help="Optional frozen prior-endpoints output used only to upgrade endpoint claim scope.",
    )
    parser.add_argument("--practical-effect", type=float, required=True)
    parser.add_argument("--harm-threshold", type=float, required=True)
    parser.add_argument("--minimum-probability", type=float, default=0.8)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--min-families", type=int, default=3)
    parser.add_argument("--min-positive-families", type=int, default=2)
    parser.add_argument(
        "--replication-scope",
        choices=["heldout_task_family", "second_model"],
        help="Required when --stage replication.",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--report-only", action="store_true", help="Return zero even when the recommendation is NO_GO.")
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def audit_contract(payload: Any) -> tuple[bool, list[str]]:
    if not isinstance(payload, dict):
        return False, ["contract report must be an object"]
    reasons: list[str] = []
    if payload.get("status") != "ok":
        reasons.append("contract report status is not ok")
    explicit = payload.get("contract_gate_pass")
    if explicit is False:
        reasons.append("contract_gate_pass is false")
    if explicit is not True:
        action_audit = payload.get("action_space_audit")
        leakage_audit = payload.get("leakage_audit")
        if not isinstance(action_audit, dict) or action_audit.get("status") != "ok" or action_audit.get("all_equal") is not True:
            reasons.append("action-space audit is missing or failed")
        if not isinstance(leakage_audit, dict) or leakage_audit.get("status") != "ok":
            reasons.append("leakage audit is missing or failed")
        checks = payload.get("checks")
        if isinstance(checks, dict):
            contract_checks = [
                value
                for key, value in checks.items()
                if any(term in key for term in ["contract", "manifest"])
            ]
            if not contract_checks or not all(value is True for value in contract_checks):
                reasons.append("schema/hash/manifest checks are missing or failed")
        else:
            reasons.append("contract checks are missing")
    checks = payload.get("checks") if isinstance(payload.get("checks"), dict) else {}
    workspace_pass = payload.get("workspace_gate_pass")
    if workspace_pass is not True:
        workspace_pass = checks.get("workspace_visibility_contracts")
    if workspace_pass is not True:
        run_count = payload.get("run_count")
        audit_count = payload.get("workspace_audit_count")
        workspace_pass = (
            isinstance(run_count, int)
            and not isinstance(run_count, bool)
            and run_count > 0
            and audit_count == run_count
        )
    if workspace_pass is not True:
        reasons.append("workspace visibility audit is missing, incomplete, or failed")
    return not reasons, reasons


def audit_development(payload: Any) -> tuple[bool, list[str]]:
    if not isinstance(payload, dict):
        return False, ["development report must be an object"]
    passed = payload.get("development_gate_pass") is True
    return passed, [] if passed else ["development_gate_pass is not true"]


def gate_row(name: str, passed: bool, reasons: list[str]) -> dict[str, Any]:
    return {"name": name, "status": "pass" if passed else "fail", "reasons": reasons}


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Prior Experiment Go / No-Go Report",
        "",
        f"Stage: {payload['stage']}",
        f"Recommendation: {payload['recommendation']}",
        f"Claim scope: {payload['claim_scope']}",
        "",
    ]
    for gate in payload["gates"]:
        reason = "; ".join(gate["reasons"]) if gate["reasons"] else "all declared checks passed"
        lines.append(f"- {gate['name']}: {gate['status'].upper()} ({reason})")
    lines.extend(
        [
            "",
            "This decision may change launch scope or claim strength. It must not select",
            "tasks from pilot endpoint performance or rewrite frozen prior cards.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.practical_effect < 0 or args.harm_threshold < 0:
        return fail("practical effect and harm threshold must be non-negative")
    if not 0 < args.minimum_probability < 1:
        return fail("--minimum-probability must be in (0, 1)")
    if args.min_families < 1 or not 1 <= args.min_positive_families <= args.min_families:
        return fail("family thresholds are invalid")
    if args.stage == "replication" and not args.replication_scope:
        return fail("--replication-scope is required for replication")
    if args.stage == "confirmatory" and not args.analysis_report:
        return fail("--analysis-report is required for confirmatory")
    if not 0 < args.alpha < 1:
        return fail("--alpha must be in (0, 1)")
    output = args.output.expanduser().resolve() if args.output else None
    if output and not args.overwrite:
        existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
        if existing:
            return fail("output exists; pass --overwrite to replace it: " + ", ".join(map(str, existing)))
    try:
        rows = load_paired_rows(args.paired_deltas)
        summary = summarize_paired_rows(rows)
        contract_payload = read_json(args.contract_report.expanduser().resolve())
        development_path = (args.development_report or args.contract_report).expanduser().resolve()
        development_payload = read_json(development_path)
        analysis_payload = read_json(args.analysis_report.expanduser().resolve()) if args.analysis_report else None
        endpoint_payload = read_json(args.endpoint_report.expanduser().resolve()) if args.endpoint_report else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))
    contract_pass, contract_reasons = audit_contract(contract_payload)
    development_pass, development_reasons = audit_development(development_payload)
    family_means = summary["task_family_means"]
    positive_families = sum(float(value) > 0 for value in family_means.values())
    harmful_families = [
        family for family, value in family_means.items() if float(value) < -args.harm_threshold
    ]
    probability = probability_mean_above(summary, args.practical_effect)
    evidence_reasons: list[str] = []
    if summary["task_family_count"] < args.min_families:
        evidence_reasons.append(
            f"observed {summary['task_family_count']} task families; require {args.min_families}"
        )
    if positive_families < args.min_positive_families:
        evidence_reasons.append(
            f"positive effect in {positive_families} task families; require {args.min_positive_families}"
        )
    if harmful_families:
        evidence_reasons.append("harm threshold exceeded in: " + ", ".join(sorted(harmful_families)))
    if probability is None:
        evidence_reasons.append("predictive probability is unavailable because paired variance is not estimable")
    elif probability < args.minimum_probability:
        evidence_reasons.append(
            f"P(mean > practical effect)={probability:.6f} is below {args.minimum_probability:.6f}"
        )
    if args.stage == "confirmatory":
        if not isinstance(analysis_payload, dict) or analysis_payload.get("status") != "ok":
            evidence_reasons.append("frozen confirmatory analysis is missing or invalid")
        else:
            primary = analysis_payload.get("primary") if isinstance(analysis_payload.get("primary"), dict) else {}
            randomization = (
                analysis_payload.get("task_blocked_randomization")
                if isinstance(analysis_payload.get("task_blocked_randomization"), dict)
                else {}
            )
            bootstrap = (
                analysis_payload.get("task_cluster_bootstrap")
                if isinstance(analysis_payload.get("task_cluster_bootstrap"), dict)
                else {}
            )
            interval = bootstrap.get("interval")
            if primary.get("practical_effect") != args.practical_effect:
                evidence_reasons.append("analysis practical-effect threshold does not match the gate")
            if primary.get("harm_threshold") != args.harm_threshold:
                evidence_reasons.append("analysis harm threshold does not match the gate")
            if primary.get("exceeds_practical_effect") is not True:
                evidence_reasons.append("equal-task effect does not exceed the practical threshold")
            if not isinstance(randomization.get("p_value"), (int, float)) or float(randomization["p_value"]) > args.alpha:
                evidence_reasons.append("task-blocked randomization test does not pass alpha")
            if not isinstance(interval, list) or len(interval) != 2 or float(interval[0]) <= 0:
                evidence_reasons.append("task-cluster bootstrap interval does not exclude zero")
            if int(primary.get("harmful_task_count") or 0) > 0:
                evidence_reasons.append("one or more task means exceed the pre-registered harm threshold")
    if args.stage == "replication" and float(summary["mean_delta"]) <= 0:
        evidence_reasons.append("replication mean effect is not positive")
    evidence_pass = not evidence_reasons
    evidence_name = {
        "pilot": "pilot_gate",
        "confirmatory": "confirmatory_gate",
        "replication": "replication_gate",
    }[args.stage]
    gates = [
        gate_row("contract_gate", contract_pass, contract_reasons),
        gate_row("development_gate", development_pass, development_reasons),
        gate_row(evidence_name, evidence_pass, evidence_reasons),
    ]
    recommendation = "GO" if all(gate["status"] == "pass" for gate in gates) else "NO_GO"
    endpoint_reasons: list[str] = []
    endpoint_supported = False
    endpoint_recommendation = None
    if endpoint_payload is None:
        endpoint_status = "not_evaluated"
        endpoint_reasons.append("no frozen endpoint report was supplied")
    elif args.stage == "pilot":
        endpoint_status = "not_eligible"
        endpoint_reasons.append("pilot-stage endpoint results cannot upgrade paper claim scope")
    elif not isinstance(endpoint_payload, dict) or endpoint_payload.get("status") != "ok":
        endpoint_status = "invalid"
        endpoint_reasons.append("endpoint report is missing or invalid")
    elif endpoint_payload.get("contract_version") != "egab.prior_endpoint_analysis.v1":
        endpoint_status = "invalid"
        endpoint_reasons.append("endpoint report has an unsupported contract version")
    else:
        endpoint_recommendation = endpoint_payload.get("claim_recommendation")
        endpoint_supported = endpoint_recommendation == "ENDPOINT_SUPPORTED"
        endpoint_status = "supported" if endpoint_supported else "not_supported"
        endpoint_reasons.extend(str(reason) for reason in endpoint_payload.get("claim_reasons", []))
        if not endpoint_supported and not endpoint_reasons:
            endpoint_reasons.append(f"endpoint recommendation is {endpoint_recommendation!r}")
    if recommendation == "NO_GO":
        claim_scope = "none"
    elif endpoint_supported:
        claim_scope = "process_and_endpoint"
    else:
        claim_scope = "process_only"
    payload = {
        "contract_version": GATE_VERSION,
        "status": "ok",
        "stage": args.stage,
        "recommendation": recommendation,
        "claim_scope": claim_scope,
        "endpoint_claim": {
            "status": endpoint_status,
            "report_supplied": endpoint_payload is not None,
            "recommendation": endpoint_recommendation,
            "reasons": endpoint_reasons,
        },
        "estimand": "STRUCTURED_PRIOR - FREE_TEXT on the frozen primary process metric",
        "parameters": {
            "practical_effect": args.practical_effect,
            "harm_threshold": args.harm_threshold,
            "minimum_probability": args.minimum_probability,
            "alpha": args.alpha,
            "minimum_families": args.min_families,
            "minimum_positive_families": args.min_positive_families,
            "replication_scope": args.replication_scope,
        },
        "statistics": summary,
        "predictive_probability_above_practical_effect": round(probability, 6) if probability is not None else None,
        "positive_family_count": positive_families,
        "harmful_families": harmful_families,
        "gates": gates,
        "frozen_analysis": analysis_payload,
        "guardrails": {
            "allowed_response": "Change launch scope, collect more pre-declared blocks, or narrow the claim.",
            "forbidden_response": [
                "Do not choose confirmatory tasks using pilot endpoint performance.",
                "Do not rewrite frozen cards using current-ablation outcomes.",
                "Do not change the primary estimand after inspecting these deltas.",
            ],
        },
    }
    if output:
        write_json(output, payload)
        markdown = output.with_suffix(".md")
        markdown.write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps({**payload, "output": str(output) if output else None}, sort_keys=True))
    if recommendation == "NO_GO" and not args.report_only:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
