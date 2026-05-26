#!/usr/bin/env python3
"""Verify EGAB policy IR, evidence registry, and agent brief consistency."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.policy_ir.v1"
REQUIRED_POLICY_FIELDS = {
    "contract_version",
    "task",
    "evidence_cards",
    "route_clusters",
    "review_actions",
    "pivot_rules",
    "avoid_list",
    "claim_boundaries",
    "abstention",
}


def load_json(path: Path, errors: list[str]) -> Any:
    if not path.is_file():
        errors.append(f"missing JSON artifact: {path.name}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"cannot parse {path.name}: {exc}")
        return None


def evidence_ids_from_registry(registry: Any) -> set[str]:
    if not isinstance(registry, list):
        return set()
    ids: set[str] = set()
    for item in registry:
        if isinstance(item, dict) and item.get("evidence_id"):
            ids.add(str(item["evidence_id"]))
    return ids


def evidence_ids_from_policy(policy_ir: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    cards = policy_ir.get("evidence_cards") or []
    if isinstance(cards, list):
        for item in cards:
            if isinstance(item, dict) and item.get("evidence_id"):
                ids.add(str(item["evidence_id"]))
    return ids


def mentioned_evidence_ids(text: str) -> set[str]:
    return set(re.findall(r"\bE[A-Z0-9_]*\b", text))


def verify_task_root(task_root: Path) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []

    policy_ir = load_json(task_root / "policy_ir.json", errors)
    registry = load_json(task_root / "evidence_registry.json", warnings)
    brief_path = task_root / "agent_brief.md"
    brief_text = brief_path.read_text(encoding="utf-8", errors="replace") if brief_path.is_file() else ""
    if not brief_text:
        errors.append("missing or empty agent_brief.md")

    if not isinstance(policy_ir, dict):
        policy_ir = {}
    missing = sorted(REQUIRED_POLICY_FIELDS - set(policy_ir))
    if missing:
        errors.append(f"policy_ir missing fields: {', '.join(missing)}")
    if policy_ir.get("contract_version") != CONTRACT_VERSION:
        errors.append(f"policy_ir contract_version must be {CONTRACT_VERSION}")
    if not isinstance(policy_ir.get("evidence_cards"), list):
        errors.append("policy_ir evidence_cards must be a list")
    if not isinstance(policy_ir.get("route_clusters"), list):
        errors.append("policy_ir route_clusters must be a list")
    if not isinstance(policy_ir.get("review_actions"), dict):
        errors.append("policy_ir review_actions must be an object")
    if not isinstance(policy_ir.get("abstention"), dict):
        errors.append("policy_ir abstention must be an object")

    policy_evidence_ids = evidence_ids_from_policy(policy_ir)
    registry_evidence_ids = evidence_ids_from_registry(registry)
    if registry_evidence_ids:
        missing_policy_ids = sorted(policy_evidence_ids - registry_evidence_ids)
        if missing_policy_ids:
            errors.append(f"policy_ir evidence_cards absent from evidence_registry: {', '.join(missing_policy_ids)}")

    route_clusters = policy_ir.get("route_clusters") if isinstance(policy_ir.get("route_clusters"), list) else []
    abstention = policy_ir.get("abstention") if isinstance(policy_ir.get("abstention"), dict) else {}
    no_strong_route = bool(abstention.get("no_strong_route_available"))
    if no_strong_route and route_clusters:
        errors.append("policy_ir abstains but route_clusters is non-empty")
    if not no_strong_route and not route_clusters:
        errors.append("policy_ir does not abstain but route_clusters is empty")

    for index, cluster in enumerate(route_clusters):
        if not isinstance(cluster, dict):
            errors.append(f"route_clusters[{index}] must be an object")
            continue
        family = str(cluster.get("family") or "").strip()
        if not family:
            errors.append(f"route_clusters[{index}] missing family")
        ids = cluster.get("supporting_evidence_ids")
        if not isinstance(ids, list):
            errors.append(f"route_clusters[{index}] supporting_evidence_ids must be a list")
            ids = []
        for evidence_id in ids:
            evidence_id = str(evidence_id)
            if evidence_id not in policy_evidence_ids and evidence_id not in registry_evidence_ids:
                errors.append(f"route_clusters[{index}] references unknown evidence id: {evidence_id}")

    generated = policy_ir.get("generated_artifacts") if isinstance(policy_ir.get("generated_artifacts"), dict) else {}
    expected_brief = generated.get("agent_brief")
    if expected_brief and Path(str(expected_brief)).name != "agent_brief.md":
        warnings.append(f"generated_artifacts.agent_brief is not agent_brief.md: {expected_brief}")
    if route_clusters and "policy_ir.json" not in brief_text:
        errors.append("agent_brief.md must mention policy_ir.json when policy_ir contains route clusters")

    brief_ids = mentioned_evidence_ids(brief_text)
    for cluster in route_clusters:
        if not isinstance(cluster, dict):
            continue
        cluster_ids = {str(item) for item in cluster.get("supporting_evidence_ids") or []}
        if cluster_ids and not (cluster_ids & brief_ids):
            errors.append(
                "agent_brief.md does not mention supporting evidence for route "
                f"{cluster.get('family', 'unknown')}: {', '.join(sorted(cluster_ids))}"
            )

    claim_boundaries = policy_ir.get("claim_boundaries") if isinstance(policy_ir.get("claim_boundaries"), list) else []
    if not any("endpoint" in str(item).lower() for item in claim_boundaries):
        errors.append("policy_ir claim_boundaries must include an endpoint-evidence limitation")

    return {
        "status": "ok" if not errors else "failed",
        "task_root": str(task_root),
        "errors": errors,
        "warnings": warnings,
        "policy_evidence_count": len(policy_evidence_ids),
        "registry_evidence_count": len(registry_evidence_ids),
        "route_cluster_count": len(route_clusters),
        "no_strong_route_available": no_strong_route,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args(argv[1:])
    result = verify_task_root(args.task_root)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
