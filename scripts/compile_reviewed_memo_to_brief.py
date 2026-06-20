#!/usr/bin/env python3
"""Compile a reviewed memo plus task context into an agent brief scaffold."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from scripts.task_execution_contract import build_task_execution_contract, render_task_execution_contract_appendix
except ModuleNotFoundError:
    from task_execution_contract import build_task_execution_contract, render_task_execution_contract_appendix


POLICY_IR_CONTRACT_VERSION = "egab.policy_ir.v1"
EVIDENCE_MECHANISM_CARD_VERSION = "egab.evidence_mechanism_card.v1"
ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION = "egab.route_evidence_mechanism_binding.v1"
ROUTE_EXECUTION_CONTRACT_VERSION = "egab.route_execution_contract.v1"
AGENT_BRIEF_AUDIT_NAME = "agent_brief_audit.md"
EVIDENCE_ID_PATTERN = re.compile(r"\bE(?:\d[A-Za-z0-9_-]*|_[A-Za-z0-9_-]+)\b")
TASK_PROFILE_CONTRACT_VERSION = "egab.task_profile.v1"
DIAGNOSTIC_PRIOR_CONTRACT_VERSION = "egab.diagnostic_prior.v1"
METRIC_PRIORITY_POLICY_VERSION = "egab.metric_priority_policy.v1"
TRAJECTORY_CONTROL_VERSION = "egab.trajectory_control.v1"
CORE_CONTEXT_FIELDS = [
    "benchmark",
    "metric",
    "budget",
    "allowed_edits",
    "forbidden_edits",
    "success_rule",
]
OUTPUT_CONTRACT_KEYS = [
    "output_contract",
    "output_format",
    "required_outputs",
    "submission_format",
    "prediction_schema",
    "artifact_contract",
]
DATA_SPLIT_KEYS = [
    "split",
    "splits",
    "train_split",
    "validation_split",
    "dev_split",
    "test_split",
    "subpopulations",
    "groups",
]
RESOURCE_KEYS = [
    "resource_limits",
    "compute",
    "gpu",
    "memory",
    "resource_prior_sources",
    "external_resources",
]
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


def reviewed_evidence_type(text: str) -> str:
    lowered = text.lower()
    if any(term in lowered for term in ["contradict", "contrary", "opposes", "negative result"]):
        return "contradiction"
    if any(term in lowered for term in ["failure", "instability", "oom", "risk", "limitation", "warn"]):
        return "limitation"
    if any(term in lowered for term in ["implementation", "github", "code", "patch", "feasibility", "official docs"]):
        return "implementation"
    return "support"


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

MECHANISM_PATTERNS = {
    "prompt_reasoning_strategy": ["prompt", "few-shot", "instruction", "reasoning", "chain", "verifier", "calibration"],
    "output_parsing_validation": ["parser", "parse", "output", "format", "validator", "schema", "json"],
    "data_or_input_transformation": ["augmentation", "preprocess", "normalization", "cleaning", "featurizer", "feature"],
    "feature_representation": ["embedding", "representation", "fingerprint", "feature"],
    "model_structure_or_head": ["architecture", "attention", "head", "transformer", "graph neural", "gnn", "message passing"],
    "optimizer_or_schedule": ["optimizer", "schedule", "learning rate", "warmup", "warmdown", "weight decay"],
    "batch_or_resource_allocation": ["batch", "microbatch", "gradient accumulation", "resource", "gpu", "memory"],
    "algorithm_or_heuristic": ["algorithm", "heuristic", "solver", "search", "greedy", "planning", "policy"],
    "implementation_surface": ["implementation", "github", "api", "backend", "script", "code", "repository"],
}

MODEL_BACKED_TERMS = [
    "abduct",
    "agent reasoning",
    "api",
    "chain",
    "counterfactual",
    "few-shot",
    "gpt",
    "language model",
    "llm",
    "model call",
    "prompt",
    "reasoning",
    "verifier",
]
TRAINING_TERMS = [
    "fine-tune",
    "finetune",
    "gradient",
    "lora",
    "train",
    "training",
    "weight update",
]
RETRIEVAL_TERMS = [
    "crawl",
    "database",
    "download",
    "index",
    "knowledge base",
    "retrieval",
    "scrape",
    "search",
]
PROGRAMMATIC_TERMS = [
    "json",
    "parse",
    "parser",
    "schema",
    "validator",
]
EXTERNAL_SOLVER_TERMS = [
    "compiler",
    "engine",
    "optimizer",
    "solver",
]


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
        return [
            "Use a small reversible patch and diagnose output contract, metric baseline, and required artifacts before scaling."
        ]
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


def mechanism_evidence_for_route(route: str, route_evidence: list[str], context: dict) -> list[dict[str, object]]:
    basis_parts = [route, context_text(context), *route_evidence]
    basis = " ".join(basis_parts).lower()
    rows: list[dict[str, object]] = []
    for mechanism, patterns in MECHANISM_PATTERNS.items():
        hits = [pattern for pattern in patterns if pattern in basis]
        if not hits:
            continue
        rows.append(
            {
                "mechanism": mechanism,
                "support_level": "reviewed_memo_and_task_context",
                "evidence": hits[:6],
            }
        )
    if rows:
        return rows
    return [
        {
            "mechanism": "task_specific_mechanism",
            "support_level": "needs_review",
            "evidence": ["No transferable mechanism terms were explicit in the reviewed route and task context."],
        }
    ]


def mechanism_names(rows: list[dict[str, object]]) -> list[str]:
    names = [str(row.get("mechanism") or "").strip() for row in rows if str(row.get("mechanism") or "").strip()]
    return unique_values(names)


def evidence_mechanism_rows(summary: str, context: dict) -> list[dict[str, object]]:
    rows = mechanism_evidence_for_route(summary, [summary], context)
    return rows


def evidence_metric_hypothesis(card: dict[str, object], mechanisms: list[str], context: dict) -> str:
    metric = context.get("metric") if isinstance(context, dict) else ""
    metric_text = str(metric or "the declared benchmark metric").strip().rstrip(".")
    mechanism_text = ", ".join(mechanisms) if mechanisms else "task_specific_mechanism"
    return f"Test whether {mechanism_text} changes {metric_text} under the reviewed task contract."


def evidence_applicability_conditions(context: dict) -> list[str]:
    conditions: list[str] = []
    if isinstance(context, dict):
        for key, label in [
            ("benchmark", "Benchmark"),
            ("metric", "Metric"),
            ("budget", "Budget"),
            ("allowed_edits", "Allowed edits"),
        ]:
            value = context.get(key)
            if isinstance(value, list) and value:
                conditions.append(f"{label}: {', '.join(str(item) for item in value)}")
            elif isinstance(value, str) and value.strip():
                conditions.append(f"{label}: {value.strip()}")
    return conditions or ["Apply only after verifying task, metric, budget, and allowed edit surface."]


def evidence_failure_conditions(mechanisms: list[str]) -> list[str]:
    failures: list[str] = []
    if "task_specific_mechanism" in mechanisms:
        failures.append("Only task-specific reviewed-memo overlap was found; require stronger evidence or manual review before route promotion.")
    failures.append("Pivot if equal-budget benchmark feedback is invalid, neutral, or negative for this mechanism.")
    return failures


def build_evidence_mechanism_cards(evidence_cards: list[dict[str, object]], context: dict) -> list[dict[str, object]]:
    cards: list[dict[str, object]] = []
    for card in evidence_cards:
        summary = str(card.get("summary") or card.get("title") or card.get("evidence_id") or "")
        mechanism_rows = evidence_mechanism_rows(summary, context)
        mechanisms = mechanism_names(mechanism_rows)
        cards.append(
            {
                "contract_version": EVIDENCE_MECHANISM_CARD_VERSION,
                "evidence_id": card.get("evidence_id", ""),
                "title": card.get("title", str(card.get("evidence_id") or "")),
                "source": card.get("source", "reviewed_memo"),
                "evidence_type": card.get("evidence_type", "support"),
                "source_kind": "reviewed_memo",
                "route_families": ["reviewed_memo_route"],
                "mechanisms": mechanisms,
                "mechanism_evidence": mechanism_rows,
                "applicability_conditions": evidence_applicability_conditions(context),
                "metric_hypothesis": evidence_metric_hypothesis(card, mechanisms, context),
                "edit_surface_hint": ", ".join(allowed_edit_surfaces(context)) or "the explicitly allowed local edit surface",
                "failure_conditions": evidence_failure_conditions(mechanisms),
                "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
            }
        )
    return cards


def evidence_cards_from_memo(route_evidence: list[str], fallback_evidence_ids: list[str]) -> list[dict[str, object]]:
    evidence_cards = [
        {
            "evidence_id": evidence_id,
            "source": "reviewed_memo",
            "evidence_type": reviewed_evidence_type(item),
            "summary": item,
        }
        for item in route_evidence
        for evidence_id in (evidence_ids(item) or [f"MEMO_ROUTE_{route_evidence.index(item) + 1:03d}"])
    ]
    if evidence_cards:
        return evidence_cards
    return [
        {
            "evidence_id": evidence_id,
            "source": "evidence_registry",
            "evidence_type": "support",
            "summary": "Referenced from evidence_registry.json because the reviewed memo did not cite explicit evidence IDs.",
        }
        for evidence_id in fallback_evidence_ids
    ]


def compact_text(value: object, limit: int = 150) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rstrip()
    for separator in [". ", "; ", ", ", " "]:
        index = cut.rfind(separator)
        if index >= max(24, limit // 2):
            cut = cut[: index + (1 if separator in {". ", "; ", ", "} else 0)].rstrip()
            break
    return cut.rstrip(" ,;:") + "..."


def render_evidence_mechanism_card_summary(cards: list[dict[str, object]], limit: int = 8) -> list[str]:
    if not cards:
        return []
    lines = [
        "",
        "## Evidence mechanism cards",
        "",
        "- Use these cards to translate evidence into candidate mechanisms; they are route-fit priors, not endpoint claims.",
    ]
    for card in cards[:limit]:
        evidence_id = str(card.get("evidence_id") or "unknown")
        mechanisms = ", ".join(str(item) for item in card.get("mechanisms", []) if str(item).strip()) or "task_specific_mechanism"
        route_families = ", ".join(str(item) for item in card.get("route_families", []) if str(item).strip()) or "unclassified"
        metric_hypothesis = compact_text(card.get("metric_hypothesis"), 150)
        failure_conditions = card.get("failure_conditions") if isinstance(card.get("failure_conditions"), list) else []
        failure = compact_text(failure_conditions[0] if failure_conditions else "", 140)
        lines.append(f"- {evidence_id}: mechanisms={mechanisms}; route_families={route_families}.")
        if metric_hypothesis:
            lines.append(f"  - Metric hypothesis: {metric_hypothesis}")
        if failure:
            lines.append(f"  - Failure condition: {failure}")
    if len(cards) > limit:
        lines.append(f"- {len(cards) - limit} additional mechanism card(s) are available in `policy_ir.json` and `evidence_mechanism_cards.json`.")
    return lines


def render_route_evidence_mechanism_binding_summary(bindings: list[dict[str, object]], limit: int = 4, links_per_route: int = 3) -> list[str]:
    if not bindings:
        return []
    lines = [
        "",
        "## Route-evidence mechanism bindings",
        "",
        "- Use these bindings to audit why a route is prioritized; they explain route-fit priors, not endpoint superiority.",
    ]
    for binding in bindings[:limit]:
        route_id = str(binding.get("route_id") or binding.get("family") or "unknown_route")
        rank = binding.get("rank")
        label = str(binding.get("label") or binding.get("family") or route_id)
        status = str(binding.get("status") or "unknown")
        evidence_ids = ", ".join(str(item) for item in binding.get("supporting_evidence_ids", []) if str(item).strip()) or "none"
        route_mechanisms = ", ".join(str(item) for item in binding.get("route_mechanisms", []) if str(item).strip()) or "none"
        linked_mechanisms = ", ".join(str(item) for item in binding.get("linked_mechanisms", []) if str(item).strip()) or "none"
        rank_text = f"rank={rank}, " if rank not in (None, "") else ""
        lines.append(
            f"- {route_id}: {rank_text}{label}; status={status}; supporting_evidence_ids={evidence_ids}; "
            f"route_mechanisms={route_mechanisms}; linked_mechanisms={linked_mechanisms}."
        )
        evidence_links = binding.get("evidence_links") if isinstance(binding.get("evidence_links"), list) else []
        for link in evidence_links[:links_per_route]:
            if not isinstance(link, dict):
                continue
            evidence_id = str(link.get("evidence_id") or "unknown_evidence")
            link_status = str(link.get("status") or "unknown")
            matched = ", ".join(str(item) for item in link.get("matched_route_mechanisms", []) if str(item).strip()) or "none"
            failure_conditions = link.get("failure_conditions") if isinstance(link.get("failure_conditions"), list) else []
            failure = compact_text(failure_conditions[0] if failure_conditions else "", 120)
            link_line = f"  - {evidence_id}: status={link_status}; matched_mechanisms={matched}."
            if failure:
                link_line += f" First failure condition: {failure}"
            lines.append(link_line)
        if len(evidence_links) > links_per_route:
            lines.append(f"  - {len(evidence_links) - links_per_route} additional evidence link(s) are available in `route_evidence_mechanism_bindings.json`.")
    if len(bindings) > limit:
        lines.append(f"- {len(bindings) - limit} additional route binding(s) are available in `policy_ir.json` and `route_evidence_mechanism_bindings.json`.")
    return lines


def render_startup_route_binding_summary(bindings: list[dict[str, object]], audit_name: str = AGENT_BRIEF_AUDIT_NAME) -> list[str]:
    if not bindings:
        return []
    binding = bindings[0]
    route_id = str(binding.get("route_id") or binding.get("family") or "primary_route")
    label = str(binding.get("label") or binding.get("family") or route_id)
    evidence_ids = ", ".join(str(item) for item in binding.get("supporting_evidence_ids", []) if str(item).strip()) or "none"
    mechanisms = ", ".join(str(item) for item in binding.get("linked_mechanisms", []) if str(item).strip())
    if not mechanisms:
        mechanisms = ", ".join(str(item) for item in binding.get("route_mechanisms", []) if str(item).strip()) or "none"
    return [
        "",
        "## Route-evidence mechanism bindings",
        "",
        f"- Primary binding: {route_id}; {label}; supporting_evidence_ids={evidence_ids}; linked_mechanisms={mechanisms}.",
        f"- Detailed mechanism cards and evidence-link audit are in `{audit_name}`, `policy_ir.json`, and `route_evidence_mechanism_bindings.json`.",
    ]


def render_agent_brief_audit(
    *,
    task_objective: str,
    memo_name: str,
    route_evidence: list[str],
    metric: list[str],
    baseline: list[str],
    failures: list[str],
    claim_boundary: list[str],
    evidence_mechanism_cards: list[dict[str, object]],
    route_evidence_mechanism_bindings: list[dict[str, object]],
) -> str:
    lines = [
        "# Agent Brief Audit Appendix",
        "",
        f"Task: {task_objective}",
        f"Reviewed memo: `{memo_name}`",
        "",
        "This appendix preserves reviewed memo evidence and mechanism audit details. It is not the startup control brief.",
        "",
        "## Route evidence",
        "",
        *render_list(route_evidence, "No route evidence summarized."),
        "",
        "## Metric and baseline evidence",
        "",
        *render_list(metric + baseline, "Use task-context metric and baseline; do not change comparability contract."),
        "",
        "## Failure and claim-boundary evidence",
        "",
        *render_list(failures + claim_boundary, "Evidence supports route priority only, not endpoint superiority."),
    ]
    mechanism_lines = render_evidence_mechanism_card_summary(
        evidence_mechanism_cards,
        limit=max(8, len(evidence_mechanism_cards)),
    )
    if mechanism_lines:
        lines.extend(mechanism_lines)
    binding_lines = render_route_evidence_mechanism_binding_summary(
        route_evidence_mechanism_bindings,
        limit=max(4, len(route_evidence_mechanism_bindings)),
        links_per_route=20,
    )
    if binding_lines:
        lines.extend(binding_lines)
    return "\n".join(lines) + "\n"


def build_route_evidence_mechanism_bindings(
    route_clusters: list[dict[str, object]],
    evidence_mechanism_cards: list[dict[str, object]],
) -> list[dict[str, object]]:
    card_index = {
        str(card.get("evidence_id") or ""): card
        for card in evidence_mechanism_cards
        if str(card.get("evidence_id") or "").strip()
    }
    bindings: list[dict[str, object]] = []
    for index, route in enumerate(route_clusters):
        route_mechanisms = {str(item) for item in route.get("mechanisms", []) if str(item).strip()} if isinstance(route.get("mechanisms"), list) else set()
        evidence_ids = [str(item) for item in route.get("supporting_evidence_ids", []) if str(item).strip()] if isinstance(route.get("supporting_evidence_ids"), list) else []
        evidence_links: list[dict[str, object]] = []
        linked_mechanisms: set[str] = set()
        for evidence_id in evidence_ids:
            card = card_index.get(evidence_id)
            if not card:
                evidence_links.append(
                    {
                        "evidence_id": evidence_id,
                        "status": "missing_mechanism_card",
                        "mechanisms": [],
                        "matched_route_mechanisms": [],
                        "metric_hypothesis": "",
                        "failure_conditions": [],
                    }
                )
                continue
            card_mechanisms = [str(item) for item in card.get("mechanisms", []) if str(item).strip()] if isinstance(card.get("mechanisms"), list) else []
            matched = sorted(route_mechanisms & set(card_mechanisms)) if route_mechanisms else card_mechanisms
            linked_mechanisms.update(matched or card_mechanisms)
            evidence_links.append(
                {
                    "evidence_id": evidence_id,
                    "status": "linked",
                    "mechanisms": card_mechanisms,
                    "matched_route_mechanisms": matched,
                    "metric_hypothesis": card.get("metric_hypothesis", ""),
                    "failure_conditions": list(card.get("failure_conditions", []) if isinstance(card.get("failure_conditions"), list) else []),
                }
            )
        missing_count = sum(1 for link in evidence_links if link.get("status") != "linked")
        bindings.append(
            {
                "contract_version": ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION,
                "route_id": str(route.get("route_id") or f"{route.get('family', 'unknown')}_{index}"),
                "rank": route.get("rank", index + 1),
                "family": str(route.get("family") or ""),
                "label": str(route.get("label") or ""),
                "supporting_evidence_ids": evidence_ids,
                "route_mechanisms": sorted(route_mechanisms),
                "linked_mechanisms": sorted(linked_mechanisms),
                "evidence_links": evidence_links,
                "status": "ok" if evidence_links and missing_count == 0 and linked_mechanisms else "needs_review",
                "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
            }
        )
    return bindings


def mechanism_anchor_label(rows: list[dict[str, object]]) -> str:
    transferable = [name for name in mechanism_names(rows) if name != "task_specific_mechanism"]
    return ", ".join(transferable or mechanism_names(rows) or ["task_specific_mechanism"])


def infer_required_execution_mode(route: str, mechanisms: list[str], context: dict, route_evidence: list[str]) -> str:
    basis = " ".join([route, context_text(context), " ".join(route_evidence), " ".join(mechanisms)]).lower()
    if "prompt_reasoning_strategy" in mechanisms or any(term in basis for term in MODEL_BACKED_TERMS):
        return "model_backed_reasoning"
    if "optimizer_or_schedule" in mechanisms or any(term in basis for term in TRAINING_TERMS):
        return "training_or_finetuning"
    if any(term in basis for term in RETRIEVAL_TERMS):
        return "retrieval_or_data_build"
    if "output_parsing_validation" in mechanisms or any(term in basis for term in PROGRAMMATIC_TERMS):
        return "programmatic_validation"
    if "algorithm_or_heuristic" in mechanisms or any(term in basis for term in EXTERNAL_SOLVER_TERMS):
        return "external_solver_or_algorithm"
    return "artifact_backed_experiment"


def execution_artifacts_for_mode(mode: str) -> list[str]:
    by_mode = {
        "model_backed_reasoning": [
            "model_config.json",
            "raw_model_outputs.jsonl",
            "parse_report.json",
            "prediction_or_result_file",
        ],
        "training_or_finetuning": [
            "train_config.json",
            "training_log.txt",
            "checkpoint_or_adapter_manifest.json",
            "evaluation_report.json",
        ],
        "retrieval_or_data_build": [
            "source_manifest.json",
            "download_or_query_log.jsonl",
            "dedup_or_filter_report.json",
            "dataset_or_index_manifest.json",
        ],
        "programmatic_validation": [
            "validation_report.json",
            "schema_or_contract_tests.txt",
            "before_after_artifact_manifest.json",
        ],
        "external_solver_or_algorithm": [
            "solver_config.json",
            "solver_trace.jsonl",
            "output_validation_report.json",
        ],
        "artifact_backed_experiment": [
            "implementation_trace.md",
            "changed_files_manifest.json",
            "validation_report.json",
            "result_summary.json",
        ],
    }
    return by_mode.get(mode, by_mode["artifact_backed_experiment"])


def forbidden_shortcuts_for_mode(mode: str) -> list[str]:
    generic = [
        "Do not claim the preferred route was executed unless the required artifacts exist.",
        "Do not change evaluator, data, metric parser, budget, or hidden-reference access rules to satisfy the route.",
    ]
    if mode == "model_backed_reasoning":
        return [
            "Do not replace required model-backed reasoning with deterministic keyword or regex rules without a downgrade record.",
            "Do not report a heuristic proxy as the same route family; label it as a downgrade or separate route.",
            *generic,
        ]
    if mode == "training_or_finetuning":
        return [
            "Do not report configuration-only changes as training unless logs and checkpoints/adapters are produced.",
            "Do not reuse stale checkpoints without a manifest that records provenance and compatibility.",
            *generic,
        ]
    if mode == "retrieval_or_data_build":
        return [
            "Do not summarize external resources without a source manifest and retrieval log.",
            "Do not use unversioned downloaded data as endpoint evidence.",
            *generic,
        ]
    return generic


def build_execution_contract(route_id: str, route: str, mechanisms: list[str], route_evidence: list[str], context: dict) -> dict[str, object]:
    mode = infer_required_execution_mode(route, mechanisms, context, route_evidence)
    return {
        "contract_version": ROUTE_EXECUTION_CONTRACT_VERSION,
        "route_id": route_id,
        "required_execution_mode": mode,
        "required_artifacts": execution_artifacts_for_mode(mode),
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
                "missing_required_artifacts",
                "expected_metric_risk",
            ],
        },
        "forbidden_shortcuts": forbidden_shortcuts_for_mode(mode),
        "audit_questions": [
            "Did the implementation produce every required artifact before endpoint scoring?",
            "If execution was downgraded, is the downgrade labeled as a separate route with an explicit reason?",
            "Can an auditor distinguish route selection, route execution, and endpoint outcome evidence?",
        ],
    }


def render_execution_contract_summary(contract: dict[str, object]) -> list[str]:
    if not contract:
        return []
    mode = str(contract.get("required_execution_mode") or "unspecified")
    artifacts = [str(item) for item in contract.get("required_artifacts", []) if str(item).strip()] if isinstance(contract.get("required_artifacts"), list) else []
    shortcuts = [str(item) for item in contract.get("forbidden_shortcuts", []) if str(item).strip()] if isinstance(contract.get("forbidden_shortcuts"), list) else []
    downgrade = contract.get("downgrade_policy") if isinstance(contract.get("downgrade_policy"), dict) else {}
    return [
        "",
        "## Execution contract",
        "",
        f"- Required execution mode: `{mode}`.",
        f"- Required artifacts: {', '.join(artifacts) if artifacts else 'not specified'}.",
        (
            "- Downgrade rule: do not substitute a weaker proxy as the same route; "
            f"new route label required={bool(downgrade.get('requires_new_route_label'))}; "
            f"allowed_without_review={bool(downgrade.get('allowed_without_review'))}."
        ),
        *[f"- Forbidden shortcut: {item}" for item in shortcuts[:4]],
    ]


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
    context: dict,
) -> list[str]:
    values = items or [fallback]
    lines: list[str] = []
    for item in values:
        lines.append(f"- {item}")
        if items:
            mechanism_rows = mechanism_evidence_for_route(item, route_evidence, context)
            mechanisms = mechanism_names(mechanism_rows)
            execution_mode = infer_required_execution_mode(item, mechanisms, context, route_evidence)
            lines.append(f"  - Mechanism anchor: {mechanism_anchor_label(mechanism_rows)}")
            lines.append(f"  - Required execution mode: `{execution_mode}`")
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


def context_field_values(context: dict, key: str) -> list[str]:
    value = context.get(key) if isinstance(context, dict) else None
    if isinstance(value, list):
        return unique_values([str(item).strip() for item in value if str(item).strip()])
    if isinstance(value, dict):
        return [json.dumps(value, ensure_ascii=False, sort_keys=True)]
    if isinstance(value, str) and value.strip() and not value.strip().lower().startswith("not specified"):
        return [value.strip()]
    return []


def field_is_present(context: dict, key: str) -> bool:
    return bool(context_field_values(context, key))


def context_values_for_keys(context: dict, keys: list[str]) -> list[str]:
    values: list[str] = []
    for key in keys:
        values.extend(context_field_values(context, key))
    return unique_values(values)


def source_signal_text(task_root: Path, memo: str, context: dict, limit: int = 60000) -> str:
    parts = [memo, json.dumps(context, ensure_ascii=False, sort_keys=True)]
    for relative in [
        "resource_prior_sources.json",
        "resource_prior_download_manifest.json",
        "task_contract.json",
        "task_profile.json",
    ]:
        path = task_root / relative
        if path.is_file():
            parts.append(read(path)[:10000])
    for dirname in ["source_docs", "parsed_docs"]:
        directory = task_root / dirname
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*"))[:24]:
            if path.is_file() and path.suffix.lower() in {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv"}:
                parts.append(read(path)[:4000])
    return "\n".join(parts)[:limit]


def signal_snippets(text: str, terms: list[str], limit: int = 4) -> list[str]:
    snippets: list[str] = []
    lowered_terms = [term.lower() for term in terms]
    for raw_line in re.split(r"[\n\r]+|(?<=[.;])\s+", text):
        line = re.sub(r"\s+", " ", raw_line).strip()
        if len(line) < 8:
            continue
        lowered = line.lower()
        if any(term in lowered for term in lowered_terms):
            snippet = compact_text(line, 180)
            if snippet not in snippets:
                snippets.append(snippet)
        if len(snippets) >= limit:
            break
    return snippets


def infer_metric_direction(metric_values: list[str]) -> str:
    metric_text = " ".join(metric_values).lower()
    if any(term in metric_text for term in ["higher is better", "maximize", "larger is better", "accuracy", "auc", "f1"]):
        return "higher_is_better"
    if any(term in metric_text for term in ["lower is better", "minimize", "smaller is better", "loss", "error", "rmse", "mae"]):
        return "lower_is_better"
    return "unspecified"


def build_task_profile(task_root: Path, task_objective: str, context: dict, memo: str, evidence_id_values: list[str]) -> dict[str, object]:
    signal_text = source_signal_text(task_root, memo, context)
    present_core = [field for field in CORE_CONTEXT_FIELDS if field_is_present(context, field)]
    missing_core = [field for field in CORE_CONTEXT_FIELDS if field not in present_core]
    metric_values = context_field_values(context, "metric")
    output_hints = unique_values(
        context_values_for_keys(context, OUTPUT_CONTRACT_KEYS)
        + signal_snippets(
            signal_text,
            ["output", "format", "schema", "submission", "prediction", "artifact", "json", "csv"],
            limit=5,
        )
    )
    split_hints = unique_values(
        context_values_for_keys(context, DATA_SPLIT_KEYS)
        + signal_snippets(
            signal_text,
            ["split", "train", "validation", "valid", "dev", "test", "public", "private", "fold", "group"],
            limit=5,
        )
    )
    resource_hints = unique_values(
        context_values_for_keys(context, RESOURCE_KEYS)
        + signal_snippets(
            signal_text,
            ["gpu", "cpu", "memory", "download", "database", "retrieval", "resource", "index"],
            limit=5,
        )
    )
    return {
        "contract_version": TASK_PROFILE_CONTRACT_VERSION,
        "objective": task_objective,
        "present_core_fields": present_core,
        "missing_core_fields": missing_core,
        "benchmark": context_field_values(context, "benchmark"),
        "metric": metric_values,
        "metric_direction": infer_metric_direction(metric_values),
        "budget": context_field_values(context, "budget"),
        "task_regime": context_field_values(context, "task_regime"),
        "allowed_edits": allowed_edit_surfaces(context),
        "forbidden_edits": forbidden_edit_surfaces(context),
        "success_rule": context_field_values(context, "success_rule"),
        "output_contract_hints": output_hints[:8],
        "data_split_hints": split_hints[:8],
        "resource_hints": resource_hints[:8],
        "evidence_ids": evidence_id_values,
        "profile_source": "task_context + reviewed_memo + local public docs",
        "claim_boundary": "Task profile is a pre-run diagnostic prior; endpoint claims still require comparable downstream runs.",
    }


def safe_identifier(prefix: str, text: str, fallback_index: int) -> str:
    tokens = [token.upper() for token in tokens_for(text)[:6]]
    if not tokens:
        tokens = [str(fallback_index)]
    return f"{prefix}_{'_'.join(tokens)}"[:96]


def reviewed_failure_mode_objects(failures: list[str], evidence_id_values: list[str]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for index, failure in enumerate(failures, start=1):
        failure_evidence_ids = evidence_ids(failure) or evidence_id_values
        rows.append(
            {
                "mode_id": safe_identifier("FM_REVIEWED", failure, index),
                "mode": failure,
                "category": "reviewed_failure",
                "route_family": "reviewed_memo_route",
                "evidence_ids": failure_evidence_ids,
                "detection_hint": "Check this risk during the first comparable validation before expanding the route.",
                "mitigation": "Keep the patch reversible, preserve evaluator/data/budget contracts, and pivot if the risk appears.",
                "source": "reviewed_memo",
            }
        )
    return rows


def generic_failure_mode_objects(evidence_id_values: list[str]) -> list[dict[str, object]]:
    evidence = evidence_id_values[:6]
    return [
        {
            "mode_id": "FM_METRIC_PRIORITY_INVERSION",
            "mode": "Metric priority inversion",
            "category": "metric_control",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "A candidate or next-round plan improves an auxiliary/proxy metric while the declared primary metric is neutral, worse, invalid, or unmeasured.",
            "mitigation": "Treat the route as non-improving for continuation decisions; diagnose once, then repair or pivot under the primary metric contract.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_ROUTE_TRAJECTORY_DRIFT",
            "mode": "Route trajectory drift",
            "category": "route_control",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "The downstream agent changes the selected mechanism, route family, execution mode, or success criterion without an explicit route label and evidence record.",
            "mitigation": "Record the drift, relabel the route, and require evidence IDs plus validation gates before using the round as EGAB-prior evidence.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_OUTPUT_CONTRACT_MISMATCH",
            "mode": "Output contract mismatch",
            "category": "validation_contract",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "Candidate output, parser assumptions, answer granularity, or required artifact names differ from the evaluator contract.",
            "mitigation": "Extract the output contract before editing and run a schema/format check before endpoint scoring.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_METRIC_BASELINE_MISALIGNMENT",
            "mode": "Metric or baseline misalignment",
            "category": "comparability",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "The candidate optimizes a proxy, changes budget/seed/data/evaluator, or reports a non-comparable score.",
            "mitigation": "Lock metric direction, baseline, budget, seeds, and evaluator before judging any route.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_ARTIFACTLESS_ROUTE_CLAIM",
            "mode": "Artifactless route-execution claim",
            "category": "auditability",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "A route is claimed as executed but required configs, traces, predictions, logs, or validation reports are absent.",
            "mitigation": "Require the route execution contract artifacts before treating feedback as valid.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_SPLIT_OR_SUBPOPULATION_OVERFIT",
            "mode": "Split or subpopulation overfit",
            "category": "generalization",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "A gain is concentrated in one split, group, public subset, prompt family, or easy case type.",
            "mitigation": "Inspect split/group feedback where available and avoid claiming general improvement from one narrow slice.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_RESOURCE_PROVENANCE_OR_CONTAMINATION",
            "mode": "Resource provenance or contamination risk",
            "category": "resource_prior",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "External or downloaded resources are unversioned, unavailable, post-run, hidden-label adjacent, or sibling-output derived.",
            "mitigation": "Use only pre-run frozen resources with manifests and reject contaminated or stale sources.",
            "source": "generic_diagnostic_prior",
        },
        {
            "mode_id": "FM_UNGROUNDED_ROUTE_EXPANSION",
            "mode": "Ungrounded route expansion",
            "category": "route_control",
            "route_family": "all_routes",
            "evidence_ids": evidence,
            "detection_hint": "The agent combines unrelated changes or follows a route with no evidence/mechanism link.",
            "mitigation": "Test one mechanism at a time and require evidence IDs plus a mechanism anchor for route promotion.",
            "source": "generic_diagnostic_prior",
        },
    ]


def build_known_failure_modes(failures: list[str], evidence_id_values: list[str]) -> list[dict[str, object]]:
    rows = reviewed_failure_mode_objects(failures, evidence_id_values) + generic_failure_mode_objects(evidence_id_values)
    seen: set[str] = set()
    deduped: list[dict[str, object]] = []
    for row in rows:
        mode_id = str(row.get("mode_id") or row.get("mode") or "")
        if not mode_id or mode_id in seen:
            continue
        seen.add(mode_id)
        deduped.append(row)
    return deduped


def build_validation_gates(task_profile: dict[str, object], route_clusters: list[dict[str, object]]) -> list[dict[str, object]]:
    primary_route_id = str(route_clusters[0].get("route_id") or "") if route_clusters else ""
    return [
        {
            "gate_id": "gate_metric_baseline_contract",
            "stage": "before_first_patch",
            "question": "Are metric direction, baseline/comparison, budget, seeds, evaluator, and success rule locked?",
            "pass_condition": "The candidate can be scored against the same task contract as the baseline.",
            "fail_action": "Stop route execution and repair task_context or validation harness before optimizing.",
            "linked_failure_mode_ids": ["FM_METRIC_BASELINE_MISALIGNMENT"],
        },
        {
            "gate_id": "gate_primary_metric_dominance",
            "stage": "after_feedback",
            "question": "If primary and auxiliary metrics disagree, is the next decision governed by the declared primary metric?",
            "pass_condition": "Refine/continue only when the declared primary metric improves or a primary-metric contract repair is explicitly required.",
            "fail_action": "Do not continue a route only because an auxiliary/proxy metric improved; diagnose once, then repair or pivot.",
            "linked_failure_mode_ids": ["FM_METRIC_PRIORITY_INVERSION", "FM_METRIC_BASELINE_MISALIGNMENT"],
        },
        {
            "gate_id": "gate_output_contract",
            "stage": "before_scoring",
            "question": "Does the candidate produce the exact output artifact, format, schema, and answer granularity expected by the evaluator?",
            "pass_condition": "A local parser/schema/format check passes before endpoint scoring.",
            "fail_action": "Repair output contract first; do not interpret endpoint feedback from invalid outputs.",
            "linked_failure_mode_ids": ["FM_OUTPUT_CONTRACT_MISMATCH"],
        },
        {
            "gate_id": "gate_route_evidence_mechanism",
            "stage": "before_route_promotion",
            "question": "Does the route have evidence IDs, a transferable mechanism anchor, and an allowed edit surface?",
            "pass_condition": "policy_ir route binding links evidence, mechanism, allowed edits, and claim boundary.",
            "fail_action": "Downgrade to exploratory execution or request memo repair instead of presenting it as EGAB-prioritized.",
            "linked_failure_mode_ids": ["FM_UNGROUNDED_ROUTE_EXPANSION"],
            "primary_route_id": primary_route_id,
        },
        {
            "gate_id": "gate_execution_artifacts",
            "stage": "after_candidate_run",
            "question": "Do required execution artifacts exist for the route execution mode?",
            "pass_condition": "The route execution contract artifacts are present and auditable.",
            "fail_action": "Mark the run invalid or downgraded; do not use it as endpoint evidence.",
            "linked_failure_mode_ids": ["FM_ARTIFACTLESS_ROUTE_CLAIM"],
        },
        {
            "gate_id": "gate_route_trajectory_adherence",
            "stage": "before_next_round",
            "question": "Does the round record selected_route_id, mechanism_under_test, evidence IDs, execution mode, and gate outcomes?",
            "pass_condition": "The next-round plan either preserves the evidence-linked mechanism or explicitly records a labeled pivot/free-route alternative.",
            "fail_action": "Label the round as route drift or downgraded execution before treating it as EGAB-prior feedback.",
            "linked_failure_mode_ids": ["FM_ROUTE_TRAJECTORY_DRIFT", "FM_UNGROUNDED_ROUTE_EXPANSION"],
            "primary_route_id": primary_route_id,
        },
        {
            "gate_id": "gate_split_or_subpopulation",
            "stage": "after_feedback",
            "question": "Is the observed gain robust across available splits, groups, case types, or validation slices?",
            "pass_condition": "No available slice shows a contract-breaking regression or narrow overfit explanation.",
            "fail_action": "Run split-level diagnosis before broad claims or pivot to a route targeting the failing slice.",
            "linked_failure_mode_ids": ["FM_SPLIT_OR_SUBPOPULATION_OVERFIT"],
        },
        {
            "gate_id": "gate_resource_provenance",
            "stage": "before_using_external_resources",
            "question": "Are all external or downloaded resources pre-run, frozen, versioned, and contamination-clean?",
            "pass_condition": "Source/download manifests exist and no hidden/sibling/post-run source is used.",
            "fail_action": "Reject the resource or start a newly declared experiment arm with a frozen package.",
            "linked_failure_mode_ids": ["FM_RESOURCE_PROVENANCE_OR_CONTAMINATION"],
        },
    ]


def build_pivot_triggers() -> list[dict[str, object]]:
    return [
        {
            "trigger_id": "pivot_primary_metric_not_improved",
            "condition": "Auxiliary/proxy metrics improve but the declared primary metric is neutral, worse, invalid, or unavailable.",
            "action": "Do not continue the route on auxiliary evidence alone; diagnose the primary-metric failure once, then repair or pivot.",
        },
        {
            "trigger_id": "pivot_route_trajectory_drift",
            "condition": "The selected mechanism, route family, execution mode, or success criterion changes without a labeled route transition.",
            "action": "Relabel as a new/free route, record evidence IDs and validation gates, or return to the highest-ranked evidence-linked route.",
        },
        {
            "trigger_id": "pivot_invalid_output_or_artifact",
            "condition": "Output contract check fails, required artifacts are missing, or the route is only a weaker proxy.",
            "action": "Repair the contract or relabel as a downgraded route before continuing.",
        },
        {
            "trigger_id": "pivot_equal_budget_no_gain",
            "condition": "Comparable validation is neutral, worse, or invalid under the same budget.",
            "action": "Diagnose mechanism failure once, then pivot to the next evidence-linked route.",
        },
        {
            "trigger_id": "pivot_narrow_slice_gain",
            "condition": "Improvement appears only on one split, group, case type, or easy subset.",
            "action": "Run subpopulation diagnosis and avoid broad endpoint claims until the failing slice is addressed.",
        },
        {
            "trigger_id": "pivot_resource_integrity_failure",
            "condition": "A resource is unavailable, unversioned, contaminated, or not pre-run frozen.",
            "action": "Remove that resource from the route or declare a new frozen-resource experiment arm.",
        },
    ]


def build_diagnostic_questions() -> list[dict[str, object]]:
    return [
        {
            "question_id": "dq_metric_contract",
            "question": "What exact metric, direction, baseline/comparison, budget, seeds, and evaluator define a valid improvement?",
            "why": "Prevents optimizing a proxy or changing the comparison target.",
        },
        {
            "question_id": "dq_output_contract",
            "question": "What exact output artifact, format, schema, and answer granularity will the evaluator parse?",
            "why": "Prevents invalid submissions from being mistaken for weak routes.",
        },
        {
            "question_id": "dq_edit_surface",
            "question": "Which code/data/config surfaces are allowed and which are forbidden?",
            "why": "Prevents leakage and non-comparable route execution.",
        },
        {
            "question_id": "dq_route_mechanism",
            "question": "Which single mechanism is being tested, and which evidence IDs justify it?",
            "why": "Prevents keyword-matched or mixed-mechanism route drift.",
        },
        {
            "question_id": "dq_feedback_slices",
            "question": "Which split, group, case type, or validation slice can falsify the route?",
            "why": "Prevents overfitting to a narrow public or easy subset.",
        },
        {
            "question_id": "dq_resource_integrity",
            "question": "Are any external resources pre-run frozen, versioned, documented, and contamination-clean?",
            "why": "Allows stronger priors without leaking endpoint information.",
        },
    ]


def task_profile_query_terms(task_profile: dict[str, object], route_clusters: list[dict[str, object]], limit: int = 16) -> list[str]:
    values: list[str] = []
    for key in ["objective", "benchmark", "metric", "task_regime", "output_contract_hints", "data_split_hints", "resource_hints"]:
        value = task_profile.get(key)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
        elif isinstance(value, str):
            values.append(value)
    for route in route_clusters[:4]:
        for key in ["family", "label", "route"]:
            value = route.get(key)
            if isinstance(value, str):
                values.append(value)
        mechanisms = route.get("mechanisms")
        if isinstance(mechanisms, list):
            values.extend(str(item) for item in mechanisms)
    stopwords = {
        "benchmark",
        "candidate",
        "contract",
        "evidence",
        "improve",
        "metric",
        "output",
        "route",
        "task",
        "under",
        "validation",
        "with",
    }
    counts: dict[str, int] = {}
    for token in tokens_for(" ".join(values)):
        if token in stopwords or len(token) < 4:
            continue
        counts[token] = counts.get(token, 0) + 1
    return [term for term, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def build_source_requirements(task_profile: dict[str, object], route_clusters: list[dict[str, object]]) -> list[dict[str, object]]:
    query_terms = task_profile_query_terms(task_profile, route_clusters)
    base_terms = " ".join(query_terms[:8])
    requirements = [
        {
            "requirement_id": "src_benchmark_contract",
            "role": "benchmark_contract",
            "required_before_downstream": True,
            "acceptable_source_kinds": ["official_docs", "task_readme", "local_artifact", "paper_appendix"],
            "query_seed": f"{base_terms} benchmark metric output format validation split".strip(),
            "evidence_to_extract": [
                "metric name and direction",
                "baseline/comparison rule",
                "allowed data and evaluator boundaries",
                "public/private or train/validation/test split semantics",
            ],
            "contamination_guard": "Do not use hidden labels, target locks, sibling outputs, or post-run endpoint scores.",
        },
        {
            "requirement_id": "src_output_contract",
            "role": "output_or_submission_contract",
            "required_before_downstream": True,
            "acceptable_source_kinds": ["official_docs", "starter_code", "sample_submission", "local_artifact"],
            "query_seed": f"{base_terms} submission output schema parser sample".strip(),
            "evidence_to_extract": [
                "required artifact names",
                "column or field schema",
                "answer granularity",
                "parser failure conditions",
            ],
            "contamination_guard": "Only public format/schema artifacts are allowed; do not infer hidden answers from samples.",
        },
        {
            "requirement_id": "src_baseline_or_starter",
            "role": "baseline_or_starter_code",
            "required_before_downstream": True,
            "acceptable_source_kinds": ["official_baseline", "starter_code", "reference_implementation", "local_artifact"],
            "query_seed": f"{base_terms} baseline starter code reference implementation".strip(),
            "evidence_to_extract": [
                "valid run command",
                "baseline score contract",
                "editable surfaces",
                "required dependencies and resource assumptions",
            ],
            "contamination_guard": "Baseline code is implementation context, not endpoint evidence.",
        },
        {
            "requirement_id": "src_public_data_schema",
            "role": "public_data_schema_or_metadata",
            "required_before_downstream": True,
            "acceptable_source_kinds": ["data_card", "schema_file", "public_sample", "official_docs", "local_artifact"],
            "query_seed": f"{base_terms} data schema public sample metadata split".strip(),
            "evidence_to_extract": [
                "input fields and types",
                "case identifiers",
                "split/group/subpopulation indicators",
                "known missingness or edge cases",
            ],
            "contamination_guard": "Use schema and metadata only; do not include hidden labels or private test answers.",
        },
        {
            "requirement_id": "src_route_mechanism_support",
            "role": "route_mechanism_support",
            "required_before_downstream": False,
            "acceptable_source_kinds": ["scholarly_paper", "official_docs", "github_issue", "implementation_note"],
            "query_seed": f"{base_terms} mechanism failure mode implementation evidence".strip(),
            "evidence_to_extract": [
                "mechanism applicability conditions",
                "known failure modes",
                "implementation constraints",
                "negative or contradictory evidence",
            ],
            "contamination_guard": "Mechanism evidence supports route priority only, not endpoint superiority.",
        },
        {
            "requirement_id": "src_external_resource_manifest",
            "role": "external_resource_or_database_manifest",
            "required_before_downstream": False,
            "acceptable_source_kinds": ["public_database", "download_manifest", "dataset_card", "api_docs"],
            "query_seed": f"{base_terms} public database download manifest dataset card api".strip(),
            "evidence_to_extract": [
                "version and retrieval date",
                "license/allowed use",
                "fields/index contents",
                "deduplication or filtering rule",
            ],
            "contamination_guard": "External resources must be pre-run frozen and contamination-clean before downstream use.",
        },
    ]
    return requirements


def build_action_templates(
    route_clusters: list[dict[str, object]],
    validation_gates: list[dict[str, object]],
    pivot_triggers: list[dict[str, object]],
) -> list[dict[str, object]]:
    global_template = {
        "template_id": "template_first_round_diagnostic",
        "scope": "all_routes",
        "steps": [
            "Lock metric/baseline/output/edit-surface contract before editing.",
            "Select one evidence-linked route and one mechanism to test.",
            "Run the smallest comparable validation that can falsify the route.",
            "Decide refine/repair/pivot using the declared primary metric before auxiliary or proxy metrics.",
            "Record selected_route_id, mechanism_under_test, execution mode, validation gates, and route drift status before the next round.",
            "Record required artifacts, then refine or pivot using the pivot triggers.",
        ],
        "validation_gate_ids": [str(gate.get("gate_id")) for gate in validation_gates[:4]],
        "pivot_trigger_ids": [str(trigger.get("trigger_id")) for trigger in pivot_triggers],
    }
    templates: list[dict[str, object]] = [global_template]
    for route in route_clusters[:6]:
        contract = route.get("execution_contract") if isinstance(route.get("execution_contract"), dict) else {}
        mechanisms = [str(item) for item in route.get("mechanisms", []) if str(item).strip()] if isinstance(route.get("mechanisms"), list) else []
        templates.append(
            {
                "template_id": f"template_{route.get('route_id') or route.get('rank')}",
                "scope": "route",
                "route_id": str(route.get("route_id") or ""),
                "route_family": str(route.get("family") or ""),
                "mechanisms": mechanisms,
                "steps": [
                    f"Restate why mechanism(s) {', '.join(mechanisms) if mechanisms else 'task_specific_mechanism'} fit this route.",
                    "Apply one reversible implementation change on an allowed surface.",
                    "Validate output contract and comparable metric feedback before scaling.",
                    "Use the declared primary metric as the continuation criterion; treat auxiliary-only gains as diagnostic evidence.",
                    "Record whether the round preserved the route mechanism or made a labeled pivot.",
                    "If feedback is invalid or non-improving, diagnose once and pivot instead of broadening the patch.",
                ],
                "required_execution_mode": str(contract.get("required_execution_mode") or ""),
                "required_artifacts": list(contract.get("required_artifacts", []) if isinstance(contract.get("required_artifacts"), list) else []),
                "validation_gate_ids": [str(gate.get("gate_id")) for gate in validation_gates],
                "pivot_trigger_ids": [str(trigger.get("trigger_id")) for trigger in pivot_triggers],
                "evidence_ids": route.get("supporting_evidence_ids", []),
            }
        )
    return templates


def first_text(value: object, fallback: str = "") -> str:
    if isinstance(value, list):
        for item in value:
            text = str(item).strip()
            if text:
                return text
        return fallback
    text = str(value or "").strip()
    return text or fallback


def build_metric_priority_policy(task_profile: dict[str, object]) -> dict[str, object]:
    primary_metric = first_text(task_profile.get("metric"), "declared benchmark primary metric")
    success_rule = first_text(task_profile.get("success_rule"), "comparable validation under the locked task contract")
    metric_direction = str(task_profile.get("metric_direction") or "unspecified")
    return {
        "contract_version": METRIC_PRIORITY_POLICY_VERSION,
        "primary_metric": primary_metric,
        "metric_direction": metric_direction,
        "primary_success_rule": success_rule,
        "auxiliary_metric_policy": (
            "Auxiliary, proxy, slice, validity, or resource metrics may diagnose mechanisms, "
            "but they must not override the declared primary metric when selecting, continuing, or claiming a route."
        ),
        "conflict_resolution_rules": [
            "If auxiliary/proxy metrics improve but the primary metric is neutral, worse, invalid, or unmeasured, treat the route as non-improving for continuation decisions.",
            "Continue or promote a route only when the primary metric improves under the locked comparator, or when the next step is explicitly a primary-metric contract repair.",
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


def build_trajectory_control_policy(route_clusters: list[dict[str, object]]) -> dict[str, object]:
    primary_route_id = str(route_clusters[0].get("route_id") or "") if route_clusters else ""
    route_ids = [str(route.get("route_id") or "") for route in route_clusters if str(route.get("route_id") or "").strip()]
    return {
        "contract_version": TRAJECTORY_CONTROL_VERSION,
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


def build_diagnostic_prior(
    task_profile: dict[str, object],
    route_clusters: list[dict[str, object]],
    known_failure_modes: list[dict[str, object]],
) -> dict[str, object]:
    validation_gates = build_validation_gates(task_profile, route_clusters)
    pivot_triggers = build_pivot_triggers()
    return {
        "contract_version": DIAGNOSTIC_PRIOR_CONTRACT_VERSION,
        "task_profile": task_profile,
        "diagnostic_questions": build_diagnostic_questions(),
        "source_requirements": build_source_requirements(task_profile, route_clusters),
        "validation_gates": validation_gates,
        "pivot_triggers": pivot_triggers,
        "action_templates": build_action_templates(route_clusters, validation_gates, pivot_triggers),
        "metric_priority_policy": build_metric_priority_policy(task_profile),
        "trajectory_control": build_trajectory_control_policy(route_clusters),
        "known_failure_mode_ids": [str(item.get("mode_id") or "") for item in known_failure_modes],
        "generalization_policy": "Derive priors from explicit task contracts, evidence links, source manifests, and validation gates; do not specialize behavior to one benchmark name.",
        "claim_boundary": "Diagnostic priors guide route choice and execution checks; they are not endpoint evidence.",
    }


def failure_mode_text(item: object) -> str:
    if isinstance(item, dict):
        mode = str(item.get("mode") or item.get("mode_id") or "failure mode").strip()
        mitigation = str(item.get("mitigation") or "").strip()
        detection = str(item.get("detection_hint") or "").strip()
        if mitigation:
            return f"{mode}: {mitigation}"
        if detection:
            return f"{mode}: {detection}"
        return mode
    return str(item)


def render_failure_mode_summary(items: list[object], limit: int = 6) -> list[str]:
    if not items:
        return render_list([], "No reviewed failure modes supplied; use small reversible probes.")
    return [f"- {compact_text(failure_mode_text(item), 180)}" for item in items[:limit]]


def render_diagnostic_prior_summary(diagnostic_prior: dict[str, object]) -> list[str]:
    if not diagnostic_prior:
        return []
    task_profile = diagnostic_prior.get("task_profile") if isinstance(diagnostic_prior.get("task_profile"), dict) else {}
    gates = diagnostic_prior.get("validation_gates") if isinstance(diagnostic_prior.get("validation_gates"), list) else []
    triggers = diagnostic_prior.get("pivot_triggers") if isinstance(diagnostic_prior.get("pivot_triggers"), list) else []
    metric_policy = (
        diagnostic_prior.get("metric_priority_policy")
        if isinstance(diagnostic_prior.get("metric_priority_policy"), dict)
        else {}
    )
    trajectory_control = (
        diagnostic_prior.get("trajectory_control")
        if isinstance(diagnostic_prior.get("trajectory_control"), dict)
        else {}
    )
    missing = task_profile.get("missing_core_fields") if isinstance(task_profile, dict) else []
    missing_text = ", ".join(str(item) for item in missing) if isinstance(missing, list) and missing else "none"
    lines = [
        "",
        "## Diagnostic prior",
        "",
        f"- Missing core task fields: {missing_text}.",
        "- Before the first route, lock metric/baseline, output contract, allowed edit surface, and required artifacts.",
    ]
    if metric_policy:
        primary_metric = compact_text(metric_policy.get("primary_metric"), 120)
        auxiliary_policy = compact_text(metric_policy.get("auxiliary_metric_policy"), 150)
        lines.append(f"- Metric priority: primary metric is `{primary_metric}`; auxiliary metrics are diagnostic only.")
        if auxiliary_policy:
            lines.append(f"  - {auxiliary_policy}")
    if trajectory_control:
        fields = trajectory_control.get("required_round_record_fields")
        field_text = ", ".join(str(item) for item in fields[:5]) if isinstance(fields, list) else ""
        lines.append("- Trajectory control: each round must record selected route, mechanism, evidence IDs, primary-metric feedback, and drift status.")
        if field_text:
            lines.append(f"  - Required fields include: {field_text}.")
    for gate in gates[:4]:
        if not isinstance(gate, dict):
            continue
        question = compact_text(gate.get("question"), 160)
        fail_action = compact_text(gate.get("fail_action"), 120)
        if question:
            lines.append(f"- Validation gate: {question}")
        if fail_action:
            lines.append(f"  - If failed: {fail_action}")
    for trigger in triggers[:2]:
        if not isinstance(trigger, dict):
            continue
        condition = compact_text(trigger.get("condition"), 150)
        action = compact_text(trigger.get("action"), 110)
        if condition and action:
            lines.append(f"- Pivot trigger: {condition} -> {action}")
    source_requirements = diagnostic_prior.get("source_requirements") if isinstance(diagnostic_prior.get("source_requirements"), list) else []
    for requirement in source_requirements[:3]:
        if not isinstance(requirement, dict):
            continue
        role = compact_text(requirement.get("role"), 80)
        extract = requirement.get("evidence_to_extract") if isinstance(requirement.get("evidence_to_extract"), list) else []
        extract_text = ", ".join(str(item) for item in extract[:2] if str(item).strip())
        if role:
            lines.append(f"- Source requirement: {role}" + (f"; extract {extract_text}." if extract_text else "."))
    return lines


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
    memo: str,
) -> dict:
    evidence_cards = evidence_cards_from_memo(route_evidence, fallback_evidence_ids)
    evidence_mechanism_cards = build_evidence_mechanism_cards(evidence_cards, context)
    route_clusters: list[dict[str, object]] = []
    for index, route in enumerate(routes, start=1):
        route_id = f"reviewed_memo_route_{index}"
        mechanisms = mechanism_names(mechanism_evidence_for_route(route, route_evidence, context))
        cluster = {
            "route_id": route_id,
            "rank": index,
            "family": "reviewed_memo_route",
            "label": f"Reviewed route candidate {index}",
            "route": route,
            "score": round(max(0.0, 100.0 - 10.0 * (index - 1)), 3),
            "supporting_evidence_ids": route_supporting_evidence_ids(route, route_evidence, fallback_evidence_ids),
            "evidence_count": len(route_supporting_evidence_ids(route, route_evidence, fallback_evidence_ids)),
            "mechanisms": mechanisms,
            "mechanism_evidence": mechanism_evidence_for_route(route, route_evidence, context),
            "execution_contract": build_execution_contract(
                route_id=route_id,
                route=route,
                mechanisms=mechanisms,
                route_evidence=route_evidence,
                context=context,
            ),
        }
        route_clusters.append(cluster)
    route_evidence_mechanism_bindings = build_route_evidence_mechanism_bindings(route_clusters, evidence_mechanism_cards)
    task_profile = build_task_profile(task_root, task_objective, context, memo, fallback_evidence_ids)
    known_failure_modes = build_known_failure_modes(failures, fallback_evidence_ids)
    diagnostic_prior = build_diagnostic_prior(task_profile, route_clusters, known_failure_modes)
    return {
        "contract_version": POLICY_IR_CONTRACT_VERSION,
        "source": "reviewed_memo",
        "task": task_objective,
        "task_context": context,
        "task_profile": task_profile,
        "diagnostic_prior": diagnostic_prior,
        "evidence_cards": evidence_cards,
        "evidence_mechanism_cards": evidence_mechanism_cards,
        "route_evidence_mechanism_bindings": route_evidence_mechanism_bindings,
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
        "known_failure_modes": known_failure_modes,
        "generated_artifacts": {
            "agent_brief": output_name,
            "agent_brief_audit": AGENT_BRIEF_AUDIT_NAME,
            "policy_ir": "policy_ir.json",
            "evidence_mechanism_cards": "evidence_mechanism_cards.json",
            "route_evidence_mechanism_bindings": "route_evidence_mechanism_bindings.json",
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
    brief_evidence_cards = evidence_cards_from_memo(route_evidence, memo_evidence_ids)
    brief_mechanism_cards = build_evidence_mechanism_cards(brief_evidence_cards, context)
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
        memo=memo,
    )
    task_execution_contract = build_task_execution_contract(task_root, policy_ir)
    if task_execution_contract.get("status") == "ok":
        policy_ir["task_execution_contract"] = task_execution_contract
        generated = policy_ir.get("generated_artifacts")
        if isinstance(generated, dict):
            generated["task_execution_contract"] = "task_execution_contract.json"
    diagnostic_prior = policy_ir.get("diagnostic_prior") if isinstance(policy_ir.get("diagnostic_prior"), dict) else {}
    known_failure_modes = (
        policy_ir["known_failure_modes"]
        if isinstance(policy_ir.get("known_failure_modes"), list)
        else []
    )
    route_bindings = (
        policy_ir["route_evidence_mechanism_bindings"]
        if isinstance(policy_ir.get("route_evidence_mechanism_bindings"), list)
        else []
    )
    route_binding_summary = render_startup_route_binding_summary(route_bindings)
    primary_execution_contract = {}
    if isinstance(policy_ir.get("route_clusters"), list) and policy_ir["route_clusters"]:
        first_cluster = policy_ir["route_clusters"][0]
        if isinstance(first_cluster, dict) and isinstance(first_cluster.get("execution_contract"), dict):
            primary_execution_contract = first_cluster["execution_contract"]
    audit_brief = render_agent_brief_audit(
        task_objective=str(task_objective),
        memo_name=args.memo,
        route_evidence=route_evidence,
        metric=metric,
        baseline=baseline,
        failures=failures,
        claim_boundary=claim_boundary,
        evidence_mechanism_cards=policy_ir["evidence_mechanism_cards"]
        if isinstance(policy_ir.get("evidence_mechanism_cards"), list)
        else [],
        route_evidence_mechanism_bindings=route_bindings,
    )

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
    task_execution_appendix = render_task_execution_contract_appendix(task_execution_contract)
    if task_execution_appendix:
        lines.extend(["", task_execution_appendix.rstrip()])
    lines.extend(
        [
            *render_diagnostic_prior_summary(diagnostic_prior),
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
                context,
            ),
            *render_execution_contract_summary(primary_execution_contract),
            "",
            "## Evidence-to-context fit",
            "",
            f"- Evidence IDs: {', '.join(memo_evidence_ids) if memo_evidence_ids else 'none explicitly cited in reviewed memo.'}",
            *render_list(route_evidence[:6], "No route evidence summarized."),
            *route_binding_summary,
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
                context,
            ),
            "",
            "## Metric and baseline contract",
            "",
            *render_list((metric + baseline)[:8], "Use task-context metric and baseline; do not change comparability contract."),
            "",
            "## Known failure modes and risk controls",
            "",
            *render_failure_mode_summary(known_failure_modes[:8]),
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
            "- Use the declared primary metric as the continuation criterion; auxiliary metrics can explain failures but cannot override it.",
            "- Before the next round, record selected route, mechanism, evidence IDs, validation gates, and whether the route drifted.",
            "- If a candidate fails, diagnose whether to refine, repair, pivot, or abandon the route.",
            "- Do not treat searched evidence or reviewed memo text as endpoint proof; endpoint claims require comparable downstream runs.",
        ]
    )
    output = task_root / args.output
    if output.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {output}; use --overwrite")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (task_root / AGENT_BRIEF_AUDIT_NAME).write_text(audit_brief, encoding="utf-8")
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if task_execution_contract.get("status") == "ok":
        (task_root / "task_execution_contract.json").write_text(
            json.dumps(task_execution_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    (task_root / "evidence_mechanism_cards.json").write_text(
        json.dumps(policy_ir["evidence_mechanism_cards"], ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (task_root / "route_evidence_mechanism_bindings.json").write_text(
        json.dumps(policy_ir["route_evidence_mechanism_bindings"], ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote: {output}")
    print(f"Wrote: {task_root / AGENT_BRIEF_AUDIT_NAME}")
    print(f"Wrote: {task_root / 'policy_ir.json'}")
    if task_execution_contract.get("status") == "ok":
        print(f"Wrote: {task_root / 'task_execution_contract.json'}")
    print(f"Wrote: {task_root / 'evidence_mechanism_cards.json'}")
    print(f"Wrote: {task_root / 'route_evidence_mechanism_bindings.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
