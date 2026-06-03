#!/usr/bin/env python3
"""Run pipeline-gate over multiple EGAB task roots and write a batch summary."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from scripts.config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        load_repair_templates as load_repair_templates_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )
except ModuleNotFoundError:
    from config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        load_repair_templates as load_repair_templates_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )


ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT if (ROOT / "configs").is_dir() else Path(sys.prefix)
BATCH_VERSION = "egab.batch_pipeline_gate.v1"
TASK_MARKERS = ("reviewed_memo_v2.md", "retrieval/raw_results.jsonl", "retrieval/retrieval_quality_report.json")
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
DEFAULT_REPAIR_TEMPLATES_PATH = DATA_ROOT / "configs" / "repair_templates.json"
DEFAULT_MISSING_CHECK_REGISTRY_PATH = DATA_ROOT / "configs" / "missing_check_registry.json"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks_root", type=Path, nargs="?")
    parser.add_argument("--output-dir", type=Path, help="Directory for batch_pipeline_gate_report.{json,md}.")
    parser.add_argument("--overwrite", action="store_true", help="Forward --overwrite to each pipeline-gate run.")
    parser.add_argument(
        "--diagnostic-arms",
        default="",
        help="Optional comma-separated diagnostic arms to forward to each pipeline-gate run.",
    )
    parser.add_argument("--only-failed", action="store_true", help="Only include failed task rows in the batch outputs.")
    parser.add_argument(
        "--min-priority",
        choices=tuple(PRIORITY_ORDER),
        default="P3",
        help="Include rows with priority at least this urgent: P0, P1, P2, or P3.",
    )
    parser.add_argument(
        "--repair-templates",
        type=Path,
        default=DEFAULT_REPAIR_TEMPLATES_PATH,
        help="JSON mapping from missing_check to repair template text.",
    )
    parser.add_argument("--init-repair-templates", type=Path, help="Copy the default repair template JSON to this path and exit.")
    parser.add_argument("--validate-repair-templates", type=Path, help="Validate a repair template JSON file and exit.")
    parser.add_argument("--print-config-example", action="store_true", help="Print editable repair-template and missing-check-registry examples as JSON and exit.")
    parser.add_argument(
        "--missing-check-registry",
        type=Path,
        default=DEFAULT_MISSING_CHECK_REGISTRY_PATH,
        help="JSON registry defining recommended missing_check keys.",
    )
    parser.add_argument(
        "--min-repair-template-coverage",
        type=float,
        default=0.0,
        help="Fail the batch if repair-template coverage over failed missing checks is below this ratio.",
    )
    return parser.parse_args(argv)


def parse_diagnostic_arms(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def is_task_root(path: Path) -> bool:
    return all((path / marker).is_file() for marker in TASK_MARKERS)


def discover_task_roots(tasks_root: Path) -> list[Path]:
    tasks_root = tasks_root.expanduser().resolve()
    if is_task_root(tasks_root):
        return [tasks_root]
    candidates = {path.parent.parent if path.name == "raw_results.jsonl" else path.parent for path in tasks_root.rglob("reviewed_memo_v2.md")}
    candidates.update(path.parents[1] for path in tasks_root.rglob("raw_results.jsonl") if path.parent.name == "retrieval")
    return sorted(path for path in candidates if is_task_root(path))


def run_pipeline(task_root: Path, overwrite: bool, diagnostic_arms: list[str]) -> dict[str, Any]:
    command = [sys.executable, str(ROOT / "scripts" / "run_pipeline_gate.py"), str(task_root)]
    if overwrite:
        command.append("--overwrite")
    if diagnostic_arms:
        command.extend(["--diagnostic-arms", ",".join(diagnostic_arms)])
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {"status": "failed", "passed": False, "stdout": result.stdout[-4000:], "stderr": result.stderr[-4000:]}
    failed_step = first_failed_step(payload)
    status = "ok" if result.returncode == 0 and payload.get("passed") else "failed"
    taxonomy = taxonomy_audit(payload)
    return {
        "task_root": str(task_root.resolve()),
        "task_name": task_root.name,
        "status": status,
        "returncode": result.returncode,
        "pipeline_report": payload.get("report_path", ""),
        "pipeline_report_md": payload.get("report_md_path", ""),
        "failed_step": failed_step,
        "gate_score": gate_score(payload),
        "missing_checks": missing_checks(payload),
        "priority": priority_for(status, failed_step),
        "repair_cost": repair_cost_for(status, failed_step),
        "repair_action": repair_action(payload),
        **taxonomy,
        **evidence_pool_audit(payload),
        **no_brief_isolation_audit(payload),
        **arm_manifest_schema_audit(payload),
        **first_route_contract_audit(payload),
        **diagnostic_arm_audit(payload),
    }


def first_failed_step(payload: dict[str, Any]) -> str:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        return "pipeline_gate"
    for step in steps:
        if isinstance(step, dict) and step.get("status") != "ok":
            return str(step.get("name") or "unknown")
    return ""


def first_failed_payload(payload: dict[str, Any]) -> dict[str, Any]:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        return payload
    for step in steps:
        if isinstance(step, dict) and step.get("status") != "ok":
            step_payload = step.get("payload")
            return step_payload if isinstance(step_payload, dict) else step
    return {}


def verify_policy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        return {}
    for step in steps:
        if isinstance(step, dict) and step.get("name") == "verify_policy_ir":
            step_payload = step.get("payload")
            return step_payload if isinstance(step_payload, dict) else {}
    return {}


def taxonomy_audit(payload: dict[str, Any]) -> dict[str, Any]:
    verify_payload = verify_policy_payload(payload)
    taxonomy = verify_payload.get("route_taxonomy")
    if not isinstance(taxonomy, dict):
        return {
            "route_taxonomy_status": "",
            "route_taxonomy_mode": "",
            "lm_domain_pack_used": "",
            "explicit_non_lm_task": "",
            "route_families": [],
        }
    route_families = taxonomy.get("route_families")
    return {
        "route_taxonomy_status": str(verify_payload.get("route_taxonomy_status") or ""),
        "route_taxonomy_mode": str(taxonomy.get("mode") or ""),
        "lm_domain_pack_used": taxonomy.get("lm_domain_pack_used") if isinstance(taxonomy.get("lm_domain_pack_used"), bool) else "",
        "explicit_non_lm_task": taxonomy.get("explicit_non_lm_task") if isinstance(taxonomy.get("explicit_non_lm_task"), bool) else "",
        "route_families": [str(item) for item in route_families] if isinstance(route_families, list) else [],
    }


def evidence_pool_audit(payload: dict[str, Any]) -> dict[str, Any]:
    verify_payload = verify_policy_payload(payload)
    evidence_pool = verify_payload.get("evidence_pool")
    if not isinstance(evidence_pool, dict):
        return {
            "evidence_pool_status": "",
            "evidence_fingerprints_match": "",
        }
    fingerprints_match = evidence_pool.get("fingerprints_match")
    return {
        "evidence_pool_status": str(verify_payload.get("evidence_pool_status") or ""),
        "evidence_fingerprints_match": fingerprints_match if isinstance(fingerprints_match, bool) else "",
    }


def no_brief_isolation_audit(payload: dict[str, Any]) -> dict[str, Any]:
    verify_payload = verify_policy_payload(payload)
    isolation = verify_payload.get("no_brief_isolation")
    if not isinstance(isolation, dict):
        return {
            "no_brief_isolation_status": "",
            "no_brief_contaminating_artifacts": [],
        }
    contaminating = isolation.get("contaminating_artifacts")
    return {
        "no_brief_isolation_status": str(verify_payload.get("no_brief_isolation_status") or ""),
        "no_brief_contaminating_artifacts": [str(item) for item in contaminating] if isinstance(contaminating, list) else [],
    }


def arm_manifest_schema_audit(payload: dict[str, Any]) -> dict[str, Any]:
    verify_payload = verify_policy_payload(payload)
    schema = verify_payload.get("arm_manifest_schema")
    if not isinstance(schema, dict):
        return {
            "arm_manifest_schema_status": "",
        }
    return {
        "arm_manifest_schema_status": str(verify_payload.get("arm_manifest_schema_status") or ""),
    }


def brief_quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        return {}
    for step in steps:
        if isinstance(step, dict) and step.get("name") == "brief_quality":
            step_payload = step.get("payload")
            return step_payload if isinstance(step_payload, dict) else {}
    return {}


def first_route_contract_audit(payload: dict[str, Any]) -> dict[str, Any]:
    brief_payload = brief_quality_payload(payload)
    contract = brief_payload.get("first_route_contract")
    if not isinstance(contract, dict):
        return {
            "first_route_contract_source": "",
            "first_route_contract_complete": "",
            "first_route_required_evidence_ids": [],
            "first_route_missing_checks": [],
        }
    missing = contract.get("missing_checks")
    mandatory_missing = contract.get("mandatory_missing_checks")
    missing_checks = [str(item) for item in missing] if isinstance(missing, list) else []
    mandatory_missing_checks = [str(item) for item in mandatory_missing] if isinstance(mandatory_missing, list) else []
    complete = contract.get("complete")
    required_evidence = contract.get("required_evidence_ids")
    return {
        "first_route_contract_source": str(contract.get("source") or ""),
        "first_route_contract_complete": complete if isinstance(complete, bool) else not missing_checks and not mandatory_missing_checks,
        "first_route_required_evidence_ids": [str(item) for item in required_evidence] if isinstance(required_evidence, list) else [],
        "first_route_missing_checks": missing_checks,
    }


def diagnostic_arm_audit(payload: dict[str, Any]) -> dict[str, Any]:
    verify_payload = verify_policy_payload(payload)
    diagnostic_arms = verify_payload.get("diagnostic_arms")
    if not isinstance(diagnostic_arms, dict):
        requested_arms = payload.get("diagnostic_arms")
        return {
            "diagnostic_arm_status": "",
            "diagnostic_arms": [str(item) for item in requested_arms] if isinstance(requested_arms, list) else [],
        }
    arms = diagnostic_arms.get("arms")
    return {
        "diagnostic_arm_status": str(verify_payload.get("diagnostic_arm_status") or ""),
        "diagnostic_arms": [str(item) for item in arms] if isinstance(arms, list) else [],
    }


def gate_score(payload: dict[str, Any]) -> float | None:
    failed_payload = first_failed_payload(payload)
    score = failed_payload.get("score")
    return float(score) if isinstance(score, int | float) else None


def missing_checks(payload: dict[str, Any]) -> list[str]:
    failed_payload = first_failed_payload(payload)
    missing = failed_payload.get("missing_checks")
    checks = [str(item) for item in missing] if isinstance(missing, list) else []
    taxonomy = failed_payload.get("route_taxonomy")
    if isinstance(taxonomy, dict):
        taxonomy_errors = taxonomy.get("errors")
        if isinstance(taxonomy_errors, list) and taxonomy_errors and "route_taxonomy_mismatch" not in checks:
            checks.append("route_taxonomy_mismatch")
    evidence_pool = failed_payload.get("evidence_pool")
    if isinstance(evidence_pool, dict):
        evidence_pool_errors = evidence_pool.get("errors")
        if isinstance(evidence_pool_errors, list) and evidence_pool_errors and "evidence_pool_mismatch" not in checks:
            checks.append("evidence_pool_mismatch")
    isolation = failed_payload.get("no_brief_isolation")
    if isinstance(isolation, dict):
        isolation_errors = isolation.get("errors")
        if isinstance(isolation_errors, list) and isolation_errors and "no_brief_contamination" not in checks:
            checks.append("no_brief_contamination")
    schema = failed_payload.get("arm_manifest_schema")
    if isinstance(schema, dict):
        schema_errors = schema.get("errors")
        if isinstance(schema_errors, list) and schema_errors and "arm_manifest_schema" not in checks:
            checks.append("arm_manifest_schema")
    return checks


def repair_action(payload: dict[str, Any]) -> str:
    failed_step = first_failed_step(payload)
    failed_payload = first_failed_payload(payload)
    missing = failed_payload.get("missing_checks")
    missing_set = {str(item) for item in missing} if isinstance(missing, list) else set()
    if failed_step == "retrieval_quality":
        actions: list[str] = []
        if {"multi_source_coverage", "implementation_coverage"} & missing_set:
            actions.append("add GitHub, official docs, or implementation-source retrieval")
        if "negative_or_failure_coverage" in missing_set:
            actions.append("add contradiction, limitation, failure, or negative-evidence retrieval")
        if "task_relevance" in missing_set or "good_rounds" in missing_set:
            actions.append("rewrite retrieval queries around benchmark, metric, method, and route terms")
        if "not_too_thin" in missing_set:
            actions.append("rerun low-quality rounds with repaired queries")
        return "Repair retrieval: " + "; ".join(actions or ["inspect retrieval_quality missing checks"])
    if failed_step == "compile_reviewed_memo":
        return "Repair reviewed memo: ensure reviewed_memo_v2.md exists, has route evidence, claim-boundary evidence, and valid evidence IDs"
    if failed_step == "verify_policy_ir":
        schema = failed_payload.get("arm_manifest_schema")
        if isinstance(schema, dict) and schema.get("errors"):
            return "Repair arm manifests: regenerate arm-artifacts or fix each arm's declaration, mount_files, mount flags, and evidence fingerprint fields"
        isolation = failed_payload.get("no_brief_isolation")
        if isinstance(isolation, dict) and isolation.get("errors"):
            return "Repair no-brief isolation: remove EGAB artifacts from arm_artifacts/NO_BRIEF and regenerate the empty-artifact declaration"
        evidence_pool = failed_payload.get("evidence_pool")
        if isinstance(evidence_pool, dict) and evidence_pool.get("errors"):
            return "Repair evidence pool: regenerate arm-artifacts from the same retained evidence registry and confirm matching evidence_fingerprint values"
        taxonomy = failed_payload.get("route_taxonomy")
        if isinstance(taxonomy, dict) and taxonomy.get("errors"):
            return "Repair route taxonomy: remove mismatched domain route pack, regenerate policy_ir.json from task context anchors, or repair reviewed memo route candidates"
        return "Repair policy bundle: align policy_ir.json, evidence_registry.json, route clusters, and agent_brief.md evidence IDs"
    if failed_step == "brief_quality":
        brief_repairs: list[str] = []
        if "first_route_item_present" in missing_set:
            brief_repairs.append("add an explicit first route item as a bullet or numbered step inside the route section")
        if "actionable_route_step" in missing_set:
            brief_repairs.append("add an actionable route with a concrete first implementation action under the first route item")
        if "route_evidence_link" in missing_set:
            brief_repairs.append("cite supporting evidence IDs under the first route item inside the route section")
        if "route_edit_surface_link" in missing_set:
            brief_repairs.append("cite the allowed edit surface under the first route item inside the route section")
        if "route_forbidden_surface_guard" in missing_set:
            brief_repairs.append("cite forbidden edit surfaces under the first route item inside the route section")
        if "route_budget_guard" in missing_set:
            brief_repairs.append("cite the budget/resource guard under the first route item inside the route section")
        if "route_claim_boundary" in missing_set:
            brief_repairs.append("cite the claim boundary under the first route item inside the route section")
        if "route_context_fit" in missing_set:
            brief_repairs.append("cite the benchmark and task-regime context fit under the first route item inside the route section")
        if "route_metric_guard" in missing_set:
            brief_repairs.append("cite the metric/success guard under the first route item inside the route section")
        if "route_scope_guard" in missing_set:
            brief_repairs.append(
                "cite a scope guard under the first route item inside the route section so the first candidate tests one small reversible mechanism and forbids combining unrelated mechanisms"
            )
        if "route_pivot_rule" in missing_set:
            brief_repairs.append("cite the pivot rule under the first route item inside the route section")
        if "route_risk_control" in missing_set:
            brief_repairs.append("cite the risk control under the first route item inside the route section")
        if brief_repairs:
            brief_repairs.append("preserve pivot conditions and the matched-budget boundary")
            return "Repair agent brief: " + "; ".join(brief_repairs)
        return "Repair agent brief: add task objective, route priority, evidence IDs, risk controls, claim boundary, and round policy"
    if failed_step:
        return f"Inspect failed step: {failed_step}"
    return ""


def priority_for(status: str, failed_step: str) -> str:
    if status == "ok":
        return "P3"
    if failed_step == "retrieval_quality":
        return "P0"
    if failed_step in {"compile_reviewed_memo", "verify_policy_ir"}:
        return "P1"
    if failed_step == "brief_quality":
        return "P2"
    return "P1"


def repair_cost_for(status: str, failed_step: str) -> str:
    if status == "ok":
        return "none"
    if failed_step == "retrieval_quality":
        return "medium"
    if failed_step == "compile_reviewed_memo":
        return "low"
    if failed_step == "verify_policy_ir":
        return "low"
    if failed_step == "brief_quality":
        return "low"
    return "unknown"


def priority_rank(row: dict[str, Any]) -> tuple[int, int, str]:
    cost_order = {"low": 0, "medium": 1, "high": 2, "unknown": 3, "none": 4}
    return (
        PRIORITY_ORDER.get(str(row.get("priority")), 9),
        cost_order.get(str(row.get("repair_cost")), 9),
        str(row.get("task_name") or ""),
    )


def include_row(row: dict[str, Any], only_failed: bool, min_priority: str) -> bool:
    if only_failed and row.get("status") == "ok":
        return False
    row_priority = PRIORITY_ORDER.get(str(row.get("priority")), 9)
    threshold = PRIORITY_ORDER[min_priority]
    return row_priority <= threshold


def render_markdown(payload: dict[str, Any]) -> str:
    taxonomy_summary = batch_taxonomy_summary(payload["tasks"])
    evidence_pool_summary = batch_evidence_pool_summary(payload["tasks"])
    isolation_summary = batch_no_brief_isolation_summary(payload["tasks"])
    manifest_summary = batch_arm_manifest_schema_summary(payload["tasks"])
    first_route_summary = batch_first_route_contract_summary(payload["tasks"])
    diagnostic_summary = batch_diagnostic_arm_summary(payload["tasks"])
    requested_diagnostic_arms = payload.get("diagnostic_arms")
    diagnostic_arm_text = (
        ", ".join(str(item) for item in requested_diagnostic_arms)
        if isinstance(requested_diagnostic_arms, list) and requested_diagnostic_arms
        else "<none>"
    )
    lines = [
        "# Batch Pipeline Gate Report",
        "",
        f"- Status: `{payload['status']}`",
        f"- Task count: `{payload['task_count']}`",
        f"- Pass count: `{payload['pass_count']}`",
        f"- Fail count: `{payload['fail_count']}`",
        f"- Checked at: `{payload['checked_at_utc']}`",
        "",
        "## Route Taxonomy Summary",
        "",
        f"- Audited tasks: `{taxonomy_summary['audited_task_count']}`",
        f"- LM static pack tasks: `{taxonomy_summary['lm_static_pack_task_count']}`",
        f"- Dynamic taxonomy tasks: `{taxonomy_summary['dynamic_task_count']}`",
        f"- Taxonomy failures: `{taxonomy_summary['taxonomy_failed_task_count']}`",
        "",
        "## Evidence Pool Summary",
        "",
        f"- Audited tasks: `{evidence_pool_summary['audited_task_count']}`",
        f"- Evidence-pool failures: `{evidence_pool_summary['failed_task_count']}`",
        "",
        "## No-Brief Isolation Summary",
        "",
        f"- Audited tasks: `{isolation_summary['audited_task_count']}`",
        f"- Isolation failures: `{isolation_summary['failed_task_count']}`",
        "",
        "## Arm Manifest Schema Summary",
        "",
        f"- Audited tasks: `{manifest_summary['audited_task_count']}`",
        f"- Schema failures: `{manifest_summary['failed_task_count']}`",
        "",
        "## First Route Contract Summary",
        "",
        f"- Audited tasks: `{first_route_summary['audited_task_count']}`",
        f"- Contract failures: `{first_route_summary['failed_task_count']}`",
        "",
        "## Diagnostic Arm Summary",
        "",
        f"- Requested diagnostic arms: `{diagnostic_arm_text}`",
        f"- Audited tasks: `{diagnostic_summary['audited_task_count']}`",
        f"- Diagnostic-arm failures: `{diagnostic_summary['failed_task_count']}`",
        "",
        "| Task | Status | Priority | Repair cost | Failed step | Score | Missing checks | Repair action | Taxonomy | Evidence pool | No-brief isolation | Manifest schema | First route | Diagnostic arms | Report |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in payload["tasks"]:
        report = row.get("pipeline_report_md") or row.get("pipeline_report") or ""
        score = row.get("gate_score")
        score_text = f"{score:.3f}" if isinstance(score, int | float) else ""
        missing = row.get("missing_checks")
        missing_text = ", ".join(str(item) for item in missing) if isinstance(missing, list) else ""
        taxonomy_text = taxonomy_cell(row)
        evidence_pool_text = evidence_pool_cell(row)
        isolation_text = no_brief_isolation_cell(row)
        manifest_text = arm_manifest_schema_cell(row)
        first_route_text = first_route_contract_cell(row)
        diagnostic_text = diagnostic_arm_cell(row)
        lines.append(
            f"| {row['task_name']} | {row['status']} | {row.get('priority', '')} | {row.get('repair_cost', '')} | "
            f"{row.get('failed_step', '')} | {score_text} | {missing_text} | {row.get('repair_action', '')} | {taxonomy_text} | {evidence_pool_text} | {isolation_text} | {manifest_text} | {first_route_text} | {diagnostic_text} | {report} |"
        )
    return "\n".join(lines) + "\n"


def taxonomy_cell(row: dict[str, Any]) -> str:
    status = str(row.get("route_taxonomy_status") or "")
    mode = str(row.get("route_taxonomy_mode") or "")
    lm_pack = row.get("lm_domain_pack_used")
    if not status and not mode:
        return ""
    if isinstance(lm_pack, bool):
        lm_text = "true" if lm_pack else "false"
    else:
        lm_text = ""
    return f"{status} / {mode} / LM={lm_text}"


def batch_taxonomy_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("route_taxonomy_status")]
    return {
        "audited_task_count": len(audited),
        "lm_static_pack_task_count": sum(1 for row in audited if row.get("route_taxonomy_mode") == "lm_static_pack"),
        "dynamic_task_count": sum(1 for row in audited if row.get("route_taxonomy_mode") == "dynamic_task_derived"),
        "taxonomy_failed_task_count": sum(1 for row in audited if row.get("route_taxonomy_status") != "ok"),
    }


def evidence_pool_cell(row: dict[str, Any]) -> str:
    status = str(row.get("evidence_pool_status") or "")
    if not status:
        return ""
    fingerprints_match = row.get("evidence_fingerprints_match")
    if isinstance(fingerprints_match, bool):
        return f"{status} / match={'true' if fingerprints_match else 'false'}"
    return status


def batch_evidence_pool_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("evidence_pool_status")]
    return {
        "audited_task_count": len(audited),
        "failed_task_count": sum(1 for row in audited if row.get("evidence_pool_status") != "ok"),
    }


def no_brief_isolation_cell(row: dict[str, Any]) -> str:
    status = str(row.get("no_brief_isolation_status") or "")
    if not status:
        return ""
    contaminating = row.get("no_brief_contaminating_artifacts")
    if isinstance(contaminating, list) and contaminating:
        return f"{status} / contaminated={len(contaminating)}"
    return status


def batch_no_brief_isolation_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("no_brief_isolation_status")]
    return {
        "audited_task_count": len(audited),
        "failed_task_count": sum(1 for row in audited if row.get("no_brief_isolation_status") != "ok"),
    }


def arm_manifest_schema_cell(row: dict[str, Any]) -> str:
    return str(row.get("arm_manifest_schema_status") or "")


def batch_arm_manifest_schema_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("arm_manifest_schema_status")]
    return {
        "audited_task_count": len(audited),
        "failed_task_count": sum(1 for row in audited if row.get("arm_manifest_schema_status") != "ok"),
    }


def first_route_contract_cell(row: dict[str, Any]) -> str:
    source = str(row.get("first_route_contract_source") or "")
    complete = row.get("first_route_contract_complete")
    if not source:
        return ""
    complete_text = "true" if complete is True else "false" if complete is False else str(complete)
    missing = row.get("first_route_missing_checks")
    missing_count = len(missing) if isinstance(missing, list) else 0
    return f"{source} / complete={complete_text} / missing={missing_count}"


def batch_first_route_contract_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("first_route_contract_source")]
    return {
        "audited_task_count": len(audited),
        "failed_task_count": sum(1 for row in audited if row.get("first_route_contract_complete") is not True),
    }


def diagnostic_arm_cell(row: dict[str, Any]) -> str:
    status = str(row.get("diagnostic_arm_status") or "")
    arms = row.get("diagnostic_arms")
    if not status:
        return ""
    arm_text = ",".join(str(item) for item in arms) if isinstance(arms, list) and arms else "<none>"
    return f"{status} / {arm_text}"


def batch_diagnostic_arm_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    audited = [row for row in rows if row.get("diagnostic_arm_status")]
    return {
        "audited_task_count": len(audited),
        "failed_task_count": sum(1 for row in audited if row.get("diagnostic_arm_status") != "ok"),
    }


def load_repair_templates(path: Path) -> dict[str, str]:
    payload = load_repair_templates_payload(path)
    if payload["status"] != "ok":
        raise ValueError("; ".join(str(finding) for finding in payload["findings"]))
    return dict(payload["templates"])


def load_missing_check_registry(path: Path) -> set[str]:
    payload = load_missing_check_registry_payload(path)
    if payload["status"] != "ok":
        raise ValueError("; ".join(str(finding) for finding in payload["findings"]))
    return set(payload["recommended_keys"])


def validate_repair_templates(path: Path, registry_path: Path = DEFAULT_MISSING_CHECK_REGISTRY_PATH) -> dict[str, Any]:
    path = path.expanduser().resolve()
    registry_path = registry_path.expanduser().resolve()
    return validate_repair_templates_payload(path, registry_path)


def init_repair_templates(target: Path) -> dict[str, Any]:
    target = target.expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    templates = json.loads(DEFAULT_REPAIR_TEMPLATES_PATH.read_text(encoding="utf-8"))
    target.write_text(json.dumps(templates, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"status": "ok", "repair_templates_path": str(target)}


def config_example() -> dict[str, Any]:
    return {
        "status": "ok",
        "repair_templates": json.loads(DEFAULT_REPAIR_TEMPLATES_PATH.read_text(encoding="utf-8")),
        "missing_check_registry": json.loads(DEFAULT_MISSING_CHECK_REGISTRY_PATH.read_text(encoding="utf-8")),
    }


def repair_template_coverage(rows: list[dict[str, Any]], repair_templates: dict[str, str]) -> dict[str, Any]:
    failed_missing_checks = sorted(
        {
            str(item)
            for row in rows
            if row.get("status") != "ok"
            for item in (row.get("missing_checks") if isinstance(row.get("missing_checks"), list) else [])
        }
    )
    covered_missing_checks = [check for check in failed_missing_checks if check in repair_templates]
    uncovered_missing_checks = [check for check in failed_missing_checks if check not in repair_templates]
    total = len(failed_missing_checks)
    covered = len(covered_missing_checks)
    return {
        "covered_count": covered,
        "total_failed_missing_check_count": total,
        "coverage_ratio": covered / total if total else 1.0,
        "covered_missing_checks": covered_missing_checks,
        "uncovered_missing_checks": uncovered_missing_checks,
    }


def render_repair_plan(payload: dict[str, Any], repair_templates: dict[str, str]) -> str:
    failed_rows = [row for row in payload["tasks"] if row.get("status") != "ok"]
    coverage = payload.get("repair_template_coverage") if isinstance(payload.get("repair_template_coverage"), dict) else repair_template_coverage(payload["tasks"], repair_templates)
    covered_count = int(coverage.get("covered_count") or 0)
    total_count = int(coverage.get("total_failed_missing_check_count") or 0)
    uncovered_missing_checks = coverage.get("uncovered_missing_checks")
    uncovered_text = ", ".join(str(item) for item in uncovered_missing_checks) if isinstance(uncovered_missing_checks, list) and uncovered_missing_checks else "<none>"
    lines = [
        "# Batch Repair Plan",
        "",
        f"- Status: `{payload['status']}`",
        f"- Included tasks: `{payload['included_task_count']}`",
        f"- Failed tasks: `{payload['fail_count']}`",
        f"- Filter: `only_failed={payload['filter']['only_failed']}, min_priority={payload['filter']['min_priority']}`",
        f"- Repair-template coverage: `{covered_count}/{total_count}`",
        f"- Uncovered missing checks: `{uncovered_text}`",
        "",
    ]
    if not failed_rows:
        lines.append("No actionable failed tasks in the current batch output.")
        return "\n".join(lines) + "\n"

    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in failed_rows:
        missing = row.get("missing_checks")
        keys = [str(item) for item in missing] if isinstance(missing, list) and missing else [str(row.get("failed_step") or "unknown")]
        for key in keys:
            grouped.setdefault(key, []).append(row)

    for missing_check in sorted(grouped):
        lines.extend([f"## {missing_check}", ""])
        template = repair_templates.get(missing_check)
        if template:
            lines.extend([template, ""])
        for row in sorted(grouped[missing_check], key=priority_rank):
            score = row.get("gate_score")
            score_text = f", score={score:.3f}" if isinstance(score, int | float) else ""
            lines.append(
                f"- `{row['task_name']}` [{row.get('priority', '')}, {row.get('repair_cost', '')}, "
                f"{row.get('failed_step', '')}{score_text}]: {row.get('repair_action', '')}"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_outputs(output_dir: Path, payload: dict[str, Any], repair_templates: dict[str, str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "batch_pipeline_gate_report.json"
    md_path = output_dir / "batch_pipeline_gate_report.md"
    jsonl_path = output_dir / "batch_pipeline_gate_tasks.jsonl"
    csv_path = output_dir / "batch_pipeline_gate_tasks.csv"
    repair_plan_path = output_dir / "repair_plan.md"
    payload["report_path"] = str(json_path.resolve())
    payload["report_md_path"] = str(md_path.resolve())
    payload["report_jsonl_path"] = str(jsonl_path.resolve())
    payload["report_csv_path"] = str(csv_path.resolve())
    payload["repair_plan_path"] = str(repair_plan_path.resolve())
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    jsonl_path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in payload["tasks"]) + "\n",
        encoding="utf-8",
    )
    write_task_csv(csv_path, payload["tasks"])
    repair_plan_path.write_text(render_repair_plan(payload, repair_templates), encoding="utf-8")


def write_task_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "task_name",
        "status",
        "priority",
        "repair_cost",
        "failed_step",
        "gate_score",
        "missing_checks",
        "repair_action",
        "route_taxonomy_status",
        "route_taxonomy_mode",
        "lm_domain_pack_used",
        "explicit_non_lm_task",
        "route_families",
        "evidence_pool_status",
        "evidence_fingerprints_match",
        "no_brief_isolation_status",
        "no_brief_contaminating_artifacts",
        "arm_manifest_schema_status",
        "first_route_contract_source",
        "first_route_contract_complete",
        "first_route_required_evidence_ids",
        "first_route_missing_checks",
        "diagnostic_arm_status",
        "diagnostic_arms",
        "pipeline_report_md",
        "pipeline_report",
        "task_root",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            csv_row = dict(row)
            missing = csv_row.get("missing_checks")
            if isinstance(missing, list):
                csv_row["missing_checks"] = ";".join(str(item) for item in missing)
            route_families = csv_row.get("route_families")
            if isinstance(route_families, list):
                csv_row["route_families"] = ";".join(str(item) for item in route_families)
            if csv_row.get("gate_score") is None:
                csv_row["gate_score"] = ""
            first_route_complete = csv_row.get("first_route_contract_complete")
            if isinstance(first_route_complete, bool):
                csv_row["first_route_contract_complete"] = "true" if first_route_complete else "false"
            first_route_required = csv_row.get("first_route_required_evidence_ids")
            if isinstance(first_route_required, list):
                csv_row["first_route_required_evidence_ids"] = ";".join(str(item) for item in first_route_required)
            first_route_missing = csv_row.get("first_route_missing_checks")
            if isinstance(first_route_missing, list):
                csv_row["first_route_missing_checks"] = ";".join(str(item) for item in first_route_missing)
            diagnostic_arms = csv_row.get("diagnostic_arms")
            if isinstance(diagnostic_arms, list):
                csv_row["diagnostic_arms"] = ";".join(str(item) for item in diagnostic_arms)
            writer.writerow(csv_row)


def run_batch(
    tasks_root: Path,
    output_dir: Path | None,
    overwrite: bool,
    only_failed: bool = False,
    min_priority: str = "P3",
    diagnostic_arms: list[str] | None = None,
    repair_templates_path: Path = DEFAULT_REPAIR_TEMPLATES_PATH,
    missing_check_registry_path: Path = DEFAULT_MISSING_CHECK_REGISTRY_PATH,
    min_repair_template_coverage: float = 0.0,
) -> dict[str, Any]:
    tasks_root = tasks_root.expanduser().resolve()
    diagnostic_arms = diagnostic_arms or []
    repair_templates_path = repair_templates_path.expanduser().resolve()
    missing_check_registry_path = missing_check_registry_path.expanduser().resolve()
    validation = validate_repair_templates(repair_templates_path, missing_check_registry_path)
    if validation["status"] != "ok":
        return {
            **validation,
            "contract_version": BATCH_VERSION,
            "failed_step": "validate_repair_templates",
            "tasks_root": str(tasks_root),
            "filter": {"only_failed": only_failed, "min_priority": min_priority},
            "min_repair_template_coverage": min_repair_template_coverage,
            "discovered_task_count": 0,
            "included_task_count": 0,
            "excluded_task_count": 0,
            "task_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "tasks": [],
        }
    repair_templates = load_repair_templates(repair_templates_path)
    task_roots = discover_task_roots(tasks_root)
    all_rows = sorted((run_pipeline(task_root, overwrite, diagnostic_arms) for task_root in task_roots), key=priority_rank)
    rows = [row for row in all_rows if include_row(row, only_failed, min_priority)]
    pass_count = sum(1 for row in rows if row["status"] == "ok")
    fail_count = len(rows) - pass_count
    coverage = repair_template_coverage(rows, repair_templates)
    coverage["min_required_coverage_ratio"] = min_repair_template_coverage
    coverage_failed = coverage["coverage_ratio"] < min_repair_template_coverage
    payload = {
        "contract_version": BATCH_VERSION,
        "status": "failed" if not all_rows or fail_count or coverage_failed else "ok",
        "failed_step": "repair_template_coverage" if coverage_failed else "",
        "checked_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "tasks_root": str(tasks_root),
        "filter": {"only_failed": only_failed, "min_priority": min_priority},
        "diagnostic_arms": diagnostic_arms,
        "min_repair_template_coverage": min_repair_template_coverage,
        "repair_templates_path": str(repair_templates_path),
        "missing_check_registry_path": str(missing_check_registry_path),
        "discovered_task_count": len(all_rows),
        "included_task_count": len(rows),
        "excluded_task_count": len(all_rows) - len(rows),
        "task_count": len(rows),
        "pass_count": pass_count,
        "fail_count": fail_count,
        "tasks": rows,
    }
    payload["repair_template_coverage"] = coverage
    target_dir = output_dir.expanduser().resolve() if output_dir else tasks_root / "batch_pipeline_gate"
    write_outputs(target_dir, payload, repair_templates)
    return payload


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    if args.print_config_example:
        print(json.dumps(config_example(), ensure_ascii=False, sort_keys=True))
        return 0
    if args.init_repair_templates:
        payload = init_repair_templates(args.init_repair_templates)
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    if args.validate_repair_templates:
        payload = validate_repair_templates(args.validate_repair_templates, args.missing_check_registry)
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0 if payload["status"] == "ok" else 1
    if args.tasks_root is None:
        raise SystemExit("tasks_root is required unless --init-repair-templates, --validate-repair-templates, or --print-config-example is used")
    payload = run_batch(
        args.tasks_root,
        args.output_dir,
        args.overwrite,
        args.only_failed,
        args.min_priority,
        parse_diagnostic_arms(args.diagnostic_arms),
        args.repair_templates,
        args.missing_check_registry,
        args.min_repair_template_coverage,
    )
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
