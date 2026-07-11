#!/usr/bin/env python3
"""Compile a reviewed memo plus task context into an agent brief scaffold."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Sequence
from pathlib import Path

if __package__ in {None, ""}:
    from symbolic_route_action import (
        SYMBOLIC_TAG_ADAPTER_ID,
        compile_route_constraints,
    )
else:
    from scripts.symbolic_route_action import (
        SYMBOLIC_TAG_ADAPTER_ID,
        compile_route_constraints,
    )


POLICY_IR_CONTRACT_VERSION = "egab.policy_ir.v1"
POLICY_IR_V2_CONTRACT_VERSION = "egab.policy_ir.v2"
POLICY_IR_V3_CONTRACT_VERSION = "egab.policy_ir.v3"
EVIDENCE_ID_PATTERN = re.compile(r"\bE(?:\d[A-Za-z0-9_-]*|_[A-Za-z0-9_-]+)\b")
LM_ROUTE_FAMILY_TRIGGERS = [
    "language model",
    "large language model",
    "llm",
    "transformer",
    "gpt",
    "nanogpt",
    "val_bpb",
    " bpb",
]
NON_LM_TASK_MARKERS = [
    "non-lm",
    "non lm",
    "non-language-model",
    "non language model",
    "molecular property",
    "admet",
    "rdkit",
    "scikit-learn",
    "tabular",
    "protein binding",
    "binding affinity",
    "scaffold split",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def section(text: str, heading: str) -> str:
    lines: list[str] = []
    active = False
    target = heading.lower()
    for line in text.splitlines():
        if line.startswith("#"):
            current = line.lstrip("#").strip().lower()
            if active and current != target:
                break
            active = current == target
            continue
        if active:
            lines.append(line)
    return "\n".join(lines).strip()


def bullets(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+)$", line)
        if match:
            item = match.group(1).strip()
            if item and "<" not in item:
                out.append(item)
    return out


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"raw_text": path.read_text(encoding="utf-8", errors="replace")}
    return payload if isinstance(payload, dict) else {"raw_payload": payload}


def evidence_ids_from_registry(payload: object) -> list[str]:
    if isinstance(payload, dict):
        candidates = payload.get("evidence_cards") or payload.get("items") or payload.get("raw_payload") or []
    else:
        candidates = payload
    if not isinstance(candidates, list):
        return []
    ids: list[str] = []
    for item in candidates:
        if isinstance(item, dict):
            evidence_id = str(item.get("evidence_id") or "").strip()
            if evidence_id and evidence_id not in ids:
                ids.append(evidence_id)
    return ids


def render_list(items: list[str], fallback: str) -> list[str]:
    values = items or [fallback]
    return [f"- {item}" for item in values]


def evidence_ids(text: str) -> list[str]:
    return sorted(set(EVIDENCE_ID_PATTERN.findall(text)))


ROUTE_EVIDENCE_STOPWORDS = {
    "and",
    "before",
    "budget",
    "candidate",
    "candidates",
    "evidence",
    "first",
    "for",
    "from",
    "supports",
    "the",
    "under",
    "with",
}


def unique_values(items: list[str]) -> list[str]:
    values: list[str] = []
    for item in items:
        if item and item not in values:
            values.append(item)
    return values


def allowed_edit_surfaces(context: dict) -> list[str]:
    value = context.get("allowed_edits") if isinstance(context, dict) else None
    if isinstance(value, list):
        return unique_values([str(item).strip() for item in value if str(item).strip()])
    if isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
        return [value.strip()]
    return []


def forbidden_edit_surfaces(context: dict) -> list[str]:
    value = context.get("forbidden_edits") if isinstance(context, dict) else None
    if isinstance(value, list):
        return unique_values([str(item).strip() for item in value if str(item).strip()])
    if isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
        return [value.strip()]
    return []


def route_budget_guards(context: dict) -> list[str]:
    values: list[str] = []
    for key in ["budget", "resource_limits"]:
        value = context.get(key) if isinstance(context, dict) else None
        if isinstance(value, list):
            values.extend(str(item).strip() for item in value if str(item).strip())
        elif isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
            values.append(value.strip())
    return unique_values(values)


def route_metric_guards(context: dict) -> list[str]:
    values: list[str] = []
    for key in ["metric", "success_rule"]:
        value = context.get(key) if isinstance(context, dict) else None
        if isinstance(value, list):
            values.extend(str(item).strip() for item in value if str(item).strip())
        elif isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
            values.append(value.strip())
    return unique_values(values)


def route_context_fits(context: dict) -> list[str]:
    values: list[str] = []
    for key in ["benchmark", "task_regime"]:
        value = context.get(key) if isinstance(context, dict) else None
        if isinstance(value, list):
            values.extend(str(item).strip() for item in value if str(item).strip())
        elif isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
            values.append(value.strip())
    return unique_values(values)


def route_pivot_rules() -> list[str]:
    return ["If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope."]


def route_risk_controls(failures: list[str]) -> list[str]:
    if not failures:
        return []
    return [f"Use a small reversible patch and diagnose before scaling; {failures[0]}"]


def route_scope_guards() -> list[str]:
    return [
        "Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate."
    ]


def route_claim_boundaries(claim_boundary: list[str]) -> list[str]:
    return claim_boundary or ["Evidence supports route priority only, not endpoint superiority."]


def route_terms(text: str) -> set[str]:
    text_without_ids = EVIDENCE_ID_PATTERN.sub(" ", text)
    return {
        token
        for token in tokens_for(text_without_ids)
        if token not in ROUTE_EVIDENCE_STOPWORDS and len(token) >= 4
    }


def route_supporting_evidence_ids(route: str, route_evidence: list[str], fallback_evidence_ids: list[str]) -> list[str]:
    direct_ids = evidence_ids(route)
    if direct_ids:
        return direct_ids
    route_tokens = route_terms(route)
    matched_ids: list[str] = []
    for evidence_line in route_evidence:
        evidence_line_ids = evidence_ids(evidence_line)
        if not evidence_line_ids:
            continue
        if route_tokens and route_tokens & route_terms(evidence_line):
            matched_ids.extend(evidence_line_ids)
    if matched_ids:
        return unique_values(matched_ids)
    all_route_evidence_ids = [evidence_id for item in route_evidence for evidence_id in evidence_ids(item)]
    return unique_values(all_route_evidence_ids or fallback_evidence_ids)


def render_route_items(
    items: list[str],
    fallback: str,
    route_evidence: list[str],
    fallback_evidence_ids: list[str],
    edit_surfaces: list[str],
    forbidden_surfaces: list[str],
    budget_guards: list[str],
    metric_guards: list[str],
    context_fits: list[str],
    scope_guards: list[str],
    pivot_rules: list[str],
    risk_controls: list[str],
    claim_boundaries: list[str],
) -> list[str]:
    values = items or [fallback]
    lines: list[str] = []
    for item in values:
        lines.append(f"- {item}")
        if items:
            supporting_ids = route_supporting_evidence_ids(item, route_evidence, fallback_evidence_ids)
            if supporting_ids:
                lines.append(f"  - Supporting evidence IDs: {', '.join(supporting_ids)}")
            if edit_surfaces:
                lines.append(f"  - Allowed edit surface: {', '.join(edit_surfaces)}")
            if forbidden_surfaces:
                lines.append(f"  - Do not edit: {', '.join(forbidden_surfaces)}")
            if budget_guards:
                lines.append(f"  - Budget/resource guard: {'; '.join(budget_guards)}")
            if metric_guards:
                lines.append(f"  - Metric/success guard: {'; '.join(metric_guards)}")
            if context_fits:
                lines.append(f"  - Context fit: {'; '.join(context_fits)}")
            if scope_guards:
                lines.append(f"  - Scope guard: {scope_guards[0]}")
            if pivot_rules:
                lines.append(f"  - Pivot rule: {pivot_rules[0]}")
            if risk_controls:
                lines.append(f"  - Risk control: {risk_controls[0]}")
            if claim_boundaries:
                lines.append(f"  - Claim boundary: {claim_boundaries[0]}")
    return lines


def context_text(value: object) -> str:
    values: list[str] = []

    def collect(item: object) -> None:
        if isinstance(item, dict):
            for nested in item.values():
                collect(nested)
        elif isinstance(item, list):
            for nested in item:
                collect(nested)
        elif item is not None:
            values.append(str(item))

    collect(value)
    return " ".join(values).lower()


def tokens_for(value: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", value)]


def task_anchor_terms(task_objective: str, context: dict, memo: str, limit: int = 32) -> list[str]:
    text = " ".join([task_objective, context_text(context), memo]).lower()
    stopwords = {
        "and",
        "benchmark",
        "budget",
        "data",
        "edit",
        "edits",
        "evaluator",
        "fixed",
        "for",
        "from",
        "improve",
        "metric",
        "model",
        "route",
        "task",
        "test",
        "under",
        "with",
    }
    counts: dict[str, int] = {}
    for token in tokens_for(text):
        if token in stopwords or len(token) < 4:
            continue
        counts[token] = counts.get(token, 0) + 1
    return [term for term, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def route_taxonomy_metadata(task_objective: str, context: dict, memo: str) -> dict:
    basis = " ".join([task_objective, context_text(context), memo]).lower()
    explicit_non_lm = any(marker in basis for marker in NON_LM_TASK_MARKERS)
    lm_pack = (not explicit_non_lm) and any(trigger in basis for trigger in LM_ROUTE_FAMILY_TRIGGERS)
    return {
        "mode": "lm_static_pack" if lm_pack else "dynamic_task_derived",
        "lm_domain_pack_used": lm_pack,
        "task_anchor_terms": task_anchor_terms(task_objective, context, memo),
        "route_families": {"reviewed_memo_route": "Reviewed memo route"},
    }


def build_policy_ir(
    *,
    task_root: Path,
    memo_name: str,
    output_name: str,
    task_objective: str,
    context: dict,
    routes: list[str],
    route_evidence: list[str],
    fallback_evidence_ids: list[str],
    failures: list[str],
    claim_boundary: list[str],
    route_taxonomy: dict,
) -> dict:
    evidence_cards = [
        {
            "evidence_id": evidence_id,
            "source": "reviewed_memo",
            "evidence_type": "reviewed_route_evidence",
            "summary": item,
        }
        for item in route_evidence
        for evidence_id in (evidence_ids(item) or [f"MEMO_ROUTE_{route_evidence.index(item) + 1:03d}"])
    ]
    if not evidence_cards:
        evidence_cards = [
            {
                "evidence_id": evidence_id,
                "source": "evidence_registry",
                "evidence_type": "registry_fallback",
                "summary": "Referenced from evidence_registry.json because the reviewed memo did not cite explicit evidence IDs.",
            }
            for evidence_id in fallback_evidence_ids
        ]
    route_clusters = [
        {
            "rank": index,
            "family": "reviewed_memo_route",
            "label": f"Reviewed route candidate {index}",
            "route": route,
            "score": round(max(0.0, 100.0 - 10.0 * (index - 1)), 3),
            "supporting_evidence_ids": route_supporting_evidence_ids(route, route_evidence, fallback_evidence_ids),
            "evidence_count": len(route_supporting_evidence_ids(route, route_evidence, fallback_evidence_ids)),
        }
        for index, route in enumerate(routes, start=1)
    ]
    return {
        "contract_version": POLICY_IR_CONTRACT_VERSION,
        "source": "reviewed_memo",
        "task": task_objective,
        "task_context": context,
        "evidence_cards": evidence_cards,
        "route_clusters": route_clusters,
        "review_actions": {
            "reviewed_memo": memo_name,
            "review_surface": "reviewed_memo_v2",
            "task_context": "task_context.json" if (task_root / "task_context.json").is_file() else "",
        },
        "route_taxonomy": route_taxonomy,
        "pivot_rules": [
            "Start with the first reviewed route only if its assumptions match the task context and resource limits.",
            "If the preferred route is invalid, crashes, or loses under equal-budget validation, pivot to the next reviewed route candidate.",
            "If no reviewed route candidate is available, repair the memo or run explicitly exploratory execution.",
        ],
        "avoid_list": [
            "Do not change evaluator, data, seeds, metric parser, or budget unless explicitly allowed.",
            "Do not treat reviewed memo evidence as endpoint proof.",
            "Do not follow routes whose assumptions conflict with task_context.json.",
        ],
        "claim_boundaries": claim_boundary or ["Evidence supports route priority only, not endpoint superiority."],
        "abstention": {
            "no_strong_route_available": not bool(routes),
            "reason": "reviewed memo did not provide recommended route candidates" if not routes else "",
        },
        "known_failure_modes": failures,
        "generated_artifacts": {
            "agent_brief": output_name,
            "policy_ir": "policy_ir.json",
        },
    }


def grounded_items(items: list[str], accepted_ids: set[str]) -> list[tuple[str, list[str]]]:
    grounded: list[tuple[str, list[str]]] = []
    for item in items:
        ids = [value for value in evidence_ids(item) if value in accepted_ids]
        if ids:
            grounded.append((item, ids))
    return grounded


def require_grounded_rule(
    field: str,
    items: list[str],
    accepted_ids: set[str],
    keywords: Sequence[str] = (),
) -> tuple[str, list[str]]:
    candidates = grounded_items(items, accepted_ids)
    if keywords:
        candidates = [
            row for row in candidates if any(word in row[0].lower() for word in keywords)
        ]
    if not candidates:
        raise ValueError(f"missing grounded {field}")
    return candidates[0]


def guard_failure_action(text: str) -> str:
    lowered = text.lower()
    if "abstain" in lowered:
        return "abstain"
    if "retain" in lowered or "preserve" in lowered:
        return "retain_incumbent"
    if any(word in lowered for word in ["do not", "invalid", "absent", "reject"]):
        return "reject_candidate"
    return "require_exception"


def build_decision_protocol(
    *,
    routes: list[str],
    failure_modes: list[str],
    open_risks: list[str],
    metric_evidence: list[str],
    claim_boundaries: list[str],
    accepted_ids: set[str],
) -> tuple[dict, list[str]]:
    candidate_text, candidate_ids = require_grounded_rule(
        "candidate_rule", routes, accepted_ids
    )
    selection_text, selection_ids = require_grounded_rule(
        "selection_rule", metric_evidence, accepted_ids
    )
    incumbent_text, incumbent_ids = require_grounded_rule(
        "incumbent_rule", routes, accepted_ids, ("retain", "keep")
    )
    pivot_text, pivot_ids = require_grounded_rule(
        "pivot_rule", [*routes, *failure_modes], accepted_ids, ("pivot", "switch")
    )
    uncertainty_text, uncertainty_ids = require_grounded_rule(
        "uncertainty_rule", [*open_risks, *claim_boundaries], accepted_ids
    )
    avoid_items = [
        item
        for item in [*routes, *failure_modes, *claim_boundaries]
        if "do not" in item.lower() or "avoid" in item.lower()
    ]
    guard_sources = unique_values([*failure_modes, *avoid_items])
    grounded_guards = grounded_items(guard_sources, accepted_ids)
    if not grounded_guards:
        raise ValueError("missing grounded ordered_guards")
    protocol = {
        "candidate_rule": {
            "rule_id": "candidate-001",
            "instruction": f"Candidate rule grounded in reviewed evidence: {candidate_text}",
            "evidence_ids": candidate_ids,
        },
        "ordered_guards": [
            {
                "rule_id": f"guard-{index:03d}",
                "check": f"Guard check grounded in reviewed evidence: {text}",
                "on_fail": guard_failure_action(text),
                "evidence_ids": ids,
            }
            for index, (text, ids) in enumerate(grounded_guards, start=1)
        ],
        "selection_rule": {
            "rule_id": "select-001",
            "instruction": f"Selection rule grounded in reviewed evidence: {selection_text}",
            "evidence_ids": selection_ids,
        },
        "incumbent_rule": {
            "rule_id": "retain-001",
            "instruction": f"Incumbent rule grounded in reviewed evidence: {incumbent_text}",
            "evidence_ids": incumbent_ids,
        },
        "pivot_rule": {
            "rule_id": "pivot-001",
            "instruction": f"Pivot rule grounded in reviewed evidence: {pivot_text}",
            "evidence_ids": pivot_ids,
        },
        "uncertainty_rule": {
            "rule_id": "uncertain-001",
            "instruction": f"Uncertainty rule grounded in reviewed evidence: {uncertainty_text}",
            "evidence_ids": uncertainty_ids,
        },
    }
    grounded_avoid = [
        text for text, _ in grounded_items(unique_values(avoid_items), accepted_ids)
    ]
    return protocol, grounded_avoid


def render_decision_protocol(protocol: dict) -> list[str]:
    rows = ["## Decision Protocol", ""]
    ordered = [
        ("Candidate", protocol["candidate_rule"]),
        *[("Guard", guard) for guard in protocol["ordered_guards"]],
        ("Selection", protocol["selection_rule"]),
        ("Incumbent", protocol["incumbent_rule"]),
        ("Pivot", protocol["pivot_rule"]),
        ("Uncertainty", protocol["uncertainty_rule"]),
    ]
    for label, rule in ordered:
        text_key = "check" if label == "Guard" else "instruction"
        rows.append(f"- **{label} `{rule['rule_id']}`:** {rule[text_key]}")
        rows.append(f"  - Evidence IDs: {', '.join(rule['evidence_ids'])}")
        if label == "Guard":
            rows.append(f"  - On fail: `{rule['on_fail']}`")
    return [*rows, ""]


def render_v2_routes(
    routes: list[dict],
    protocol: dict,
    edit_surfaces: list[str],
    forbidden_surfaces: list[str],
) -> list[str]:
    rule_refs: dict[str, str] = {}
    for rule in [
        protocol["candidate_rule"],
        *protocol["ordered_guards"],
        protocol["selection_rule"],
        protocol["incumbent_rule"],
        protocol["pivot_rule"],
        protocol["uncertainty_rule"],
    ]:
        text = str(rule.get("instruction") or rule.get("check"))
        rule_refs[text] = str(rule["rule_id"])
    lines: list[str] = []
    for route in routes:
        route_text = str(route.get("route", ""))
        route_id = str(route["route_id"])
        if route_text in rule_refs:
            lines.append(f"- `{route_id}`: Control statement declared in the Decision Protocol.")
        else:
            lines.append(f"- `{route_id}`: {route_text}")
        lines.append(
            f"  - Supporting evidence IDs: {', '.join(route['supporting_evidence_ids'])}"
        )
        if edit_surfaces:
            lines.append(f"  - Allowed edit surface: {', '.join(edit_surfaces)}")
        if forbidden_surfaces:
            lines.append(f"  - Do not edit: {', '.join(forbidden_surfaces)}")
    return lines


def build_policy_ir_v2(
    *,
    base_policy: dict,
    protocol: dict,
    grounded_avoid: list[str],
    accepted_ids: list[str],
) -> dict:
    policy = dict(base_policy)
    policy["contract_version"] = POLICY_IR_V2_CONTRACT_VERSION
    policy["route_clusters"] = [
        {**route, "route_id": f"route-{index:03d}"}
        for index, route in enumerate(base_policy["route_clusters"], start=1)
    ]
    policy["decision_protocol"] = protocol
    policy["avoid_list"] = grounded_avoid
    existing_ids = {
        card.get("evidence_id")
        for card in policy["evidence_cards"]
        if isinstance(card, dict)
    }
    policy["evidence_cards"] = [
        *policy["evidence_cards"],
        *[
            {
                "evidence_id": evidence_id,
                "source": "evidence_registry",
                "evidence_type": "accepted_registry_evidence",
                "summary": "Accepted evidence referenced by the reviewed decision protocol.",
            }
            for evidence_id in accepted_ids
            if evidence_id not in existing_ids
        ],
    ]
    policy["pivot_rules"] = [protocol["pivot_rule"]["instruction"]]
    return policy


def build_policy_ir_v3(*, policy_v2: dict, protocol: dict) -> dict:
    policy = dict(policy_v2)
    policy["contract_version"] = POLICY_IR_V3_CONTRACT_VERSION
    control_texts = {
        str(rule.get("instruction") or rule.get("check"))
        for rule in [
            protocol["candidate_rule"],
            *protocol["ordered_guards"],
            protocol["selection_rule"],
            protocol["incumbent_rule"],
            protocol["pivot_rule"],
            protocol["uncertainty_rule"],
        ]
    }
    routes: list[dict] = []
    for source in policy_v2["route_clusters"]:
        route = dict(source)
        route_text = str(route.get("route", ""))
        is_control = any(route_text and route_text in text for text in control_texts)
        constraints = None if is_control else compile_route_constraints(route)
        if constraints is not None:
            route["action_constraints"] = constraints
        routes.append(route)
    if not any("action_constraints" in route for route in routes):
        raise ValueError("v3 policy has no selectable route")
    policy["route_clusters"] = routes
    return policy


def render_v3_routes(
    routes: list[dict],
    protocol: dict,
    edit_surfaces: list[str],
    forbidden_surfaces: list[str],
) -> list[str]:
    lines = render_v2_routes(routes, protocol, edit_surfaces, forbidden_surfaces)
    expanded: list[str] = []
    route_index = 0
    for line in lines:
        expanded.append(line)
        if line.startswith("- `"):
            constraints = routes[route_index]["action_constraints"]
            expanded.append(
                "  - Required action tags: "
                + ", ".join(
                    [
                        *constraints["require_any"],
                        *constraints["require_all"],
                    ]
                )
            )
            if constraints["exception_required_for_any"]:
                expanded.append(
                    "  - Exception required for: "
                    + ", ".join(constraints["exception_required_for_any"])
                )
            route_index += 1
    return expanded


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile reviewed memo and task context into agent_brief.md.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--memo", default="reviewed_memo_v2.md")
    parser.add_argument("--output", default="agent_brief.md")
    parser.add_argument("--policy-version", choices=["v1", "v2", "v3"], default="v1")
    parser.add_argument(
        "--route-action-adapter", choices=[SYMBOLIC_TAG_ADAPTER_ID]
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if args.policy_version == "v3" and args.route_action_adapter is None:
        parser.error("v3 requires --route-action-adapter")
    if args.policy_version != "v3" and args.route_action_adapter is not None:
        parser.error("--route-action-adapter requires --policy-version v3")

    task_root = args.task_root.expanduser().resolve()
    memo = read(task_root / args.memo)
    context = load_json(task_root / "task_context.json")
    registry = load_json(task_root / "evidence_registry.json")
    if not memo.strip():
        raise SystemExit(f"Missing or empty reviewed memo: {task_root / args.memo}")

    routes = bullets(section(memo, "Recommended route candidates"))
    route_evidence = bullets(section(memo, "Route evidence"))
    failure_modes = bullets(section(memo, "Failure-mode evidence"))
    open_risks = bullets(section(memo, "Open risks and uncertainties"))
    failures = failure_modes + open_risks
    metric = bullets(section(memo, "Metric evidence"))
    baseline = bullets(section(memo, "Baseline evidence"))
    claim_boundary = bullets(section(memo, "Claim-boundary evidence"))
    memo_evidence_ids = evidence_ids(memo) or evidence_ids_from_registry(registry)
    accepted_registry_ids = evidence_ids_from_registry(registry)

    task_objective = context.get("task_objective") or "Not specified in task_context.json; follow the reviewed memo objective."
    task_context_map = {
        "benchmark": context.get("benchmark") or "Not specified; preserve the local benchmark contract.",
        "metric": context.get("metric") or "Not specified; use the reviewed memo metric evidence.",
        "budget": context.get("budget") or "Not specified; preserve the downstream budget contract.",
        "task_regime": context.get("task_regime") or "Not specified; infer only from reviewed task context.",
        "allowed_edits": context.get("allowed_edits") or "Not specified; modify only explicitly allowed downstream surfaces.",
        "forbidden_edits": context.get("forbidden_edits") or "Not specified; do not change evaluator, data, seeds, or budget unless explicitly allowed.",
        "resource_limits": context.get("resource_limits") or "Not specified; use small reversible probes for resource-sensitive changes.",
        "success_rule": context.get("success_rule") or "Not specified; endpoint claims require comparable downstream runs.",
    }
    edit_surfaces = allowed_edit_surfaces(context)
    forbidden_surfaces = forbidden_edit_surfaces(context)
    budget_guards = route_budget_guards(context)
    metric_guards = route_metric_guards(context)
    context_fits = route_context_fits(context)
    scope_guards = route_scope_guards()
    pivot_rules = route_pivot_rules()
    risk_controls = route_risk_controls(failures)
    claim_boundaries = route_claim_boundaries(claim_boundary)

    base_policy = build_policy_ir(
        task_root=task_root,
        memo_name=args.memo,
        output_name=args.output,
        task_objective=str(task_objective),
        context=context,
        routes=routes,
        route_evidence=route_evidence,
        fallback_evidence_ids=memo_evidence_ids,
        failures=failures,
        claim_boundary=claim_boundary,
        route_taxonomy=route_taxonomy_metadata(str(task_objective), context, memo),
    )

    if args.policy_version in {"v2", "v3"}:
        if not accepted_registry_ids:
            raise ValueError("missing accepted evidence registry")
        protocol, grounded_avoid = build_decision_protocol(
            routes=routes,
            failure_modes=failure_modes,
            open_risks=open_risks,
            metric_evidence=metric,
            claim_boundaries=claim_boundary,
            accepted_ids=set(accepted_registry_ids),
        )
        policy_ir = build_policy_ir_v2(
            base_policy=base_policy,
            protocol=protocol,
            grounded_avoid=grounded_avoid,
            accepted_ids=accepted_registry_ids,
        )
        if args.policy_version == "v3":
            policy_ir = build_policy_ir_v3(policy_v2=policy_ir, protocol=protocol)
        route_clusters = policy_ir["route_clusters"]
        displayed_routes = (
            [route for route in route_clusters if "action_constraints" in route]
            if args.policy_version == "v3"
            else route_clusters
        )
        route_renderer = (
            render_v3_routes if args.policy_version == "v3" else render_v2_routes
        )
        rendered_protocol_text = {
            str(rule.get("instruction") or rule.get("check"))
            for rule in [
                protocol["candidate_rule"],
                *protocol["ordered_guards"],
                protocol["selection_rule"],
                protocol["incumbent_rule"],
                protocol["pivot_rule"],
                protocol["uncertainty_rule"],
            ]
        }
        remaining_claim_boundaries = [
            item
            for item in claim_boundary
            if not any(item in instruction for instruction in rendered_protocol_text)
        ]
        lines = [
            "# Agent Brief",
            "",
            "This brief is compiled from reviewed evidence and task context.",
            "Machine-readable route policy: `policy_ir.json`.",
            "",
            *render_decision_protocol(protocol),
            "## Task objective",
            "",
            f"- {task_objective}",
            "",
            "## Task context",
            "",
        ]
        for key in ["benchmark", "metric", "budget", "task_regime", "allowed_edits", "forbidden_edits", "resource_limits", "success_rule"]:
            value = task_context_map.get(key)
            rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else str(value)
            lines.append(f"- `{key}`: {rendered}")
        lines.extend(
            [
                "",
                "## Preferred route",
                "",
                *route_renderer(displayed_routes[:1], protocol, edit_surfaces, forbidden_surfaces),
                "",
                "## Evidence-to-context fit",
                "",
                f"- Evidence IDs: {', '.join(accepted_registry_ids)}",
                *render_list(route_evidence[:6], "No route evidence summarized."),
                "",
                "## Allowed alternatives",
                "",
                *route_renderer(displayed_routes[1:4], protocol, edit_surfaces, forbidden_surfaces),
                "",
                "## Metric and baseline contract",
                "",
                "- Apply the selection rule declared in the Decision Protocol.",
                *render_list(baseline[:6], "Preserve the task-context baseline contract."),
                "",
                "## Known failure modes and risk controls",
                "",
                "- Apply the ordered guards declared in the Decision Protocol.",
                "",
                "## Claim restrictions",
                "",
                *render_list(
                    remaining_claim_boundaries[:6],
                    "Apply the claim boundary declared in the Decision Protocol.",
                ),
            ]
        )
    else:
        policy_ir = base_policy

        lines = [
        "# Agent Brief",
        "",
        "This brief is compiled from the reviewed memo and task context. It is an execution guide, not a literature survey.",
        "Machine-readable route policy: `policy_ir.json`.",
        "",
        "## Task objective",
        "",
        f"- {task_objective}",
        "",
        "## Task context",
        "",
        ]
        for key in ["benchmark", "metric", "budget", "task_regime", "allowed_edits", "forbidden_edits", "resource_limits", "success_rule"]:
            value = task_context_map.get(key)
            rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else str(value)
            lines.append(f"- `{key}`: {rendered}")
        lines.extend(
        [
            "",
            "## Preferred route",
            "",
            *render_route_items(
                routes[:1],
                "No single preferred route is supported; use exploratory execution or repair the memo.",
                route_evidence,
                memo_evidence_ids,
                edit_surfaces,
                forbidden_surfaces,
                budget_guards,
                metric_guards,
                context_fits,
                scope_guards,
                pivot_rules,
                risk_controls,
                claim_boundaries,
            ),
            "",
            "## Evidence-to-context fit",
            "",
            f"- Evidence IDs: {', '.join(memo_evidence_ids) if memo_evidence_ids else 'none explicitly cited in reviewed memo.'}",
            *render_list(route_evidence[:6], "No route evidence summarized."),
            "",
            "## Allowed alternatives",
            "",
            *render_route_items(
                routes[1:4],
                "No reviewed alternatives supplied.",
                route_evidence,
                memo_evidence_ids,
                edit_surfaces,
                forbidden_surfaces,
                budget_guards,
                metric_guards,
                context_fits,
                scope_guards,
                pivot_rules,
                risk_controls,
                claim_boundaries,
            ),
            "",
            "## Metric and baseline contract",
            "",
            *render_list((metric + baseline)[:8], "Use task-context metric and baseline; do not change comparability contract."),
            "",
            "## Known failure modes and risk controls",
            "",
            *render_list(failures[:8], "No reviewed failure modes supplied; use small reversible probes."),
            "",
            "## Claim restrictions",
            "",
            f"- Evidence IDs: {', '.join(memo_evidence_ids) if memo_evidence_ids else 'none explicitly cited in reviewed memo.'}",
            *render_list(claim_boundary[:6], "Evidence supports route priority only, not endpoint superiority."),
            "",
            "## Round policy",
            "",
            "- Start with the preferred route only if its assumptions match the task context and resource limits.",
            "- Use the smallest reversible patch that tests one mechanism.",
            "- If a candidate fails, diagnose whether to refine, repair, pivot, or abandon the route.",
            "- Do not treat searched evidence or reviewed memo text as endpoint proof; endpoint claims require comparable downstream runs.",
        ]
        )
    output = task_root / args.output
    if output.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {output}; use --overwrite")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output}")
    print(f"Wrote: {task_root / 'policy_ir.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
