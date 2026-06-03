#!/usr/bin/env python3
"""Compile a reviewed memo plus task context into an agent brief scaffold."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


POLICY_IR_CONTRACT_VERSION = "egab.policy_ir.v1"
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile reviewed memo and task context into agent_brief.md.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--memo", default="reviewed_memo_v2.md")
    parser.add_argument("--output", default="agent_brief.md")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root.expanduser().resolve()
    memo = read(task_root / args.memo)
    context = load_json(task_root / "task_context.json")
    registry = load_json(task_root / "evidence_registry.json")
    if not memo.strip():
        raise SystemExit(f"Missing or empty reviewed memo: {task_root / args.memo}")

    routes = bullets(section(memo, "Recommended route candidates"))
    route_evidence = bullets(section(memo, "Route evidence"))
    failures = bullets(section(memo, "Failure-mode evidence")) + bullets(section(memo, "Open risks and uncertainties"))
    metric = bullets(section(memo, "Metric evidence"))
    baseline = bullets(section(memo, "Baseline evidence"))
    claim_boundary = bullets(section(memo, "Claim-boundary evidence"))
    memo_evidence_ids = evidence_ids(memo) or evidence_ids_from_registry(registry)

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
    policy_ir = build_policy_ir(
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
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output}")
    print(f"Wrote: {task_root / 'policy_ir.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
