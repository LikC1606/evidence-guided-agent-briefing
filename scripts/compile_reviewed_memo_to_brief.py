#!/usr/bin/env python3
"""Compile a reviewed memo plus task context into an agent brief scaffold."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


POLICY_IR_CONTRACT_VERSION = "egab.policy_ir.v1"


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


def render_list(items: list[str], fallback: str) -> list[str]:
    values = items or [fallback]
    return [f"- {item}" for item in values]


def build_policy_ir(
    *,
    task_root: Path,
    memo_name: str,
    output_name: str,
    task_objective: str,
    context: dict,
    routes: list[str],
    route_evidence: list[str],
    failures: list[str],
    claim_boundary: list[str],
) -> dict:
    route_clusters = [
        {
            "rank": index,
            "family": "reviewed_memo_route",
            "label": f"Reviewed route candidate {index}",
            "route": route,
            "score": round(max(0.0, 100.0 - 10.0 * (index - 1)), 3),
            "supporting_evidence_ids": sorted(set(re.findall(r"\bE\d+\b", route + " " + " ".join(route_evidence)))),
            "evidence_count": len(sorted(set(re.findall(r"\bE\d+\b", route + " " + " ".join(route_evidence))))),
        }
        for index, route in enumerate(routes, start=1)
    ]
    return {
        "contract_version": POLICY_IR_CONTRACT_VERSION,
        "source": "reviewed_memo",
        "task": task_objective,
        "task_context": context,
        "evidence_cards": [
            {
                "evidence_id": evidence_id,
                "source": "reviewed_memo",
                "evidence_type": "reviewed_route_evidence",
                "summary": item,
            }
            for item in route_evidence
            for evidence_id in (sorted(set(re.findall(r"\bE\d+\b", item))) or [f"MEMO_ROUTE_{route_evidence.index(item) + 1:03d}"])
        ],
        "route_clusters": route_clusters,
        "review_actions": {
            "reviewed_memo": memo_name,
            "review_surface": "reviewed_memo_v2",
            "task_context": "task_context.json" if (task_root / "task_context.json").is_file() else "",
        },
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
    if not memo.strip():
        raise SystemExit(f"Missing or empty reviewed memo: {task_root / args.memo}")

    routes = bullets(section(memo, "Recommended route candidates"))
    route_evidence = bullets(section(memo, "Route evidence"))
    failures = bullets(section(memo, "Failure-mode evidence")) + bullets(section(memo, "Open risks and uncertainties"))
    metric = bullets(section(memo, "Metric evidence"))
    baseline = bullets(section(memo, "Baseline evidence"))
    claim_boundary = bullets(section(memo, "Claim-boundary evidence"))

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
            *render_list(routes[:1], "No single preferred route is supported; use exploratory execution or repair the memo."),
            "",
            "## Evidence-to-context fit",
            "",
            *render_list(route_evidence[:6], "No route evidence summarized."),
            "",
            "## Allowed alternatives",
            "",
            *render_list(routes[1:4], "No reviewed alternatives supplied."),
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
        failures=failures,
        claim_boundary=claim_boundary,
    )
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output}")
    print(f"Wrote: {task_root / 'policy_ir.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
