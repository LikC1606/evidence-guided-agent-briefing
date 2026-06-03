#!/usr/bin/env python3
"""Score whether an EGAB agent brief is executable, grounded, and claim-safe."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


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
    "route_claim_boundary",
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
    "route_claim_boundary",
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.85)
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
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
    return normalize_strings(policy_ir.get("pivot_rules"))


def policy_known_failure_modes(policy_ir: Any) -> list[str]:
    if not isinstance(policy_ir, dict):
        return []
    return normalize_strings(policy_ir.get("known_failure_modes"))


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
    lines: list[str] = []
    active = False
    for line in route_text.splitlines():
        if TOP_LEVEL_ROUTE_ITEM_PATTERN.match(line):
            if active:
                break
            active = True
            lines.append(line)
            continue
        if active:
            lines.append(line)
    return "\n".join(lines).strip()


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
                active_level = level
                continue
        if active_level is not None:
            lines.append(line)
    return "\n".join(lines)


def score_brief(task_root: Path, pass_threshold: float) -> dict[str, Any]:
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
        "route_claim_boundary": has_claim_boundary_anchor(claim_boundary_text(first_route_text), claim_boundaries),
        "evidence_traceability": bool(expected_ids) and expected_ids.issubset(found_ids),
        "risk_controls": has_any(brief_text, ["risk control", "failure mode", "known failure", "reversible patch", "pivot if invalid"]),
        "claim_boundary": has_claim_boundary_anchor(brief_text, claim_boundaries)
        if claim_boundaries
        else has_any(brief_text, ["claim restrictions"]),
        "round_policy": has_any(brief_text, ["round policy", "diagnose", "pivot", "same budget"]),
    }
    score = sum(1 for value in checks.values() if value) / len(checks)
    missing_checks = [name for name, passed in checks.items() if not passed]
    mandatory_missing_checks = [name for name in missing_checks if name in MANDATORY_CHECKS]
    first_route_checks = {name: checks[name] for name in FIRST_ROUTE_CONTRACT_CHECKS}
    first_route_missing_checks = [name for name, passed in first_route_checks.items() if not passed]
    first_route_mandatory_missing_checks = [name for name in first_route_missing_checks if name in MANDATORY_CHECKS]
    first_route_contract_complete = not first_route_missing_checks and not first_route_mandatory_missing_checks
    passed = score >= pass_threshold and not mandatory_missing_checks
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
            "evidence_ids": sorted(first_route_ids),
            "checks": first_route_checks,
            "missing_checks": first_route_missing_checks,
            "mandatory_missing_checks": first_route_mandatory_missing_checks,
        },
        "expected_evidence_ids": sorted(expected_ids),
        "required_route_evidence_ids": sorted(required_route_ids),
        "required_pivot_rules": pivot_rules,
        "required_claim_boundaries": claim_boundaries,
        "brief_evidence_ids": sorted(found_ids),
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_brief(args.task_root, args.pass_threshold)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
