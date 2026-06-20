#!/usr/bin/env python3
"""Score whether an EGAB agent brief is executable, grounded, and claim-safe."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.task_execution_contract import task_execution_contract_errors
except ModuleNotFoundError:
    from task_execution_contract import task_execution_contract_errors


QUALITY_VERSION = "egab.agent_brief_quality.v1"
EVIDENCE_ID_PATTERN = re.compile(r"\bE(?:\d[A-Za-z0-9_-]*|_[A-Za-z0-9_-]+)\b")
ACTIONABLE_ROUTE_TERMS = [
    "start with",
    "first implement",
    "modify ",
    "change ",
    "set ",
    "replace ",
    "add ",
    "reduce ",
    "increase ",
    "try ",
]
ROUTE_SECTION_HEADINGS = {
    "preferred route",
    "strong route plan",
    "route plan",
    "primary route",
    "recommended route",
}
TOP_LEVEL_ROUTE_ITEM_PATTERN = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+)")
NUMBERED_ROUTE_ITEM_PATTERN = re.compile(r"^\d+[.)]\s+")
MANDATORY_CHECKS = {
    "brief_present",
    "policy_reference",
    "evidence_traceability",
    "claim_boundary",
    "first_route_item_present",
    "actionable_route_step",
    "route_evidence_link",
    "route_edit_surface_link",
    "route_forbidden_surface_guard",
    "route_budget_guard",
    "route_context_fit",
    "route_metric_guard",
    "route_scope_guard",
    "route_pivot_rule",
    "route_risk_control",
    "route_mechanism_transfer",
    "route_mechanism_anchor",
    "route_evidence_mechanism_binding_summary",
    "route_execution_contract",
    "task_execution_contract_preserved",
    "operational_first_patch",
    "route_claim_boundary",
    "future_repair_boundary",
}
FIRST_ROUTE_CONTRACT_CHECKS = [
    "first_route_item_present",
    "actionable_route_step",
    "route_evidence_link",
    "route_edit_surface_link",
    "route_forbidden_surface_guard",
    "route_budget_guard",
    "route_context_fit",
    "route_metric_guard",
    "route_scope_guard",
    "route_pivot_rule",
    "route_risk_control",
    "route_mechanism_transfer",
    "route_mechanism_anchor",
    "route_evidence_mechanism_binding_summary",
    "route_execution_contract",
    "route_claim_boundary",
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.85)
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    parser.add_argument(
        "--require-review-bridge",
        action="store_true",
        help="Fail if policy_ir.review_status does not mark the brief as review-bridged.",
    )
    return parser.parse_args(argv)


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def evidence_ids(text: str) -> set[str]:
    return set(EVIDENCE_ID_PATTERN.findall(text))


def headings(text: str) -> set[str]:
    return {line.lstrip("#").strip().lower() for line in text.splitlines() if line.startswith("#")}


def policy_evidence_ids(policy_ir: Any) -> set[str]:
    if not isinstance(policy_ir, dict):
        return set()
    cards = policy_ir.get("evidence_cards")
    if not isinstance(cards, list):
        return set()
    return {str(card.get("evidence_id")) for card in cards if isinstance(card, dict) and card.get("evidence_id")}


def normalize_evidence_id_values(value: Any) -> set[str]:
    if isinstance(value, list):
        return {str(item).strip() for item in value if str(item).strip()}
    if isinstance(value, str) and value.strip():
        return evidence_ids(value)
    return set()


def route_cluster_rank(cluster: dict[str, Any], index: int) -> tuple[float, int]:
    rank = cluster.get("rank")
    if isinstance(rank, int | float):
        return float(rank), index
    return float("inf"), index


def primary_route_evidence_ids(policy_ir: Any) -> set[str]:
    fallback_ids = policy_evidence_ids(policy_ir)
    if not isinstance(policy_ir, dict):
        return fallback_ids
    clusters = policy_ir.get("route_clusters")
    if not isinstance(clusters, list):
        return fallback_ids
    valid_clusters = [(index, cluster) for index, cluster in enumerate(clusters) if isinstance(cluster, dict)]
    for _, cluster in sorted(valid_clusters, key=lambda item: route_cluster_rank(item[1], item[0])):
        ids = normalize_evidence_id_values(cluster.get("supporting_evidence_ids"))
        if ids:
            return ids
    return fallback_ids


def primary_route_cluster(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    clusters = policy_ir.get("route_clusters")
    if not isinstance(clusters, list):
        return {}
    valid_clusters = [(index, cluster) for index, cluster in enumerate(clusters) if isinstance(cluster, dict)]
    if not valid_clusters:
        return {}
    _, cluster = sorted(valid_clusters, key=lambda item: route_cluster_rank(item[1], item[0]))[0]
    return cluster


def normalize_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
        return [value.strip()]
    return []


def policy_allowed_edits(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    task_context = policy_ir.get("task_context")
    if not isinstance(task_context, dict):
        return []
    return normalize_strings(task_context.get("allowed_edits"))


def policy_forbidden_edits(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    task_context = policy_ir.get("task_context")
    if not isinstance(task_context, dict):
        return []
    return normalize_strings(task_context.get("forbidden_edits"))


def policy_budget_guards(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    task_context = policy_ir.get("task_context")
    if not isinstance(task_context, dict):
        return []
    return normalize_strings(task_context.get("budget")) + normalize_strings(task_context.get("resource_limits"))


def policy_metric_guards(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    task_context = policy_ir.get("task_context")
    if not isinstance(task_context, dict):
        return []
    return normalize_strings(task_context.get("metric")) + normalize_strings(task_context.get("success_rule"))


def policy_context_fits(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    task_context = policy_ir.get("task_context")
    if not isinstance(task_context, dict):
        return []
    return normalize_strings(task_context.get("benchmark")) + normalize_strings(task_context.get("task_regime"))


def policy_pivot_rules(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    rows = policy_ir.get("pivot_rules")
    if not isinstance(rows, list):
        return normalize_strings(rows)
    output: list[str] = []
    for row in rows:
        if isinstance(row, str) and row.strip():
            output.append(row.strip())
            continue
        if not isinstance(row, dict):
            continue
        from_route = str(row.get("from_route") or "").strip()
        to_route = str(row.get("to_route") or "").strip()
        condition = row.get("condition") if isinstance(row.get("condition"), dict) else {}
        description = str(condition.get("description") or condition.get("type") or "").strip()
        parts = [part for part in [from_route, to_route, description] if part]
        if parts:
            output.append(" ".join(parts))
    return output


def policy_known_failure_modes(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    rows = policy_ir.get("known_failure_modes")
    if not isinstance(rows, list):
        return normalize_strings(rows)
    output: list[str] = []
    for row in rows:
        if isinstance(row, str) and row.strip():
            output.append(row.strip())
            continue
        if not isinstance(row, dict):
            continue
        parts = [
            str(row.get("mode") or "").strip(),
            str(row.get("detection_hint") or "").strip(),
            str(row.get("mitigation") or "").strip(),
            str(row.get("category") or "").strip(),
        ]
        text = " ".join(part for part in parts if part)
        if text:
            output.append(text)
    return output


def primary_route_mechanisms(policy_ir: Any) -> list[str]:
    cluster = primary_route_cluster(policy_ir)
    return normalize_strings(cluster.get("mechanisms"))


def primary_route_mechanism_evidence(policy_ir: Any) -> list[dict[str, Any]]:
    cluster = primary_route_cluster(policy_ir)
    rows = cluster.get("mechanism_evidence")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def route_evidence_mechanism_bindings(policy_ir: Any) -> list[dict[str, Any]]:
    if not isinstance(policy_ir, dict):
        return []
    rows = policy_ir.get("route_evidence_mechanism_bindings")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def primary_route_binding(policy_ir: Any) -> dict[str, Any]:
    bindings = route_evidence_mechanism_bindings(policy_ir)
    if not bindings:
        return {}
    return sorted(bindings, key=lambda row: route_cluster_rank(row, 0))[0]


def primary_route_execution_contract(policy_ir: Any) -> dict[str, Any]:
    cluster = primary_route_cluster(policy_ir)
    contract = cluster.get("execution_contract") if isinstance(cluster, dict) else None
    return contract if isinstance(contract, dict) else {}


def policy_task_execution_contract(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    contract = policy_ir.get("task_execution_contract")
    return contract if isinstance(contract, dict) else {}


def has_task_execution_contract_preserved(text: str, policy_ir: Any) -> bool:
    contract = policy_task_execution_contract(policy_ir)
    if not contract:
        return True
    return not task_execution_contract_errors(contract, text)


def has_transferable_mechanism_evidence(policy_ir: Any) -> bool:
    cluster = primary_route_cluster(policy_ir)
    if not cluster:
        return True
    mechanisms = [item for item in normalize_strings(cluster.get("mechanisms")) if item != "task_specific_mechanism"]
    if not mechanisms:
        return False
    evidence_rows = primary_route_mechanism_evidence(policy_ir)
    if not evidence_rows:
        return False
    for row in evidence_rows:
        mechanism = str(row.get("mechanism") or "").strip()
        if mechanism == "task_specific_mechanism":
            continue
        if mechanism and mechanism not in mechanisms:
            continue
        evidence = row.get("evidence")
        if row.get("support_level") == "explicit_route_family_spec" or (isinstance(evidence, list) and bool(evidence)):
            return True
    return False


def has_any(text: str, needles: list[str]) -> bool:
    lowered = text.lower()
    return any(needle in lowered for needle in needles)


def has_all(text: str, needles: list[str]) -> bool:
    lowered = text.lower()
    return all(needle.lower() in lowered for needle in needles)


def tokens_for(value: str) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", value)
    }


def mechanism_anchor_terms(policy_ir: Any) -> set[str]:
    cluster = primary_route_cluster(policy_ir)
    values: list[str] = []
    values.extend(primary_route_mechanisms(policy_ir))
    for key in ["family", "label", "prior", "direction", "risk"]:
        value = cluster.get(key)
        if isinstance(value, str):
            values.append(value)
    for row in primary_route_mechanism_evidence(policy_ir):
        for key in ["mechanism", "support_level"]:
            value = row.get(key)
            if isinstance(value, str):
                values.append(value)
        evidence = row.get("evidence")
        if isinstance(evidence, list):
            values.extend(str(item) for item in evidence)
    stopwords = {
        "and",
        "benchmark",
        "candidate",
        "change",
        "context",
        "evidence",
        "explicit",
        "family",
        "mechanism",
        "route",
        "spec",
        "support",
        "task",
        "the",
        "with",
    }
    return {token for value in values for token in tokens_for(value) if token not in stopwords}


def has_route_mechanism_anchor(text: str, policy_ir: Any) -> bool:
    if not primary_route_cluster(policy_ir):
        return True
    if not has_transferable_mechanism_evidence(policy_ir):
        return False
    anchors = mechanism_anchor_terms(policy_ir)
    if not anchors:
        return False
    return bool(tokens_for(text) & anchors)


def route_binding_text(text: str) -> str:
    lines: list[str] = []
    active = False
    active_level: int | None = None
    for line in text.splitlines():
        heading = heading_name(line)
        if heading:
            level, name = heading
            if active and active_level is not None and level <= active_level:
                break
            if name == "route-evidence mechanism bindings":
                active = True
                active_level = level
                continue
        if active:
            lines.append(line)
    return "\n".join(lines)


def section_text(text: str, target_heading: str) -> str:
    lines: list[str] = []
    active = False
    active_level: int | None = None
    target = target_heading.strip().lower()
    for line in text.splitlines():
        heading = heading_name(line)
        if heading:
            level, name = heading
            if active and active_level is not None and level <= active_level:
                break
            if name == target:
                active = True
                active_level = level
                continue
        if active:
            lines.append(line)
    return "\n".join(lines)


def char_offset(text: str, needle: str) -> int | None:
    index = text.lower().find(needle.lower())
    return index if index >= 0 else None


def has_route_binding_summary(text: str, policy_ir: Any) -> bool:
    binding = primary_route_binding(policy_ir)
    if not binding:
        return True
    section = route_binding_text(text)
    if not section.strip():
        return False
    required_ids = set(normalize_evidence_id_values(binding.get("supporting_evidence_ids")))
    if required_ids and not required_ids.issubset(evidence_ids(section)):
        return False
    linked = set(normalize_strings(binding.get("linked_mechanisms")))
    route_mechanisms = set(normalize_strings(binding.get("route_mechanisms")))
    mechanisms = linked or route_mechanisms
    if not mechanisms:
        return False
    section_tokens = tokens_for(section)
    mechanism_tokens = {token for mechanism in mechanisms for token in tokens_for(mechanism)}
    return bool(section_tokens & mechanism_tokens)


def has_route_execution_contract(text: str, policy_ir: Any) -> bool:
    contract = primary_route_execution_contract(policy_ir)
    if not primary_route_cluster(policy_ir):
        return True
    if not contract:
        return False
    section = section_text(text, "execution contract")
    if not section.strip():
        return False
    mode = str(contract.get("required_execution_mode") or "").strip()
    if not mode or mode.lower() not in section.lower():
        return False
    artifacts = normalize_strings(contract.get("required_artifacts"))
    if artifacts:
        lowered = section.lower()
        for artifact in artifacts:
            if artifact.lower() not in lowered:
                return False
    downgrade = contract.get("downgrade_policy") if isinstance(contract.get("downgrade_policy"), dict) else {}
    if downgrade:
        if not has_any(section, ["downgrade", "proxy"]):
            return False
        if downgrade.get("requires_new_route_label") is True and not has_any(section, ["new route", "route label", "separate route"]):
            return False
    forbidden = normalize_strings(contract.get("forbidden_shortcuts"))
    if forbidden and not has_any(section, ["forbidden shortcut", "do not"]):
        return False
    return True


def policy_operational_first_patch(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    plan = policy_ir.get("operational_first_patch")
    return plan if isinstance(plan, dict) else {}


def has_operational_first_patch(text: str, policy_ir: Any) -> bool:
    plan = policy_operational_first_patch(policy_ir)
    if not plan:
        return True
    section = section_text(text, "operational first patch")
    if not section.strip():
        return False
    required_ids = {
        str(item).strip()
        for item in plan.get("supporting_evidence_ids", [])
        if str(item).strip()
    }
    evidence_actions = plan.get("evidence_actions") if isinstance(plan.get("evidence_actions"), list) else []
    required_ids.update(
        str(action.get("evidence_id") or "").strip()
        for action in evidence_actions
        if isinstance(action, dict) and str(action.get("evidence_id") or "").strip()
    )
    if required_ids and not required_ids.issubset(evidence_ids(section)):
        return False
    lowered = section.lower()
    for key in ["prediction_fields", "split_names"]:
        values = plan.get(key)
        if isinstance(values, list):
            for value in values:
                item = str(value).strip()
                if item and item.lower() not in lowered:
                    return False
    recipe_steps = plan.get("recipe_steps") if isinstance(plan.get("recipe_steps"), list) else []
    for step in recipe_steps[:4]:
        step_text = str(step).strip().rstrip(".")
        if step_text and step_text.lower() not in lowered:
            return False
    return has_any(section, ["round 1", "first patch", "recipe", "prediction contract"])


def policy_review_status(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    status = policy_ir.get("review_status")
    return status if isinstance(status, dict) else {}


def has_review_bridge(text: str, policy_ir: Any) -> bool:
    review_status = policy_review_status(policy_ir)
    if not review_status:
        return True
    if review_status.get("review_bridge_required") is not True:
        return True
    if review_status.get("verified_policy_ready") is not True:
        return False
    sources = review_status.get("sources")
    if isinstance(sources, list) and sources:
        return has_any(text, ["Review status: `ok`", "Review source files", "review source files"])
    return False


def risk_control_text(route_text: str) -> str:
    return "\n".join(line for line in route_text.splitlines() if "risk control" in line.lower())


def scope_guard_text(route_text: str) -> str:
    return "\n".join(line for line in route_text.splitlines() if "scope guard" in line.lower())


def pivot_rule_text(route_text: str) -> str:
    return "\n".join(
        line
        for line in route_text.splitlines()
        if has_any(line, ["pivot", "abandon", "stop", "abort"])
    )


def claim_boundary_text(route_text: str) -> str:
    return "\n".join(
        line
        for line in route_text.splitlines()
        if has_any(line, ["claim boundary", "claim", "endpoint"])
    )


def first_route_item_text(route_text: str) -> str:
    primary_lines: list[str] = []
    in_primary = False
    for line in route_text.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("#").strip().lower()
            if in_primary and heading:
                break
            in_primary = heading == "primary route"
            continue
        if in_primary:
            primary_lines.append(line)
    if primary_lines:
        route_text = "\n".join(primary_lines)

    def first_matching_item(pattern: re.Pattern[str]) -> str:
        lines: list[str] = []
        active = False
        for line in route_text.splitlines():
            if pattern.match(line):
                if active:
                    break
                active = True
                lines.append(line)
                continue
            if active:
                lines.append(line)
        return "\n".join(lines).strip()

    return first_matching_item(NUMBERED_ROUTE_ITEM_PATTERN) or first_matching_item(TOP_LEVEL_ROUTE_ITEM_PATTERN)


def has_complete_scope_guard(text: str) -> bool:
    return has_any(
        text,
        [
            "one mechanism",
            "single mechanism",
            "smallest reversible patch",
            "small reversible patch",
        ],
    ) and has_any(
        text,
        [
            "do not combine",
            "do not mix",
            "avoid combining",
            "avoid mixing",
        ],
    )


def has_failure_anchor(text: str, failure_modes: list[str]) -> bool:
    if not failure_modes:
        return True
    text_tokens = tokens_for(text)
    stopwords = {
        "and",
        "before",
        "because",
        "control",
        "failure",
        "guard",
        "risk",
        "route",
        "the",
        "use",
        "when",
        "with",
    }
    failure_tokens = {
        token
        for failure in failure_modes
        for token in tokens_for(failure)
        if token not in stopwords
    }
    return bool(text_tokens & failure_tokens)


def has_policy_rule_anchor(text: str, rules: list[str], action_terms: list[str]) -> bool:
    if not rules:
        return True
    if not has_any(text, action_terms):
        return False
    text_tokens = tokens_for(text)
    stopwords = {
        "and",
        "before",
        "budget",
        "diagnose",
        "if",
        "or",
        "pivot",
        "route",
        "same",
        "the",
        "then",
        "under",
        "when",
    }
    for rule in rules:
        rule_tokens = {token for token in tokens_for(rule) if token not in stopwords}
        if not rule_tokens or text_tokens & rule_tokens:
            return True
    return False


def policy_claim_boundaries(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    return normalize_strings(policy_ir.get("claim_boundaries"))


def has_claim_boundary_anchor(text: str, claim_boundaries: list[str]) -> bool:
    boundary_terms = [
        "claim boundary",
        "not endpoint superiority",
        "not endpoint evidence",
        "not endpoint proof",
        "endpoint claims require",
        "evidence supports route priority only",
    ]
    if not claim_boundaries:
        return has_any(text, boundary_terms)
    if not has_any(text, boundary_terms):
        return False
    text_tokens = tokens_for(text)
    stopwords = {
        "and",
        "boundary",
        "claim",
        "claims",
        "endpoint",
        "evidence",
        "from",
        "not",
        "only",
        "require",
        "required",
        "requires",
        "route",
        "supports",
        "the",
        "with",
    }
    for boundary in claim_boundaries:
        boundary_tokens = {token for token in tokens_for(boundary) if token not in stopwords}
        if not boundary_tokens or text_tokens & boundary_tokens:
            return True
    return False


def has_future_repair_signal(text: str) -> bool:
    return has_any(
        text,
        [
            "future-only outcome repairs",
            "future-only repair",
            "post-run diagnosis",
            "outcome failure review",
            "compare_control_winner_route_for_future_policy",
            "open_future_only_outcome_failure_review",
        ],
    )


def has_future_repair_boundary(text: str) -> bool:
    if not has_future_repair_signal(text):
        return True
    return has_any(text, ["future-only", "future egab artifacts", "future pre-registered", "next run only"]) and has_any(
        text,
        [
            "do not recompile",
            "completed runs",
            "completed run",
            "do not recompile treatment artifacts",
            "not recompile treatment artifacts",
        ],
    )


def heading_name(line: str) -> tuple[int, str] | None:
    match = re.match(r"^(#+)\s+(.+?)\s*$", line)
    if not match:
        return None
    return len(match.group(1)), match.group(2).strip().lower()


def route_section_text(text: str) -> str:
    lines: list[str] = []
    active_level: int | None = None
    for line in text.splitlines():
        heading = heading_name(line)
        if heading:
            level, name = heading
            if active_level is not None and level <= active_level:
                active_level = None
            if name in ROUTE_SECTION_HEADINGS:
                if active_level is not None and level > active_level:
                    lines.append(line)
                    continue
                active_level = level
                continue
        if active_level is not None:
            lines.append(line)
    return "\n".join(lines)


def score_brief(task_root: Path, pass_threshold: float, require_review_bridge: bool = False) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    brief_path = task_root / "agent_brief.md"
    brief_text = brief_path.read_text(encoding="utf-8", errors="replace") if brief_path.is_file() else ""
    policy_ir = read_json(task_root / "policy_ir.json")
    brief_headings = headings(brief_text)
    route_text = route_section_text(brief_text)
    first_route_item = first_route_item_text(route_text)
    first_route_text = first_route_item or route_text
    first_route_source = "first_route_item" if first_route_item else "route_section_fallback" if route_text.strip() else "missing"
    expected_ids = policy_evidence_ids(policy_ir)
    required_route_ids = primary_route_evidence_ids(policy_ir)
    found_ids = evidence_ids(brief_text)
    route_ids = evidence_ids(route_text)
    first_route_ids = evidence_ids(first_route_text)
    allowed_edits = policy_allowed_edits(policy_ir)
    forbidden_edits = policy_forbidden_edits(policy_ir)
    budget_guards = policy_budget_guards(policy_ir)
    metric_guards = policy_metric_guards(policy_ir)
    context_fits = policy_context_fits(policy_ir)
    pivot_rules = policy_pivot_rules(policy_ir)
    claim_boundaries = policy_claim_boundaries(policy_ir)
    known_failure_modes = policy_known_failure_modes(policy_ir)
    task_contract = policy_task_execution_contract(policy_ir)
    task_contract_errors = task_execution_contract_errors(task_contract, brief_text)
    checks = {
        "brief_present": bool(brief_text.strip()),
        "policy_reference": "policy_ir.json" in brief_text,
        "task_objective": "task objective" in brief_headings or "objective" in brief_headings,
        "route_priority": has_any(brief_text, ["preferred route", "primary route", "strong route plan", "route plan"]),
        "first_route_item_present": bool(first_route_item),
        "actionable_route_step": has_any(first_route_text, ACTIONABLE_ROUTE_TERMS),
        "route_evidence_link": bool(required_route_ids) and required_route_ids.issubset(first_route_ids),
        "route_edit_surface_link": not allowed_edits or has_any(first_route_text, allowed_edits),
        "route_forbidden_surface_guard": not forbidden_edits or has_all(first_route_text, forbidden_edits),
        "route_budget_guard": not budget_guards or has_all(first_route_text, budget_guards),
        "route_context_fit": not context_fits or has_all(first_route_text, context_fits),
        "route_metric_guard": not metric_guards or has_all(first_route_text, metric_guards),
        "route_scope_guard": has_complete_scope_guard(scope_guard_text(first_route_text)),
        "route_pivot_rule": has_policy_rule_anchor(
            pivot_rule_text(first_route_text),
            pivot_rules,
            ["pivot", "abandon", "stop", "abort"],
        ),
        "route_risk_control": not known_failure_modes
        or has_failure_anchor(risk_control_text(first_route_text), known_failure_modes),
        "route_mechanism_transfer": has_transferable_mechanism_evidence(policy_ir),
        "route_mechanism_anchor": has_route_mechanism_anchor(first_route_text, policy_ir),
        "route_evidence_mechanism_binding_summary": has_route_binding_summary(brief_text, policy_ir),
        "route_execution_contract": has_route_execution_contract(brief_text, policy_ir),
        "task_execution_contract_preserved": not task_contract_errors,
        "operational_first_patch": has_operational_first_patch(brief_text, policy_ir),
        "review_bridge": has_review_bridge(brief_text, policy_ir),
        "route_claim_boundary": has_claim_boundary_anchor(claim_boundary_text(first_route_text), claim_boundaries),
        "evidence_traceability": bool(expected_ids) and expected_ids.issubset(found_ids),
        "risk_controls": has_any(brief_text, ["risk control", "failure mode", "known failure", "reversible patch", "pivot if invalid"]),
        "claim_boundary": has_claim_boundary_anchor(brief_text, claim_boundaries)
        if claim_boundaries
        else has_any(brief_text, ["claim restrictions"]),
        "future_repair_boundary": has_future_repair_boundary(brief_text),
        "round_policy": has_any(brief_text, ["round policy", "diagnose", "pivot", "same budget"]),
    }
    score = sum(1 for value in checks.values() if value) / len(checks)
    missing_checks = [name for name, passed in checks.items() if not passed]
    mandatory_missing_checks = [name for name in missing_checks if name in MANDATORY_CHECKS]
    if require_review_bridge and "review_bridge" in missing_checks and "review_bridge" not in mandatory_missing_checks:
        mandatory_missing_checks.append("review_bridge")
    first_route_checks = {name: checks[name] for name in FIRST_ROUTE_CONTRACT_CHECKS}
    first_route_missing_checks = [name for name, passed in first_route_checks.items() if not passed]
    first_route_mandatory_missing_checks = [name for name in first_route_missing_checks if name in MANDATORY_CHECKS]
    first_route_contract_complete = not first_route_missing_checks and not first_route_mandatory_missing_checks
    passed = score >= pass_threshold and not mandatory_missing_checks
    brief_metrics = {
        "line_count": len(brief_text.splitlines()),
        "char_count": len(brief_text),
        "operational_first_patch_char_offset": char_offset(brief_text, "## Operational first patch"),
        "strong_route_plan_char_offset": char_offset(brief_text, "## Strong route plan"),
        "route_binding_summary_char_offset": char_offset(brief_text, "## Route-evidence mechanism bindings"),
    }
    warnings: list[str] = []
    if brief_metrics["char_count"] > 16000:
        warnings.append("agent_brief.md is long for a startup control input; move audit details into agent_brief_audit.md or policy_ir.json.")
    operational_offset = brief_metrics["operational_first_patch_char_offset"]
    if isinstance(operational_offset, int) and operational_offset > 5000:
        warnings.append("Operational first patch appears late in the brief; keep startup actions near the top.")
    elif operational_offset is None and checks.get("operational_first_patch"):
        warnings.append("Operational first patch check passed but the canonical heading was not found.")
    return {
        "contract_version": QUALITY_VERSION,
        "status": "ok" if passed else "failed",
        "task_root": str(task_root),
        "score": score,
        "passed": passed,
        "pass_threshold": pass_threshold,
        "checks": checks,
        "missing_checks": missing_checks,
        "mandatory_missing_checks": mandatory_missing_checks,
        "first_route_contract_complete": first_route_contract_complete,
        "first_route_contract": {
            "complete": first_route_contract_complete,
            "source": first_route_source,
            "required_evidence_ids": sorted(required_route_ids),
            "required_pivot_rules": pivot_rules,
            "required_claim_boundaries": claim_boundaries,
            "required_mechanisms": primary_route_mechanisms(policy_ir),
            "required_route_evidence_mechanism_binding": primary_route_binding(policy_ir),
            "required_execution_contract": primary_route_execution_contract(policy_ir),
            "required_task_execution_contract": task_contract,
            "task_execution_contract_errors": task_contract_errors,
            "mechanism_anchor_terms": sorted(mechanism_anchor_terms(policy_ir)),
            "evidence_ids": sorted(first_route_ids),
            "checks": first_route_checks,
            "missing_checks": first_route_missing_checks,
            "mandatory_missing_checks": first_route_mandatory_missing_checks,
        },
        "expected_evidence_ids": sorted(expected_ids),
        "required_route_evidence_ids": sorted(required_route_ids),
        "required_pivot_rules": pivot_rules,
        "required_claim_boundaries": claim_boundaries,
        "review_status": policy_review_status(policy_ir),
        "brief_evidence_ids": sorted(found_ids),
        "brief_metrics": brief_metrics,
        "warnings": warnings,
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_brief(args.task_root, args.pass_threshold, require_review_bridge=args.require_review_bridge)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
