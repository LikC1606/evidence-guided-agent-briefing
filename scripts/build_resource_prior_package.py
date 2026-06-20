#!/usr/bin/env python3
"""Build a frozen EGAB resource-prior package for downstream agents.

The package is a stronger pre-run prior than a brief-only mount: it contains a
compact brief, policy IR, a local searchable resource index, a read-only query
tool, and leakage/audit manifests. It must be generated before the downstream
agent starts and then treated as immutable input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

try:
    from scripts.task_execution_contract import (
        CONTRACT_VERSION as TASK_EXECUTION_CONTRACT_VERSION,
        build_task_execution_contract,
        render_task_execution_contract_appendix,
    )
except ModuleNotFoundError:
    from task_execution_contract import (
        CONTRACT_VERSION as TASK_EXECUTION_CONTRACT_VERSION,
        build_task_execution_contract,
        render_task_execution_contract_appendix,
    )


CONTRACT_VERSION = "egab.resource_prior.v1"
DEFAULT_OUTPUT_DIRNAME = "resource_prior"
MAX_TEXT_CHARS = 20000
PACKAGE_FILES = [
    "EGAB_AGENT_BRIEF.md",
    "policy_ir.json",
    "resource_manifest.json",
    "resource_index.jsonl",
    "resource_index.sqlite",
    "query_resource_index.py",
    "RESOURCE_PRIOR_GUIDE.md",
    "allowed_resource_contract.md",
    "contamination_precheck.json",
    "resource_prior_download_manifest.json",
    "resource_prior_facts.json",
    "resource_prior_facts.md",
    "resource_prior_playbook.json",
    "resource_prior_playbook.md",
    "task_execution_contract.json",
    "execution_contracts.json",
    "artifact_hashes.json",
]
FORBIDDEN_PATH_FRAGMENTS = [
    "hidden",
    "gold",
    "label",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path, limit: int = MAX_TEXT_CHARS) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[:limit]


def load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def stable_id(prefix: str, *parts: str) -> str:
    payload = "\n".join(parts)
    return f"{prefix}_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def evidence_cards(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "evidence_registry.json")
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("evidence_cards", "items", "cards"):
            items = payload.get(key)
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
    return []


def route_clusters(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    routes = policy_ir.get("route_clusters")
    if isinstance(routes, list):
        return [route for route in routes if isinstance(route, dict)]
    return []


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    if not path.is_file():
        return
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                yield payload


def compact_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "resource_id": str(record.get("resource_id") or ""),
        "resource_type": str(record.get("resource_type") or ""),
        "source_type": str(record.get("source_type") or ""),
        "source": str(record.get("source") or ""),
        "title": str(record.get("title") or ""),
        "summary": str(record.get("summary") or ""),
        "content": str(record.get("content") or "")[:MAX_TEXT_CHARS],
        "route_family": str(record.get("route_family") or ""),
        "evidence_ids": normalize_list(record.get("evidence_ids")),
        "tags": normalize_list(record.get("tags")),
        "allowed_use": str(record.get("allowed_use") or "pre-run route selection and implementation planning"),
        "claim_boundary": str(record.get("claim_boundary") or "Resource-prior evidence supports route priority only, not endpoint superiority."),
    }


def task_context_record(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "task_context.json")
    if not isinstance(payload, dict):
        return []
    return [
        compact_record(
            {
                "resource_id": "task_context",
                "resource_type": "task_contract",
                "source_type": "local_artifact",
                "source": "task_context.json",
                "title": "Task contract",
                "summary": "Benchmark, metric, budget, allowed edits, forbidden edits, and success rule.",
                "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "tags": ["task_contract", "benchmark", "metric", "budget"],
            }
        )
    ]


def evidence_records(task_root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in evidence_cards(task_root):
        evidence_id = str(item.get("evidence_id") or item.get("id") or stable_id("evidence", json.dumps(item, sort_keys=True)))
        title = str(item.get("title") or item.get("source") or evidence_id)
        source = str(item.get("url") or item.get("source") or "")
        summary = str(item.get("summary") or item.get("abstract") or item.get("claim") or "")
        records.append(
            compact_record(
                {
                    "resource_id": evidence_id,
                    "resource_type": "evidence_card",
                    "source_type": str(item.get("evidence_type") or item.get("source_type") or "evidence"),
                    "source": source,
                    "title": title,
                    "summary": summary,
                    "content": json.dumps(item, ensure_ascii=False, sort_keys=True),
                    "route_family": str(item.get("route_family") or ""),
                    "evidence_ids": [evidence_id],
                    "tags": ["evidence_card", *normalize_list(item.get("route_families"))],
                }
            )
        )
    return records


def policy_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for index, route in enumerate(route_clusters(policy_ir), start=1):
        family = str(route.get("family") or route.get("route_family") or f"route_{index}")
        title = str(route.get("label") or route.get("title") or family)
        evidence_ids = normalize_list(route.get("supporting_evidence_ids") or route.get("evidence_ids"))
        content = json.dumps(route, ensure_ascii=False, sort_keys=True)
        records.append(
            compact_record(
                {
                    "resource_id": str(route.get("route_id") or stable_id("route", family, title, content)),
                    "resource_type": "route_policy",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": title,
                    "summary": str(route.get("description") or route.get("rationale") or title),
                    "content": content,
                    "route_family": family,
                    "evidence_ids": evidence_ids,
                    "tags": ["route_policy", family],
                }
            )
        )
    for index, rule in enumerate(normalize_list(policy_ir.get("pivot_rules")), start=1):
        records.append(
            compact_record(
                {
                    "resource_id": stable_id("pivot", rule),
                    "resource_type": "pivot_rule",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": f"Pivot rule {index}",
                    "summary": rule,
                    "content": rule,
                    "tags": ["pivot_rule"],
                }
            )
        )
    for index, boundary in enumerate(normalize_list(policy_ir.get("claim_boundaries")), start=1):
        records.append(
            compact_record(
                {
                    "resource_id": stable_id("claim_boundary", boundary),
                    "resource_type": "claim_boundary",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": f"Claim boundary {index}",
                    "summary": boundary,
                    "content": boundary,
                    "tags": ["claim_boundary"],
                }
            )
        )
    return records


def failure_mode_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    items = policy_ir.get("known_failure_modes")
    if not isinstance(items, list):
        return records
    for index, item in enumerate(items, start=1):
        if isinstance(item, dict):
            content = json.dumps(item, ensure_ascii=False, sort_keys=True)
            mode = str(item.get("mode") or item.get("description") or item.get("mode_id") or f"Failure mode {index}")
            mode_id = str(item.get("mode_id") or stable_id("failure_mode", mode, content))
            category = str(item.get("category") or "")
            route_family = str(item.get("route_family") or "")
            mitigation = str(item.get("mitigation") or item.get("suggested_action") or "")
            detection = str(item.get("detection_hint") or "")
            evidence_ids = normalize_list(item.get("evidence_ids"))
        elif isinstance(item, str) and item.strip():
            mode = item.strip()
            mode_id = stable_id("failure_mode", mode)
            category = ""
            route_family = ""
            mitigation = ""
            detection = ""
            evidence_ids = []
            content = mode
        else:
            continue
        summary = mitigation or detection or mode
        records.append(
            compact_record(
                {
                    "resource_id": mode_id,
                    "resource_type": "failure_mode",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": mode,
                    "summary": summary,
                    "content": content,
                    "route_family": route_family,
                    "evidence_ids": evidence_ids,
                    "tags": ["failure_mode", category, route_family],
                    "claim_boundary": "Failure modes are diagnostic priors and validity checks, not endpoint evidence.",
                }
            )
        )
    return records


def diagnostic_prior_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    task_profile = policy_ir.get("task_profile")
    diagnostic_prior = policy_ir.get("diagnostic_prior")
    if isinstance(diagnostic_prior, dict) and not isinstance(task_profile, dict):
        candidate = diagnostic_prior.get("task_profile")
        task_profile = candidate if isinstance(candidate, dict) else None
    if isinstance(task_profile, dict):
        missing = ", ".join(normalize_list(task_profile.get("missing_core_fields"))) or "none"
        records.append(
            compact_record(
                {
                    "resource_id": "task_profile",
                    "resource_type": "task_profile",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": "Task diagnostic profile",
                    "summary": f"Core task profile; missing fields: {missing}.",
                    "content": json.dumps(task_profile, ensure_ascii=False, sort_keys=True),
                    "tags": ["task_profile", "diagnostic_prior"],
                    "claim_boundary": "Task profile is a pre-run contract prior, not endpoint evidence.",
                }
            )
        )
    if not isinstance(diagnostic_prior, dict):
        return records
    records.append(
        compact_record(
            {
                "resource_id": "diagnostic_prior",
                "resource_type": "diagnostic_prior",
                "source_type": "policy_ir",
                "source": "policy_ir.json",
                "title": "Diagnostic prior",
                "summary": "Diagnostic questions, validation gates, pivot triggers, and route action templates.",
                "content": json.dumps(diagnostic_prior, ensure_ascii=False, sort_keys=True),
                "tags": ["diagnostic_prior", "validation_gates", "action_templates"],
                "claim_boundary": "Diagnostic prior guides route execution; endpoint claims require comparable downstream runs.",
            }
        )
    )
    for key, resource_type, title in [
        ("metric_priority_policy", "metric_priority_policy", "Metric priority policy"),
        ("trajectory_control", "trajectory_control", "Route trajectory control"),
    ]:
        row = diagnostic_prior.get(key)
        if not isinstance(row, dict):
            continue
        records.append(
            compact_record(
                {
                    "resource_id": key,
                    "resource_type": resource_type,
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": title,
                    "summary": str(
                        row.get("primary_metric")
                        or row.get("primary_route_id")
                        or row.get("auxiliary_metric_policy")
                        or title
                    ),
                    "content": json.dumps(row, ensure_ascii=False, sort_keys=True),
                    "tags": ["diagnostic_prior", resource_type, "trajectory_guard"],
                    "claim_boundary": f"{title} guides downstream decisions and audits; endpoint claims require valid matched runs.",
                }
            )
        )
    for item_type, resource_type, title_prefix in [
        ("diagnostic_questions", "diagnostic_question", "Diagnostic question"),
        ("source_requirements", "source_requirement", "Source requirement"),
        ("validation_gates", "validation_gate", "Validation gate"),
        ("pivot_triggers", "pivot_trigger", "Pivot trigger"),
        ("action_templates", "action_template", "Action template"),
    ]:
        rows = diagnostic_prior.get(item_type)
        if not isinstance(rows, list):
            continue
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                continue
            row_id = str(
                row.get("question_id")
                or row.get("requirement_id")
                or row.get("gate_id")
                or row.get("trigger_id")
                or row.get("template_id")
                or stable_id(resource_type, json.dumps(row, sort_keys=True))
            )
            title = str(row.get("question") or row.get("role") or row.get("condition") or row.get("scope") or f"{title_prefix} {index}")
            summary = str(
                row.get("why")
                or row.get("query_seed")
                or row.get("pass_condition")
                or row.get("action")
                or row.get("fail_action")
                or title
            )
            route_family = str(row.get("route_family") or row.get("scope") or "")
            records.append(
                compact_record(
                    {
                        "resource_id": row_id,
                        "resource_type": resource_type,
                        "source_type": "policy_ir",
                        "source": "policy_ir.json",
                        "title": title,
                        "summary": summary,
                        "content": json.dumps(row, ensure_ascii=False, sort_keys=True),
                        "route_family": route_family,
                        "evidence_ids": normalize_list(row.get("evidence_ids")),
                        "tags": ["diagnostic_prior", resource_type, route_family],
                        "claim_boundary": "Diagnostic prior records support planning and validation only.",
                    }
                )
            )
    return records


def route_portfolio(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    portfolio: list[dict[str, Any]] = []
    for index, route in enumerate(route_clusters(policy_ir), start=1):
        contract = route.get("execution_contract") if isinstance(route.get("execution_contract"), dict) else {}
        portfolio.append(
            {
                "rank": route.get("rank", index),
                "priority": route.get("priority", route.get("rank", index)),
                "route_id": str(route.get("route_id") or stable_id("route", str(route.get("family") or ""), str(index))),
                "family": str(route.get("family") or route.get("route_family") or ""),
                "label": str(route.get("label") or route.get("title") or route.get("family") or ""),
                "supporting_evidence_ids": normalize_list(route.get("supporting_evidence_ids") or route.get("evidence_ids")),
                "required_execution_mode": str(contract.get("required_execution_mode") or ""),
                "required_artifacts": normalize_list(contract.get("required_artifacts")),
                "claim_boundary": "Route priority is a pre-run prior and must be tested by downstream benchmark feedback.",
            }
        )
    return portfolio


def task_context(policy_ir: dict[str, Any], task_root: Path) -> dict[str, Any]:
    embedded = policy_ir.get("task_context")
    if isinstance(embedded, dict):
        return embedded
    loaded = load_json(task_root / "task_context.json")
    return loaded if isinstance(loaded, dict) else {}


def metric_contract(context: dict[str, Any]) -> dict[str, str]:
    metric = context.get("metric") if isinstance(context, dict) else None
    success_rule = str(context.get("success_rule") or "comparable validation under the locked task contract").strip()
    if isinstance(metric, dict):
        primary = str(metric.get("primary") or metric.get("name") or "declared benchmark primary metric").strip()
        secondary = str(metric.get("secondary") or "").strip()
        direction = str(metric.get("direction") or metric.get("metric_direction") or "unspecified").strip()
    else:
        text = str(metric or "declared benchmark primary metric").strip()
        primary = text
        secondary = ""
        lowered = text.lower()
        if any(term in lowered for term in ["higher is better", "maximize", "accuracy", "auc", "f1"]):
            direction = "higher_is_better"
        elif any(term in lowered for term in ["lower is better", "minimize", "loss", "error", "rmse", "mae"]):
            direction = "lower_is_better"
        else:
            direction = "unspecified"
    return {
        "primary_metric": primary,
        "secondary_metric": secondary,
        "metric_direction": direction,
        "success_rule": success_rule,
    }


def generic_metric_priority_policy(context: dict[str, Any]) -> dict[str, Any]:
    metric = metric_contract(context)
    secondary = metric["secondary_metric"] or "auxiliary/proxy metrics"
    return {
        "contract_version": "egab.metric_priority_policy.v1",
        "primary_metric": metric["primary_metric"],
        "metric_direction": metric["metric_direction"],
        "primary_success_rule": metric["success_rule"],
        "auxiliary_metric_policy": (
            f"{secondary} may diagnose route behavior, but must not override the primary metric "
            "when selecting, continuing, pivoting, or claiming a route."
        ),
        "conflict_resolution_rules": [
            "If auxiliary/proxy metrics improve but the primary metric is neutral, worse, invalid, or unmeasured, treat the route as non-improving for continuation decisions.",
            "Continue or promote a route only when the primary metric improves under the locked comparator, or when the next step explicitly repairs the primary-metric contract.",
            "Report endpoint claims on the declared primary metric first; auxiliary metrics are diagnostic context unless pre-registered as co-primary.",
        ],
        "required_feedback_fields": [
            "round_id",
            "selected_route_id",
            "primary_metric_value",
            "primary_metric_delta",
            "primary_metric_valid",
            "auxiliary_metrics",
            "decision",
            "decision_basis",
        ],
        "linked_failure_mode_ids": ["FM_METRIC_PRIORITY_INVERSION", "FM_METRIC_BASELINE_MISALIGNMENT"],
        "claim_boundary": "Metric priority policy governs downstream route decisions; it is not endpoint evidence.",
    }


def generic_trajectory_control(policy_ir: dict[str, Any]) -> dict[str, Any]:
    routes = route_portfolio(policy_ir)
    primary_route_id = str(routes[0].get("route_id") or "") if routes else ""
    route_ids = [str(route.get("route_id") or "") for route in routes if str(route.get("route_id") or "").strip()]
    return {
        "contract_version": "egab.trajectory_control.v1",
        "primary_route_id": primary_route_id,
        "known_route_ids": route_ids,
        "downstream_free_route_allowed": True,
        "free_route_requires_label": True,
        "required_round_record_fields": [
            "round_id",
            "selected_route_id",
            "route_label",
            "mechanism_under_test",
            "supporting_evidence_ids",
            "required_execution_mode",
            "required_artifacts_status",
            "validation_gate_results",
            "primary_metric_feedback",
            "route_drift_status",
            "next_decision",
        ],
        "adherence_checks": [
            "The selected route either matches an evidence-linked route_id or is explicitly labeled as a free-route/pivot alternative.",
            "The mechanism under test remains stable within the round and matches the route evidence/mechanism binding.",
            "The required execution mode and artifacts are produced before endpoint feedback is interpreted.",
            "The next-round decision cites primary-metric feedback and validation-gate status.",
        ],
        "drift_conditions": [
            "The route optimizes a secondary/proxy metric while primary-metric feedback is neutral, worse, invalid, or absent.",
            "The mechanism, route family, execution mode, or success criterion changes without a new route label.",
            "The route drops required artifacts, source requirements, or validation gates without recording a downgrade.",
            "A broad multi-mechanism change is made after weak feedback without a pivot record.",
        ],
        "correction_actions": [
            "Run one bounded diagnosis to identify metric, output, artifact, or mechanism failure.",
            "Refine only if primary-metric feedback supports the same mechanism; otherwise pivot to the next evidence-linked route or label a free-route alternative.",
            "Mark rounds with missing artifacts or unlabeled route drift as invalid/downgraded for EGAB-effect claims.",
        ],
        "linked_failure_mode_ids": [
            "FM_ROUTE_TRAJECTORY_DRIFT",
            "FM_METRIC_PRIORITY_INVERSION",
            "FM_UNGROUNDED_ROUTE_EXPANSION",
            "FM_ARTIFACTLESS_ROUTE_CLAIM",
        ],
        "claim_boundary": "Trajectory control audits route adherence and drift; endpoint claims require valid matched downstream runs.",
    }


def ensure_policy_runtime_controls(policy_ir: dict[str, Any], task_root: Path) -> dict[str, Any]:
    """Return a package-local policy IR with generic execution controls filled in."""
    policy = dict(policy_ir)
    context = task_context(policy, task_root)
    if context and not isinstance(policy.get("task_context"), dict):
        policy["task_context"] = context
    task_contract = build_task_execution_contract(task_root, policy)
    if task_contract.get("status") == "ok":
        policy["task_execution_contract"] = task_contract
    diagnostic = dict(policy.get("diagnostic_prior") if isinstance(policy.get("diagnostic_prior"), dict) else {})
    if diagnostic.get("contract_version") != "egab.diagnostic_prior.v1":
        diagnostic["contract_version"] = "egab.diagnostic_prior.v1"
    if not isinstance(diagnostic.get("metric_priority_policy"), dict):
        diagnostic["metric_priority_policy"] = generic_metric_priority_policy(context)
    if not isinstance(diagnostic.get("trajectory_control"), dict):
        diagnostic["trajectory_control"] = generic_trajectory_control(policy)
    diagnostic.setdefault(
        "claim_boundary",
        "Diagnostic priors guide route choice and execution checks; they are not endpoint evidence.",
    )
    policy["diagnostic_prior"] = diagnostic
    return policy


def execution_contract_bundle(policy_ir: dict[str, Any]) -> dict[str, Any]:
    routes: list[dict[str, Any]] = []
    by_mode: dict[str, int] = {}
    for item in route_portfolio(policy_ir):
        mode = item["required_execution_mode"] or "unspecified"
        by_mode[mode] = by_mode.get(mode, 0) + 1
        routes.append(item)
    primary = routes[0]["route_id"] if routes else ""
    return {
        "contract_version": "egab.execution_contract_bundle.v1",
        "primary_route_id": primary,
        "route_count": len(routes),
        "execution_mode_counts": by_mode,
        "routes": routes,
        "audit_command": "egab.py execution-artifacts --policy-ir policy_ir.json --run-root <round_or_run_dir>",
        "claim_boundary": "Execution contracts validate route execution evidence, not endpoint superiority.",
    }


def execution_contract_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for route in route_clusters(policy_ir):
        contract = route.get("execution_contract") if isinstance(route.get("execution_contract"), dict) else None
        if not contract:
            continue
        route_id = str(route.get("route_id") or route.get("family") or stable_id("route", json.dumps(route, sort_keys=True)))
        mode = str(contract.get("required_execution_mode") or "")
        records.append(
            compact_record(
                {
                    "resource_id": f"execution_contract_{route_id}",
                    "resource_type": "execution_contract",
                    "source_type": "policy_ir",
                    "source": "policy_ir.json",
                    "title": f"Execution contract for {route.get('label') or route_id}",
                    "summary": f"Requires {mode} with artifacts: {', '.join(normalize_list(contract.get('required_artifacts')))}",
                    "content": json.dumps(contract, ensure_ascii=False, sort_keys=True),
                    "route_family": str(route.get("family") or ""),
                    "evidence_ids": normalize_list(route.get("supporting_evidence_ids")),
                    "tags": ["execution_contract", mode],
                    "claim_boundary": "Execution contract evidence validates route execution, not endpoint superiority.",
                }
            )
        )
    return records


def task_execution_contract_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    contract = policy_ir.get("task_execution_contract")
    if not isinstance(contract, dict) or contract.get("contract_version") != TASK_EXECUTION_CONTRACT_VERSION:
        return []
    records = [
        compact_record(
            {
                "resource_id": "task_execution_contract",
                "resource_type": "task_execution_contract",
                "source_type": "policy_ir",
                "source": "task_execution_contract.json",
                "title": "Task execution contract",
                "summary": "Source-derived index basis, field preservation, output format, and valid-value constraints.",
                "content": json.dumps(contract, ensure_ascii=False, sort_keys=True),
                "tags": ["task_execution_contract", "output_contract", "field_preservation", "indexing"],
                "claim_boundary": str(
                    contract.get("claim_boundary")
                    or "Task execution contracts preserve benchmark-visible constraints; they are not endpoint evidence."
                ),
            }
        )
    ]
    for key, resource_type in [
        ("indexing_contracts", "indexing_contract"),
        ("field_preservation_contracts", "field_preservation_contract"),
        ("forbidden_field_contracts", "forbidden_field_contract"),
        ("output_contracts", "output_contract"),
        ("valid_value_contracts", "valid_value_contract"),
    ]:
        rows = contract.get(key)
        if not isinstance(rows, list):
            continue
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                continue
            records.append(
                compact_record(
                    {
                        "resource_id": f"{resource_type}_{index}",
                        "resource_type": resource_type,
                        "source_type": "task_execution_contract",
                        "source": str(row.get("source_path") or "task_execution_contract.json"),
                        "title": str(row.get("scope") or resource_type),
                        "summary": str(row.get("evidence") or row.get("basis") or row.get("scope") or ""),
                        "content": json.dumps(row, ensure_ascii=False, sort_keys=True),
                        "tags": ["task_execution_contract", resource_type, str(row.get("basis") or "")],
                        "claim_boundary": "This is a task-format contract, not endpoint evidence.",
                    }
                )
            )
    return records


def operational_first_patch_records(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    plan = policy_ir.get("operational_first_patch")
    if not isinstance(plan, dict) or not plan:
        return []
    return [
        compact_record(
            {
                "resource_id": "operational_first_patch",
                "resource_type": "operational_first_patch",
                "source_type": "policy_ir",
                "source": "policy_ir.json",
                "title": "Operational first patch",
                "summary": str(plan.get("route_family") or "Primary route round-1 execution recipe"),
                "content": json.dumps(plan, ensure_ascii=False, sort_keys=True),
                "route_family": str(plan.get("route_family") or ""),
                "evidence_ids": normalize_list(plan.get("supporting_evidence_ids")),
                "tags": ["operational_first_patch", "round_1"],
                "claim_boundary": "Operational first patch is a pre-run route-fit prior, not endpoint evidence.",
            }
        )
    ]


def retrieval_records(task_root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in iter_jsonl(task_root / "retrieval" / "raw_results.jsonl"):
        title = str(item.get("title") or item.get("name") or item.get("url") or "")
        if not title:
            continue
        content = str(item.get("abstract") or item.get("summary") or item.get("description") or "")
        records.append(
            compact_record(
                {
                    "resource_id": stable_id("retrieval", title, str(item.get("url") or item.get("source") or "")),
                    "resource_type": "retrieval_candidate",
                    "source_type": str(item.get("source_type") or item.get("provider") or "retrieval"),
                    "source": str(item.get("url") or item.get("source") or ""),
                    "title": title,
                    "summary": content[:1000],
                    "content": json.dumps(item, ensure_ascii=False, sort_keys=True),
                    "tags": ["retrieval_candidate", str(item.get("evidence_type") or "")],
                }
            )
        )
    return records


def nonpaper_records(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "retrieval" / "nonpaper_sources" / "nonpaper_sources.json")
    if isinstance(payload, dict):
        items = payload.get("sources") or payload.get("items") or []
    elif isinstance(payload, list):
        items = payload
    else:
        items = []
    records: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("name") or item.get("url") or "non-paper source")
        source = str(item.get("url") or item.get("source") or item.get("path") or "")
        records.append(
            compact_record(
                {
                    "resource_id": stable_id("nonpaper", title, source),
                    "resource_type": "nonpaper_source",
                    "source_type": str(item.get("source_type") or "nonpaper"),
                    "source": source,
                    "title": title,
                    "summary": str(item.get("summary") or item.get("description") or ""),
                    "content": json.dumps(item, ensure_ascii=False, sort_keys=True),
                    "tags": ["nonpaper_source"],
                }
            )
        )
    return records


def local_doc_records(task_root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for base_name in ("source_docs", "parsed_docs"):
        base = task_root / base_name
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv"}:
                continue
            relative = path.relative_to(task_root)
            text = read_text(path)
            records.append(
                compact_record(
                    {
                        "resource_id": stable_id("localdoc", str(relative)),
                        "resource_type": "local_document",
                        "source_type": "local_artifact",
                        "source": str(relative),
                        "title": str(relative),
                        "summary": text[:500].replace("\n", " "),
                        "content": text,
                        "tags": [base_name, path.suffix.lower().lstrip(".")],
                    }
                )
            )
    return records


def download_manifest_records(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "resource_prior_download_manifest.json")
    if not isinstance(payload, dict):
        return []
    records = [
        compact_record(
            {
                "resource_id": "resource_prior_download_manifest",
                "resource_type": "download_manifest",
                "source_type": "resource_prior_sources",
                "source": "resource_prior_download_manifest.json",
                "title": "Resource-prior download manifest",
                "summary": f"{payload.get('collected_count', 0)} collected sources for frozen resource prior.",
                "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "tags": ["download_manifest", "provenance"],
            }
        )
    ]
    for item in payload.get("sources", []):
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("source_id") or stable_id("downloaded", json.dumps(item, sort_keys=True)))
        records.append(
            compact_record(
                {
                    "resource_id": f"download_{source_id}",
                    "resource_type": "downloaded_source",
                    "source_type": str(item.get("kind") or "downloaded_source"),
                    "source": str(item.get("source") or item.get("stored_relative_path") or ""),
                    "title": str(item.get("title") or source_id),
                    "summary": f"{item.get('role', 'resource_prior_source')} stored at {item.get('stored_relative_path', '')}",
                    "content": json.dumps(item, ensure_ascii=False, sort_keys=True),
                    "tags": ["downloaded_source", str(item.get("role") or "")],
                    "claim_boundary": "Downloaded source provenance is not endpoint evidence.",
                }
            )
        )
    return records


def resource_prior_playbook_records(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "resource_prior_playbook.json")
    if not isinstance(payload, dict):
        return []
    records = [
        compact_record(
            {
                "resource_id": "resource_prior_playbook",
                "resource_type": "resource_prior_playbook",
                "source_type": "resource_prior_playbook",
                "source": "resource_prior_playbook.json",
                "title": "Resource-prior downstream playbook",
                "summary": "Startup query plan, round loop, route-use rules, and pivot controls for using the frozen prior.",
                "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "tags": ["resource_prior_playbook", "startup_protocol", "round_loop", "pivot_control"],
                "claim_boundary": "The playbook guides source-prior use; it is not endpoint evidence or a fixed route prescription.",
            }
        )
    ]
    for index, step in enumerate(payload.get("startup_sequence", []), start=1):
        if not isinstance(step, dict):
            continue
        records.append(
            compact_record(
                {
                    "resource_id": f"playbook_startup_{index}",
                    "resource_type": "playbook_step",
                    "source_type": "resource_prior_playbook",
                    "source": "resource_prior_playbook.json",
                    "title": str(step.get("name") or f"Startup step {index}"),
                    "summary": str(step.get("purpose") or ""),
                    "content": json.dumps(step, ensure_ascii=False, sort_keys=True),
                    "tags": ["resource_prior_playbook", "startup_sequence"],
                    "claim_boundary": "Playbook steps are execution guidance, not endpoint evidence.",
                }
            )
        )
    for index, step in enumerate(payload.get("round_loop", []), start=1):
        if not isinstance(step, dict):
            continue
        records.append(
            compact_record(
                {
                    "resource_id": f"playbook_round_{index}",
                    "resource_type": "playbook_step",
                    "source_type": "resource_prior_playbook",
                    "source": "resource_prior_playbook.json",
                    "title": str(step.get("name") or f"Round-loop step {index}"),
                    "summary": str(step.get("purpose") or ""),
                    "content": json.dumps(step, ensure_ascii=False, sort_keys=True),
                    "tags": ["resource_prior_playbook", "round_loop"],
                    "claim_boundary": "Playbook steps are execution guidance, not endpoint evidence.",
                }
            )
        )
    return records


def resource_prior_fact_records(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "resource_prior_facts.json")
    if not isinstance(payload, dict):
        return []
    records = [
        compact_record(
            {
                "resource_id": "resource_prior_facts",
                "resource_type": "resource_prior_facts",
                "source_type": "resource_prior_facts",
                "source": "resource_prior_facts.json",
                "title": "Resource-prior facts",
                "summary": f"{payload.get('fact_count', 0)} extracted pre-run source facts.",
                "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "tags": ["resource_prior_facts", "source_fact"],
                "claim_boundary": "Extracted facts are pre-run source-derived contract hints, not endpoint evidence.",
            }
        )
    ]
    facts = payload.get("facts")
    if not isinstance(facts, list):
        return records
    for index, item in enumerate(facts, start=1):
        if not isinstance(item, dict):
            continue
        fact_type = str(item.get("fact_type") or "source_fact")
        fact_id = str(item.get("fact_id") or stable_id("fact", json.dumps(item, sort_keys=True), str(index)))
        records.append(
            compact_record(
                {
                    "resource_id": fact_id,
                    "resource_type": "source_fact",
                    "source_type": "resource_prior_facts",
                    "source": str(item.get("source_path") or "resource_prior_facts.json"),
                    "title": f"{fact_type}: {item.get('source_role', '')}",
                    "summary": str(item.get("evidence_span") or ""),
                    "content": json.dumps(item, ensure_ascii=False, sort_keys=True),
                    "tags": ["source_fact", fact_type, str(item.get("source_role") or "")],
                    "claim_boundary": str(item.get("claim_boundary") or "Source fact is a pre-run contract hint, not endpoint evidence."),
                }
            )
        )
    return records


def dedupe_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for record in records:
        resource_id = str(record.get("resource_id") or "")
        if not resource_id:
            continue
        if resource_id in seen:
            resource_id = stable_id("resource", resource_id, str(len(seen)))
            record = {**record, "resource_id": resource_id}
        seen.add(resource_id)
        deduped.append(record)
    return deduped


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def write_sqlite(path: Path, records: list[dict[str, Any]]) -> None:
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE resources (
                resource_id TEXT PRIMARY KEY,
                resource_type TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                route_family TEXT NOT NULL,
                evidence_ids_json TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                allowed_use TEXT NOT NULL,
                claim_boundary TEXT NOT NULL
            )
            """
        )
        connection.execute("CREATE INDEX idx_resources_type ON resources(resource_type)")
        connection.execute("CREATE INDEX idx_resources_route_family ON resources(route_family)")
        rows = [
            (
                record["resource_id"],
                record["resource_type"],
                record["source_type"],
                record["source"],
                record["title"],
                record["summary"],
                record["content"],
                record["route_family"],
                json.dumps(record["evidence_ids"], ensure_ascii=False),
                json.dumps(record["tags"], ensure_ascii=False),
                record["allowed_use"],
                record["claim_boundary"],
            )
            for record in records
        ]
        connection.executemany(
            """
            INSERT INTO resources (
                resource_id, resource_type, source_type, source, title, summary, content,
                route_family, evidence_ids_json, tags_json, allowed_use, claim_boundary
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()
    finally:
        connection.close()


QUERY_TOOL = r'''#!/usr/bin/env python3
"""Query a frozen EGAB resource-prior index."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


def connect(index: Path) -> sqlite3.Connection:
    if not index.is_file():
        raise FileNotFoundError(f"resource index not found: {index}")
    connection = sqlite3.connect(index)
    connection.row_factory = sqlite3.Row
    return connection


def print_rows(rows: list[sqlite3.Row], limit: int) -> None:
    payload = []
    for row in rows[:limit]:
        payload.append(
            {
                "resource_id": row["resource_id"],
                "resource_type": row["resource_type"],
                "source_type": row["source_type"],
                "source": row["source"],
                "title": row["title"],
                "summary": row["summary"],
                "content": row["content"][:4000],
                "route_family": row["route_family"],
                "evidence_ids": json.loads(row["evidence_ids_json"]),
                "tags": json.loads(row["tags_json"]),
                "claim_boundary": row["claim_boundary"],
            }
        )
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["search", "routes", "failures", "sources", "facts", "stats"])
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--index", type=Path, default=Path(__file__).with_name("resource_index.sqlite"))
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--type", dest="fact_type", default="", help="Filter `facts` by fact_type.")
    parser.add_argument("--requirement-id", default="", help="Filter `facts` by source requirement id.")
    args = parser.parse_args()
    connection = connect(args.index.expanduser().resolve())
    try:
        if args.command == "stats":
            count = connection.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
            by_type = [
                dict(row)
                for row in connection.execute(
                    "SELECT resource_type, COUNT(*) AS count FROM resources GROUP BY resource_type ORDER BY count DESC"
                )
            ]
            print(json.dumps({"resource_count": count, "by_type": by_type}, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.command == "routes":
            rows = list(
                connection.execute(
                    "SELECT * FROM resources WHERE resource_type = 'route_policy' ORDER BY title LIMIT ?",
                    (args.limit,),
                )
            )
            print_rows(rows, args.limit)
            return 0
        if args.command == "failures":
            rows = list(
                connection.execute(
                    """
                    SELECT * FROM resources
                    WHERE resource_type IN (
                        'pivot_rule',
                        'claim_boundary',
                        'failure_mode',
                        'validation_gate',
                        'pivot_trigger',
                        'action_template',
                        'diagnostic_prior',
                        'metric_priority_policy',
                        'trajectory_control'
                    )
                       OR title LIKE '%failure%'
                       OR summary LIKE '%failure%'
                       OR content LIKE '%failure%'
                    LIMIT ?
                    """,
                    (args.limit,),
                )
            )
            print_rows(rows, args.limit)
            return 0
        if args.command == "sources":
            rows = list(
                connection.execute(
                    """
                    SELECT * FROM resources
                    WHERE resource_type IN (
                        'source_requirement',
                        'download_manifest',
                        'downloaded_source',
                        'local_document',
                        'retrieval_candidate',
                        'nonpaper_source'
                    )
                    LIMIT ?
                    """,
                    (args.limit,),
                )
            )
            print_rows(rows, args.limit)
            return 0
        if args.command == "facts":
            if args.fact_type or args.requirement_id:
                predicates = ["resource_type = 'source_fact'"]
            else:
                predicates = ["resource_type IN ('source_fact', 'resource_prior_facts')"]
            params = []
            if args.fact_type:
                predicates.append("content LIKE ?")
                params.append(f'%"fact_type": "{args.fact_type}"%')
            if args.requirement_id:
                predicates.append("content LIKE ?")
                params.append(f'%"requirement_id": "{args.requirement_id}"%')
            params.append(args.limit)
            rows = list(
                connection.execute(
                    f"""
                    SELECT * FROM resources
                    WHERE {' AND '.join(predicates)}
                    LIMIT ?
                    """,
                    tuple(params),
                )
            )
            print_rows(rows, args.limit)
            return 0
        pattern = f"%{args.query}%"
        rows = list(
            connection.execute(
                """
                SELECT * FROM resources
                WHERE title LIKE ?
                   OR summary LIKE ?
                   OR content LIKE ?
                   OR route_family LIKE ?
                   OR tags_json LIKE ?
                LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, pattern, args.limit),
            )
        )
        print_rows(rows, args.limit)
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
'''


def write_query_tool(path: Path) -> None:
    path.write_text(QUERY_TOOL, encoding="utf-8")
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_guide(path: Path, resource_count: int) -> None:
    path.write_text(
        "\n".join(
            [
                "# EGAB Resource Prior Guide",
                "",
                "This package is a startup-frozen EGAB prior. Use it before and during downstream optimization, but do not modify it.",
                "",
                "## Files",
                "",
                "- `EGAB_AGENT_BRIEF.md`: compact startup control brief.",
                "- `policy_ir.json`: machine-readable route policy.",
                "- `resource_index.sqlite`: frozen searchable resource database.",
                "- `resource_index.jsonl`: line-delimited mirror of the index.",
                "- `query_resource_index.py`: read-only local query helper.",
                "- `resource_manifest.json`: provenance and freeze contract.",
                "- `resource_prior_playbook.md`: startup sequence, round loop, and pivot protocol for using this prior.",
                "- `resource_prior_playbook.json`: machine-readable version of the playbook.",
                "- `resource_prior_facts.md`: human-readable source-derived contract facts.",
                "- `resource_prior_facts.json`: machine-readable source-derived contract facts.",
                "- `task_execution_contract.json`: source-derived index, field-preservation, output-format, and valid-value constraints.",
                "- `execution_contracts.json`: route execution modes, required artifacts, and downgrade rules.",
                "- `contamination_precheck.json`: pre-run leakage scan.",
                "",
                "## First Action",
                "",
                "Read `resource_prior_playbook.md` before making the first downstream change. Use it to lock metric/output contracts, choose one testable mechanism, and define a pivot condition.",
                "",
                "## Query Examples",
                "",
                "```bash",
                "cat resource_prior_playbook.md",
                "python query_resource_index.py stats",
                "python query_resource_index.py routes",
                "python query_resource_index.py failures",
                "python query_resource_index.py sources",
                "python query_resource_index.py facts",
                "python query_resource_index.py facts --type output_contract",
                "python query_resource_index.py facts --requirement-id src_benchmark_contract",
                "python query_resource_index.py search \"task_execution_contract\"",
                "python query_resource_index.py search \"indexing_contract\"",
                "python query_resource_index.py search \"field_preservation_contract\"",
                "python query_resource_index.py search \"execution_contract\"",
                "python query_resource_index.py search \"validation_gate\"",
                "python query_resource_index.py search \"metric_priority_policy\"",
                "python query_resource_index.py search \"trajectory_control\"",
                "python query_resource_index.py search \"baseline metric\"",
                "```",
                "",
                "For model-backed routes, downstream execution must produce the required raw/config/parse artifacts. Validate with `egab.py execution-artifacts --policy-ir policy_ir.json --run-root <round_or_run_dir>`.",
                "",
                f"The frozen index contains {resource_count} records.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def write_allowed_contract(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "# Allowed Resource Contract",
                "",
                "- This resource prior is generated before the downstream agent starts.",
                "- The downstream agent may read and query files in this package.",
                "- The downstream agent must not modify files in this package.",
                "- The package must not include hidden labels, evaluator answers, target locks, sibling outputs, same-comparison endpoint scores, or no-brief trajectories.",
                "- Runtime queries must use only the frozen local index. They must not call EGAB, search the web, or refresh resources unless a new experiment arm is declared.",
                "- Claims from this package support route priority and implementation planning only; they are not endpoint evidence.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def contamination_precheck(task_root: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    checked_sources = sorted({str(record.get("source") or "") for record in records if str(record.get("source") or "")})
    for source in checked_sources:
        lowered = source.lower()
        matched = [fragment for fragment in FORBIDDEN_PATH_FRAGMENTS if fragment in lowered]
        if matched:
            errors.append(f"resource source path looks forbidden ({', '.join(matched)}): {source}")
    for forbidden in ("target_lock.json", "baseline_trajectory.json", "no_brief_results.tsv"):
        if any(path.name == forbidden for path in task_root.rglob("*")):
            warnings.append(f"task root contains {forbidden}; it was not intentionally indexed and should be reviewed")
    return {
        "contract_version": "egab.resource_prior_contamination_precheck.v1",
        "status": "ok" if not errors else "failed",
        "checked_at": now_iso(),
        "checked_source_count": len(checked_sources),
        "forbidden_path_fragments": FORBIDDEN_PATH_FRAGMENTS,
        "errors": errors,
        "warnings": warnings,
        "claim_boundary": "This is a path/provenance scan. It does not prove semantic absence of leakage.",
    }


def artifact_hashes(output_dir: Path) -> dict[str, Any]:
    file_hashes: dict[str, str] = {}
    for name in PACKAGE_FILES:
        if name == "artifact_hashes.json":
            continue
        path = output_dir / name
        if path.is_file():
            file_hashes[name] = "sha256:" + sha256_file(path)
    normalized = json.dumps(file_hashes, sort_keys=True, separators=(",", ":"))
    return {
        "contract_version": "egab.resource_prior_hashes.v1",
        "generated_at": now_iso(),
        "file_hashes": file_hashes,
        "bundle_hash": "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
    }


def runtime_control_appendix(policy_ir: dict[str, Any]) -> str:
    diagnostic = policy_ir.get("diagnostic_prior") if isinstance(policy_ir.get("diagnostic_prior"), dict) else {}
    metric_policy = diagnostic.get("metric_priority_policy") if isinstance(diagnostic.get("metric_priority_policy"), dict) else {}
    trajectory = diagnostic.get("trajectory_control") if isinstance(diagnostic.get("trajectory_control"), dict) else {}
    if not metric_policy and not trajectory:
        return ""
    lines = [
        "",
        "## Runtime Control Appendix",
        "",
        "These controls are generated by the resource-prior packager for downstream execution auditability.",
    ]
    if metric_policy:
        lines.extend(
            [
                "",
                "### Metric Priority Policy",
                "",
                f"- Primary metric: {metric_policy.get('primary_metric', '')}",
                f"- Metric direction: {metric_policy.get('metric_direction', '')}",
                f"- Auxiliary metric policy: {metric_policy.get('auxiliary_metric_policy', '')}",
            ]
        )
        for rule in normalize_list(metric_policy.get("conflict_resolution_rules"))[:3]:
            lines.append(f"- Conflict rule: {rule}")
    if trajectory:
        lines.extend(
            [
                "",
                "### Trajectory Control",
                "",
                f"- Primary route id: {trajectory.get('primary_route_id', '')}",
                f"- Free-route alternatives require label: {trajectory.get('free_route_requires_label', '')}",
            ]
        )
        fields = normalize_list(trajectory.get("required_round_record_fields"))
        if fields:
            lines.append(f"- Required round record fields: {', '.join(fields[:8])}.")
        for condition in normalize_list(trajectory.get("drift_conditions"))[:3]:
            lines.append(f"- Drift condition: {condition}")
    return "\n".join(lines).rstrip() + "\n"


def task_execution_appendix(policy_ir: dict[str, Any]) -> str:
    contract = policy_ir.get("task_execution_contract")
    if not isinstance(contract, dict):
        return ""
    return render_task_execution_contract_appendix(contract)


def copy_brief_and_policy(task_root: Path, output_dir: Path, policy_ir: dict[str, Any] | None = None) -> None:
    brief = task_root / "agent_brief.md"
    policy = task_root / "policy_ir.json"
    if not brief.is_file():
        raise FileNotFoundError(f"required source brief missing: {brief}")
    if not policy.is_file():
        raise FileNotFoundError(f"required source policy missing: {policy}")
    brief_text = brief.read_text(encoding="utf-8", errors="replace")
    if policy_ir is not None and "## Runtime Control Appendix" not in brief_text:
        appendix = runtime_control_appendix(policy_ir)
        if appendix:
            brief_text = brief_text.rstrip() + "\n" + appendix
    if policy_ir is not None and "## Task Execution Contract Appendix" not in brief_text:
        appendix = task_execution_appendix(policy_ir)
        if appendix:
            brief_text = brief_text.rstrip() + "\n" + appendix
    (output_dir / "EGAB_AGENT_BRIEF.md").write_text(brief_text, encoding="utf-8")
    if policy_ir is None:
        shutil.copy2(policy, output_dir / "policy_ir.json")
    else:
        write_json(output_dir / "policy_ir.json", policy_ir)


def copy_or_write_download_manifest(task_root: Path, output_dir: Path) -> None:
    source = task_root / "resource_prior_download_manifest.json"
    target = output_dir / "resource_prior_download_manifest.json"
    if source.is_file():
        shutil.copy2(source, target)
        return
    write_json(
        target,
        {
            "contract_version": "egab.resource_prior_sources.v1",
            "status": "not_collected",
            "generated_at": now_iso(),
            "task_root": str(task_root),
            "source_count": 0,
            "collected_count": 0,
            "runtime_refresh_allowed": False,
            "pre_run_only": True,
            "sources": [],
            "errors": [],
            "claim_boundary": "No explicit resource-prior source collection was run before package build.",
        },
    )


def copy_or_write_resource_prior_facts(task_root: Path, output_dir: Path) -> None:
    source_json = task_root / "resource_prior_facts.json"
    target_json = output_dir / "resource_prior_facts.json"
    source_md = task_root / "resource_prior_facts.md"
    target_md = output_dir / "resource_prior_facts.md"
    if source_json.is_file():
        shutil.copy2(source_json, target_json)
    else:
        write_json(
            target_json,
            {
                "contract_version": "egab.resource_prior_facts.v1",
                "status": "not_extracted",
                "generated_at": now_iso(),
                "task_root": str(task_root),
                "fact_count": 0,
                "fact_types": {},
                "facts": [],
                "pre_run_only": True,
                "runtime_refresh_allowed": False,
                "claim_boundary": "No resource-prior fact extraction was run before package build.",
            },
        )
    if source_md.is_file():
        shutil.copy2(source_md, target_md)
    else:
        target_md.write_text(
            "# Resource Prior Facts\n\n"
            "- Status: `not_extracted`\n"
            "- Fact count: `0`\n"
            "- Claim boundary: No resource-prior fact extraction was run before package build.\n",
            encoding="utf-8",
        )


def source_requirements(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    diagnostic = policy_ir.get("diagnostic_prior")
    if not isinstance(diagnostic, dict):
        return []
    rows = diagnostic.get("source_requirements")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def diagnostic_items(policy_ir: dict[str, Any], key: str) -> list[dict[str, Any]]:
    diagnostic = policy_ir.get("diagnostic_prior")
    if not isinstance(diagnostic, dict):
        return []
    rows = diagnostic.get(key)
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def fact_type_counts(task_root: Path) -> dict[str, int]:
    payload = load_json(task_root / "resource_prior_facts.json")
    if not isinstance(payload, dict):
        return {}
    values = payload.get("fact_types")
    if isinstance(values, dict):
        counts: dict[str, int] = {}
        for key, value in values.items():
            try:
                counts[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
        return counts
    return {}


def requirement_coverage(task_root: Path) -> list[dict[str, Any]]:
    payload = load_json(task_root / "resource_prior_facts.json")
    if not isinstance(payload, dict):
        return []
    rows = payload.get("requirement_coverage")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def query_commands_for_playbook(task_root: Path, policy_ir: dict[str, Any]) -> list[dict[str, str]]:
    commands = [
        {
            "purpose": "Inspect available frozen resources before changing code.",
            "command": "python query_resource_index.py stats",
        },
        {
            "purpose": "Lock source-derived index basis, field preservation, output schema, and valid-value constraints.",
            "command": "python query_resource_index.py search \"task_execution_contract\"",
        },
        {
            "purpose": "List evidence-linked route candidates without treating them as fixed answers.",
            "command": "python query_resource_index.py routes",
        },
        {
            "purpose": "Review failure controls, validation gates, and pivot triggers.",
            "command": "python query_resource_index.py failures",
        },
    ]
    counts = fact_type_counts(task_root)
    for fact_type in [
        "metric_contract",
        "output_contract",
        "baseline_contract",
        "split_or_subpopulation",
        "resource_or_database",
        "edit_surface_contract",
    ]:
        if counts.get(fact_type, 0) > 0:
            commands.append(
                {
                    "purpose": f"Lock {fact_type.replace('_', ' ')} before selecting a route.",
                    "command": f"python query_resource_index.py facts --type {fact_type}",
                }
            )
    seen_requirements: set[str] = set()
    for item in source_requirements(policy_ir):
        requirement_id = str(item.get("requirement_id") or "")
        if not requirement_id or requirement_id in seen_requirements:
            continue
        seen_requirements.add(requirement_id)
        commands.append(
            {
                "purpose": f"Audit source-derived facts for required source `{requirement_id}`.",
                "command": f"python query_resource_index.py facts --requirement-id {requirement_id}",
            }
        )
    return commands


def build_resource_prior_playbook_payload(task_root: Path, policy_ir: dict[str, Any]) -> dict[str, Any]:
    routes = route_portfolio(policy_ir)
    primary = routes[0] if routes else {}
    requirements = source_requirements(policy_ir)
    diagnostic_prior = policy_ir.get("diagnostic_prior") if isinstance(policy_ir.get("diagnostic_prior"), dict) else {}
    metric_priority_policy = (
        diagnostic_prior.get("metric_priority_policy")
        if isinstance(diagnostic_prior.get("metric_priority_policy"), dict)
        else {}
    )
    trajectory_control = (
        diagnostic_prior.get("trajectory_control")
        if isinstance(diagnostic_prior.get("trajectory_control"), dict)
        else {}
    )
    validation_gates = diagnostic_items(policy_ir, "validation_gates")
    pivot_triggers = diagnostic_items(policy_ir, "pivot_triggers")
    action_templates = diagnostic_items(policy_ir, "action_templates")
    query_plan = query_commands_for_playbook(task_root, policy_ir)
    task_execution_contract = (
        policy_ir.get("task_execution_contract")
        if isinstance(policy_ir.get("task_execution_contract"), dict)
        else {}
    )
    return {
        "contract_version": "egab.resource_prior_playbook.v1",
        "generated_at": now_iso(),
        "task_root": str(task_root),
        "pre_run_only": True,
        "runtime_refresh_allowed": False,
        "downstream_free_route": True,
        "primary_route_id": str(primary.get("route_id") or ""),
        "route_count": len(routes),
        "source_requirement_count": len(requirements),
        "fact_types": fact_type_counts(task_root),
        "requirement_coverage": requirement_coverage(task_root),
        "query_plan": query_plan,
        "task_execution_contract": task_execution_contract,
        "metric_priority_policy": metric_priority_policy,
        "trajectory_control": trajectory_control,
        "startup_sequence": [
            {
                "name": "freeze_contracts",
                "purpose": "Before proposing a candidate, lock the metric direction, output format, index basis, identity fields, allowed edits, forbidden edits, and available public resources.",
                "commands": [
                    item["command"]
                    for item in query_plan
                    if "facts" in item["command"] or "stats" in item["command"] or "task_execution_contract" in item["command"]
                ],
                "required_decision": "Write a short contract note in the downstream run log before implementation.",
            },
            {
                "name": "lock_primary_metric_priority",
                "purpose": "Declare which metric controls continue/repair/pivot decisions and how auxiliary metrics may be used.",
                "commands": ["python query_resource_index.py search \"metric_priority_policy\""],
                "required_decision": "Record the primary metric, metric direction, and rule for conflicts between primary and auxiliary metrics.",
            },
            {
                "name": "select_one_testable_route",
                "purpose": "Choose one evidence-linked route or a justified free-route alternative; do not combine unrelated mechanisms in the same round.",
                "commands": ["python query_resource_index.py routes", "python query_resource_index.py failures"],
                "required_decision": "Record the selected mechanism, expected metric effect, and rollback condition.",
            },
            {
                "name": "bind_route_trajectory",
                "purpose": "Before execution, bind the selected route to a route_id, mechanism, evidence IDs, execution mode, and validation gates.",
                "commands": ["python query_resource_index.py search \"trajectory_control\"", "python query_resource_index.py failures"],
                "required_decision": "Record selected_route_id, mechanism_under_test, supporting_evidence_ids, and route drift criteria.",
            },
            {
                "name": "preflight_output_and_leakage",
                "purpose": "Check output schema, index basis, field preservation, valid-value constraints, and contamination guards before scoring or submitting any candidate artifact.",
                "commands": [
                    "python query_resource_index.py facts --type output_contract",
                    "python query_resource_index.py search \"task_execution_contract\"",
                    "python query_resource_index.py failures",
                ],
                "required_decision": "If any task execution contract is unclear, spend the round repairing the contract instead of optimizing the model.",
            },
        ],
        "round_loop": [
            {
                "name": "single_mechanism_change",
                "purpose": "Change exactly one reversible mechanism per round unless the task explicitly requires a bundle.",
                "success_signal": "Comparable validation or parser feedback improves under the locked metric contract.",
                "failure_signal": "Invalid output, missing artifacts, neutral result after comparable validation, or evidence conflict.",
            },
            {
                "name": "artifact_first_validation",
                "purpose": "Generate and inspect required artifacts before relying on endpoint score.",
                "success_signal": "Required output/config/log artifacts exist and match the output contract.",
                "failure_signal": "Parser mismatch, missing artifact, hidden-data dependency, or untracked resource use.",
            },
            {
                "name": "primary_metric_first_feedback",
                "purpose": "Use the declared primary metric as the continuation criterion before considering auxiliary or proxy metrics.",
                "success_signal": "Primary metric improves under the locked comparator, or the round explicitly repairs the primary-metric contract.",
                "failure_signal": "Auxiliary metric improves while primary metric is neutral, worse, invalid, or absent.",
            },
            {
                "name": "route_trajectory_guard",
                "purpose": "Before the next round, audit whether the mechanism stayed on the selected route or made a labeled pivot/free-route move.",
                "success_signal": "Round log records selected_route_id, mechanism, evidence IDs, execution artifacts, validation gates, and drift status.",
                "failure_signal": "Mechanism, success criterion, execution mode, or route family changes without a route transition record.",
            },
            {
                "name": "pivot_or_refine",
                "purpose": "Refine only when the mechanism has a positive comparable signal; otherwise pivot using the failure controls.",
                "success_signal": "Mechanism-local evidence supports another focused refinement.",
                "failure_signal": "Repeated neutral/negative signal or violated validation gate.",
            },
        ],
        "route_portfolio": routes,
        "validation_gates": validation_gates,
        "pivot_triggers": pivot_triggers,
        "action_templates": action_templates,
        "claim_boundary": "This playbook operationalizes frozen pre-run priors. It must not be treated as endpoint evidence or a fixed solution list.",
    }


def render_resource_prior_playbook(payload: dict[str, Any]) -> str:
    lines = [
        "# Resource Prior Playbook",
        "",
        "- Use this before the first downstream action and at each pivot.",
        "- Keep downstream search free-route: the playbook supplies contracts and validation controls, not fixed answers.",
        "- Claims here are pre-run priors, not endpoint evidence.",
        "",
        "## Query Plan",
        "",
    ]
    for item in payload.get("query_plan", []):
        if not isinstance(item, dict):
            continue
        lines.append(f"- `{item.get('command', '')}`: {item.get('purpose', '')}")
    task_execution_contract = (
        payload.get("task_execution_contract")
        if isinstance(payload.get("task_execution_contract"), dict)
        else {}
    )
    if task_execution_contract.get("status") == "ok":
        lines.extend(
            [
                "",
                "## Task Execution Contract",
                "",
                "- Source-derived output/index/field constraints are frozen in `task_execution_contract.json`.",
            ]
        )
        for item in task_execution_contract.get("indexing_contracts", [])[:5]:
            if isinstance(item, dict):
                lines.append(f"- Indexing: `{item.get('scope', '')}` must stay `{item.get('basis', '')}`.")
        for item in task_execution_contract.get("field_preservation_contracts", [])[:4]:
            if isinstance(item, dict):
                fields = ", ".join(normalize_list(item.get("required_fields"))[:10])
                if fields:
                    lines.append(f"- Preserve fields: {fields}.")
        if task_execution_contract.get("valid_value_contracts"):
            lines.append("- Use only valid output-domain values from the listed valid-value contracts.")
    metric_policy = payload.get("metric_priority_policy") if isinstance(payload.get("metric_priority_policy"), dict) else {}
    if metric_policy:
        lines.extend(
            [
                "",
                "## Metric Priority Policy",
                "",
                f"- Primary metric: {metric_policy.get('primary_metric', '')}",
                f"- Metric direction: {metric_policy.get('metric_direction', '')}",
                f"- Auxiliary metric policy: {metric_policy.get('auxiliary_metric_policy', '')}",
            ]
        )
        for rule in metric_policy.get("conflict_resolution_rules", [])[:3]:
            if str(rule).strip():
                lines.append(f"- Conflict rule: {rule}")
    trajectory_control = payload.get("trajectory_control") if isinstance(payload.get("trajectory_control"), dict) else {}
    if trajectory_control:
        lines.extend(
            [
                "",
                "## Trajectory Control",
                "",
                f"- Primary route id: {trajectory_control.get('primary_route_id', '')}",
                f"- Free-route alternatives require label: {trajectory_control.get('free_route_requires_label', '')}",
            ]
        )
        for check in trajectory_control.get("adherence_checks", [])[:4]:
            if str(check).strip():
                lines.append(f"- Adherence check: {check}")
        for condition in trajectory_control.get("drift_conditions", [])[:3]:
            if str(condition).strip():
                lines.append(f"- Drift condition: {condition}")
    lines.extend(["", "## Startup Sequence", ""])
    for item in payload.get("startup_sequence", []):
        if not isinstance(item, dict):
            continue
        lines.extend(
            [
                f"### {item.get('name', '')}",
                "",
                f"- Purpose: {item.get('purpose', '')}",
                f"- Required decision: {item.get('required_decision', '')}",
                "",
            ]
        )
    lines.extend(["## Round Loop", ""])
    for item in payload.get("round_loop", []):
        if not isinstance(item, dict):
            continue
        lines.extend(
            [
                f"### {item.get('name', '')}",
                "",
                f"- Purpose: {item.get('purpose', '')}",
                f"- Success signal: {item.get('success_signal', '')}",
                f"- Failure signal: {item.get('failure_signal', '')}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def ensure_resource_prior_playbook(task_root: Path, policy_ir: dict[str, Any]) -> None:
    json_path = task_root / "resource_prior_playbook.json"
    md_path = task_root / "resource_prior_playbook.md"
    payload = build_resource_prior_playbook_payload(task_root, policy_ir)
    write_json(json_path, payload)
    md_path.write_text(render_resource_prior_playbook(payload), encoding="utf-8")


def copy_resource_prior_playbook(task_root: Path, output_dir: Path) -> None:
    source_json = task_root / "resource_prior_playbook.json"
    source_md = task_root / "resource_prior_playbook.md"
    if not source_json.is_file() or not source_md.is_file():
        raise FileNotFoundError("resource prior playbook was not generated")
    shutil.copy2(source_json, output_dir / "resource_prior_playbook.json")
    shutil.copy2(source_md, output_dir / "resource_prior_playbook.md")


def ensure_resource_prior_facts(task_root: Path) -> None:
    facts_path = task_root / "resource_prior_facts.json"
    markdown_path = task_root / "resource_prior_facts.md"
    if facts_path.is_file() and markdown_path.is_file():
        return
    try:
        from scripts.extract_resource_prior_facts import extract_facts, render_markdown
    except ModuleNotFoundError:
        from extract_resource_prior_facts import extract_facts, render_markdown

    payload = extract_facts(task_root)
    write_json(facts_path, payload)
    markdown_path.write_text(render_markdown(payload), encoding="utf-8")


def build_records(task_root: Path, policy_ir: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if policy_ir is None:
        policy_payload = load_json(task_root / "policy_ir.json")
        policy_ir = policy_payload if isinstance(policy_payload, dict) else {}
    records = [
        *task_context_record(task_root),
        *evidence_records(task_root),
        *diagnostic_prior_records(policy_ir),
        *failure_mode_records(policy_ir),
        *policy_records(policy_ir),
        *execution_contract_records(policy_ir),
        *task_execution_contract_records(policy_ir),
        *operational_first_patch_records(policy_ir),
        *retrieval_records(task_root),
        *nonpaper_records(task_root),
        *local_doc_records(task_root),
        *download_manifest_records(task_root),
        *resource_prior_playbook_records(task_root),
        *resource_prior_fact_records(task_root),
    ]
    return dedupe_records(records)


def build_package(task_root: Path, output_dir: Path, overwrite: bool) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not task_root.is_dir():
        raise FileNotFoundError(f"task_root not found: {task_root}")
    if output_dir.exists() and overwrite:
        shutil.rmtree(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(f"output_dir already exists and is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    ensure_resource_prior_facts(task_root)
    policy_payload = load_json(task_root / "policy_ir.json")
    policy_ir = ensure_policy_runtime_controls(policy_payload if isinstance(policy_payload, dict) else {}, task_root)
    task_contract = policy_ir.get("task_execution_contract")
    if isinstance(task_contract, dict):
        write_json(task_root / "task_execution_contract.json", task_contract)
    ensure_resource_prior_playbook(task_root, policy_ir)
    records = build_records(task_root, policy_ir)
    copy_brief_and_policy(task_root, output_dir, policy_ir)
    copy_or_write_download_manifest(task_root, output_dir)
    copy_or_write_resource_prior_facts(task_root, output_dir)
    copy_resource_prior_playbook(task_root, output_dir)
    contracts = execution_contract_bundle(policy_ir)
    write_json(output_dir / "execution_contracts.json", contracts)
    task_contract = policy_ir.get("task_execution_contract")
    if isinstance(task_contract, dict):
        write_json(output_dir / "task_execution_contract.json", task_contract)
    else:
        write_json(
            output_dir / "task_execution_contract.json",
            {
                "contract_version": TASK_EXECUTION_CONTRACT_VERSION,
                "status": "empty",
                "generated_at": now_iso(),
                "task_root": str(task_root),
                "source_count": 0,
                "indexing_contracts": [],
                "field_preservation_contracts": [],
                "forbidden_field_contracts": [],
                "output_contracts": [],
                "valid_value_contracts": [],
                "brief_must_include": [],
                "forbidden_drift": [],
                "claim_boundary": "No task execution contract was extracted.",
            },
        )
    write_jsonl(output_dir / "resource_index.jsonl", records)
    write_sqlite(output_dir / "resource_index.sqlite", records)
    write_query_tool(output_dir / "query_resource_index.py")
    write_guide(output_dir / "RESOURCE_PRIOR_GUIDE.md", len(records))
    write_allowed_contract(output_dir / "allowed_resource_contract.md")
    precheck = contamination_precheck(task_root, records)
    write_json(output_dir / "contamination_precheck.json", precheck)

    manifest = {
        "contract_version": CONTRACT_VERSION,
        "generated_at": now_iso(),
        "mode": "resource-prior",
        "source_task_root": str(task_root),
        "package_root": str(output_dir),
        "pre_run_only": True,
        "runtime_refresh_allowed": False,
        "dynamic_egab_calls_allowed": False,
        "resource_count": len(records),
        "resource_types": sorted({record["resource_type"] for record in records}),
        "route_portfolio": route_portfolio(policy_ir),
        "execution_contract_summary": {
            "contract_version": contracts["contract_version"],
            "route_count": contracts["route_count"],
            "execution_mode_counts": contracts["execution_mode_counts"],
            "primary_route_id": contracts["primary_route_id"],
        },
        "mount_files": PACKAGE_FILES,
        "forbidden_inputs": [
            "hidden labels",
            "evaluator answer material",
            "target locks",
            "sibling quest outputs",
            "same-comparison endpoint scores",
            "no-brief trajectories",
            "post-run debug logs",
        ],
        "contamination_precheck": {
            "status": precheck["status"],
            "path": "contamination_precheck.json",
        },
        "claim_boundary": "Resource-prior artifacts are route and implementation priors, not endpoint evidence.",
    }
    write_json(output_dir / "resource_manifest.json", manifest)
    hashes = artifact_hashes(output_dir)
    write_json(output_dir / "artifact_hashes.json", hashes)

    status = "ok" if precheck["status"] == "ok" else "failed"
    return {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "task_root": str(task_root),
        "output_dir": str(output_dir),
        "resource_count": len(records),
        "resource_types": manifest["resource_types"],
        "bundle_hash": hashes["bundle_hash"],
        "manifest": str(output_dir / "resource_manifest.json"),
        "errors": precheck["errors"],
        "warnings": precheck["warnings"],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    task_root = args.task_root.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve() if args.output_dir else task_root / DEFAULT_OUTPUT_DIRNAME
    try:
        payload = build_package(task_root, output_dir, args.overwrite)
    except Exception as exc:
        payload = {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "task_root": str(task_root),
            "output_dir": str(output_dir),
            "errors": [str(exc)],
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
