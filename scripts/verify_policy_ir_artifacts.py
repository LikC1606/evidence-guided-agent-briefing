#!/usr/bin/env python3
"""Verify EGAB policy IR, evidence registry, and agent brief consistency."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.task_execution_contract import task_execution_contract_errors as check_task_execution_contract
except ModuleNotFoundError:
    from task_execution_contract import task_execution_contract_errors as check_task_execution_contract


CONTRACT_VERSION = "egab.policy_ir.v1"
EVIDENCE_MECHANISM_CARD_VERSION = "egab.evidence_mechanism_card.v1"
ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION = "egab.route_evidence_mechanism_binding.v1"
REQUIRED_POLICY_FIELDS = {
    "contract_version",
    "task",
    "evidence_cards",
    "evidence_mechanism_cards",
    "route_evidence_mechanism_bindings",
    "route_clusters",
    "review_actions",
    "pivot_rules",
    "avoid_list",
    "claim_boundaries",
    "abstention",
}
VALID_EVIDENCE_TYPES = {"support", "contradiction", "limitation", "implementation"}
VALID_PIVOT_CONDITION_TYPES = {"evaluator_rejection", "no_improvement", "budget_exhausted", "threshold", "manual"}
LEAKAGE_MARKERS = [
    "current ablation",
    "current control",
    "current treatment",
    "matched control",
    "control arm",
    "treatment arm",
    "treatment underperforms",
    "seed60",
    "seed61",
    "seed62",
    "seed63",
]
LM_STATIC_ROUTE_FAMILIES = {
    "attention_kv",
    "value_embedding_optimizer",
}
NO_BRIEF_FORBIDDEN_ARTIFACTS = [
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "agent_brief.md",
    "agent_brief_audit.md",
    "policy_ir.json",
    "evidence_registry.json",
]
DIAGNOSTIC_ARM_CONTRACTS = {
    "IRRELEVANT_BRIEF": {
        "required": ["irrelevant_brief.md"],
        "forbidden": ["agent_brief.md", "agent_brief_audit.md", "policy_ir.json", "evidence_registry.json", "memo_for_review.md", "reviewed_memo_v2.md", "search_only_brief.md"],
    },
    "SEARCH_ONLY": {
        "required": ["search_only_brief.md"],
        "forbidden": ["agent_brief.md", "agent_brief_audit.md", "policy_ir.json", "evidence_registry.json", "memo_for_review.md", "reviewed_memo_v2.md", "irrelevant_brief.md"],
    },
}
NON_LM_TASK_MARKERS = [
    "non-lm",
    "non lm",
    "non-language-model",
    "non language model",
    "not a language model",
    "protein binding",
    "binding affinity",
    "molecular property",
    "scaffold split",
    "tabular",
]
REFERENCE_CONTEXT_FILES = [
    "task_context.json",
    "task_contract.json",
    "benchmark_context.json",
    "BENCHMARK.md",
    "benchmark.md",
    "README.md",
    "EGAB_AGENT_BRIEF.md",
]
TASK_FAMILY_SIGNATURES = {
    "agent_failure_attribution": [
        "who&when",
        "who and when",
        "agent failure attribution",
        "responsible agent",
        "decisive error step",
        "step_accuracy_percent",
        "agent_accuracy_percent",
        "algorithm-generated",
        "hand-crafted",
        "a2p",
    ],
    "binary_classification_calibration": [
        "binary classification",
        "probability calibration",
        "isotonic",
        "platt",
        "net_benefit",
        "probability threshold",
        "subgroup-specific calibration",
    ],
}
SPECIFIC_METRIC_MARKERS = [
    "step_accuracy_percent",
    "agent_accuracy_percent",
    "net_benefit",
    "auroc",
    "auc",
    "f1_score",
    "perplexity",
    "rmse",
    "mae",
]
TASK_CONTEXT_COMPARE_FIELDS = [
    "task_objective",
    "benchmark",
    "metric",
    "budget",
    "task_regime",
    "allowed_edits",
    "forbidden_edits",
    "success_rule",
]
CONTEXT_TOKEN_STOPWORDS = {
    "and",
    "the",
    "for",
    "with",
    "from",
    "under",
    "same",
    "only",
    "task",
    "benchmark",
    "metric",
    "budget",
    "edits",
    "allowed",
    "forbidden",
    "higher",
    "better",
    "percent",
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
    return set(re.findall(r"\bE(?:\d[A-Za-z0-9_-]*|_[A-Za-z0-9_-]+)\b", text))


def contains_leakage_marker(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in LEAKAGE_MARKERS)


def context_text(value: Any) -> str:
    values: list[str] = []

    def collect(item: Any) -> None:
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


def read_reference_contexts(task_root: Path) -> list[dict[str, str]]:
    contexts: list[dict[str, str]] = []
    for name in REFERENCE_CONTEXT_FILES:
        path = task_root / name
        if not path.is_file():
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = raw
        if path.suffix.lower() == ".json":
            try:
                text = context_text(json.loads(raw))
            except json.JSONDecodeError:
                text = raw
        if text.strip():
            contexts.append({"path": name, "text": text})
    return contexts


def load_context_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def marker_hits(text: str, markers: list[str]) -> list[str]:
    lowered = text.lower()
    return [marker for marker in markers if marker.lower() in lowered]


def task_family_hits(text: str) -> dict[str, list[str]]:
    return {
        family: hits
        for family, markers in TASK_FAMILY_SIGNATURES.items()
        if len(hits := marker_hits(text, markers)) >= 2
    }


def metric_hits(text: str) -> set[str]:
    lowered = text.lower()
    hits: set[str] = set()
    for metric in SPECIFIC_METRIC_MARKERS:
        if re.search(rf"(?<![a-z0-9_]){re.escape(metric)}(?![a-z0-9_])", lowered):
            hits.add(metric)
    return hits


def context_field_tokens(value: Any) -> set[str]:
    text = context_text(value)
    return {
        token
        for token in re.findall(r"[a-z0-9_&.-]{3,}", text)
        if token not in CONTEXT_TOKEN_STOPWORDS
    }


def field_values_conflict(left: Any, right: Any) -> bool:
    left_text = context_text(left).strip()
    right_text = context_text(right).strip()
    if not left_text or not right_text:
        return False
    if left_text in right_text or right_text in left_text:
        return False
    left_tokens = context_field_tokens(left)
    right_tokens = context_field_tokens(right)
    if not left_tokens or not right_tokens:
        return False
    return left_tokens.isdisjoint(right_tokens)


def task_artifact_consistency_audit(task_root: Path, policy_ir: dict[str, Any], brief_text: str) -> tuple[dict[str, Any], list[str]]:
    contexts = read_reference_contexts(task_root)
    reference_text = "\n".join(item["text"] for item in contexts)
    policy_text = "\n".join(
        [
            str(policy_ir.get("task") or ""),
            context_text(policy_ir.get("task_context")),
            context_text(policy_ir.get("route_taxonomy")),
            context_text(policy_ir.get("coverage")),
            context_text(policy_ir.get("route_clusters")),
            brief_text,
        ]
    )

    errors: list[str] = []
    reference_families = task_family_hits(reference_text)
    policy_families = task_family_hits(policy_text)
    if reference_families and policy_families:
        reference_set = set(reference_families)
        policy_set = set(policy_families)
        if reference_set.isdisjoint(policy_set):
            errors.append(
                "task artifact consistency failed: reference task context indicates "
                + ", ".join(sorted(reference_set))
                + " but policy/brief indicates "
                + ", ".join(sorted(policy_set))
            )

    reference_metrics = metric_hits(reference_text)
    policy_metrics = metric_hits(policy_text)
    if reference_metrics and policy_metrics and reference_metrics.isdisjoint(policy_metrics):
        errors.append(
            "task artifact consistency failed: reference metric(s) "
            + ", ".join(sorted(reference_metrics))
            + " conflict with policy/brief metric(s) "
            + ", ".join(sorted(policy_metrics))
        )

    file_context = load_context_json(task_root / "task_context.json")
    embedded_context = policy_ir.get("task_context") if isinstance(policy_ir.get("task_context"), dict) else {}
    field_conflicts: list[str] = []
    if file_context and embedded_context:
        for field in TASK_CONTEXT_COMPARE_FIELDS:
            if field_values_conflict(file_context.get(field), embedded_context.get(field)):
                field_conflicts.append(field)
        for field in field_conflicts:
            errors.append(f"task artifact consistency failed: task_context.{field} conflicts with policy_ir.task_context.{field}")

    return {
        "present": bool(contexts or embedded_context),
        "reference_sources": [item["path"] for item in contexts],
        "reference_task_families": {key: value for key, value in sorted(reference_families.items())},
        "policy_task_families": {key: value for key, value in sorted(policy_families.items())},
        "reference_metrics": sorted(reference_metrics),
        "policy_metrics": sorted(policy_metrics),
        "field_conflicts": field_conflicts,
        "errors": errors,
    }, errors


def load_task_context(task_root: Path, policy_ir: dict[str, Any]) -> dict[str, Any]:
    policy_context = policy_ir.get("task_context")
    if isinstance(policy_context, dict):
        return policy_context
    path = task_root / "task_context.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"raw_text": path.read_text(encoding="utf-8", errors="replace")}
    return payload if isinstance(payload, dict) else {"raw_payload": payload}


def is_explicit_non_lm_task(task: str, task_context: dict[str, Any]) -> bool:
    text = " ".join([task, context_text(task_context)]).lower()
    return any(marker in text for marker in NON_LM_TASK_MARKERS)


def route_taxonomy_payload(policy_ir: dict[str, Any]) -> dict[str, Any]:
    taxonomy = policy_ir.get("route_taxonomy")
    if isinstance(taxonomy, dict):
        return taxonomy
    coverage = policy_ir.get("coverage")
    if isinstance(coverage, dict):
        nested = coverage.get("route_taxonomy")
        if isinstance(nested, dict):
            return nested
        return {
            "mode": coverage.get("taxonomy_mode"),
            "lm_domain_pack_used": coverage.get("lm_domain_pack_used"),
            "route_families": coverage.get("route_families"),
        }
    return {}


def route_cluster_families(route_clusters: list[Any]) -> list[str]:
    families = {
        str(cluster.get("family") or cluster.get("route_family") or "").strip()
        for cluster in route_clusters
        if isinstance(cluster, dict) and str(cluster.get("family") or cluster.get("route_family") or "").strip()
    }
    return sorted(families)


def normalize_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def route_cluster_has_transferable_mechanism(cluster: dict[str, Any]) -> bool:
    mechanisms = [item for item in normalize_strings(cluster.get("mechanisms")) if item != "task_specific_mechanism"]
    if not mechanisms:
        return False
    evidence_rows = cluster.get("mechanism_evidence")
    if not isinstance(evidence_rows, list) or not evidence_rows:
        return False
    for row in evidence_rows:
        if not isinstance(row, dict):
            continue
        mechanism = str(row.get("mechanism") or "").strip()
        if mechanism == "task_specific_mechanism":
            continue
        if mechanism and mechanism not in mechanisms:
            continue
        evidence = row.get("evidence")
        if row.get("support_level") in {"explicit_route_family_spec", "reviewed_memo_and_task_context"}:
            return True
        if isinstance(evidence, list) and bool(evidence):
            return True
    return False


def route_mechanism_audit(route_clusters: list[Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    valid_clusters = [cluster for cluster in route_clusters if isinstance(cluster, dict)]
    for index, cluster in enumerate(valid_clusters):
        family = str(cluster.get("family") or cluster.get("route_family") or f"route_clusters[{index}]").strip()
        mechanisms = normalize_strings(cluster.get("mechanisms"))
        mechanism_evidence = cluster.get("mechanism_evidence")
        transferable = route_cluster_has_transferable_mechanism(cluster)
        rows.append(
            {
                "index": index,
                "family": family,
                "mechanisms": mechanisms,
                "mechanism_evidence_count": len(mechanism_evidence) if isinstance(mechanism_evidence, list) else 0,
                "transferable_mechanism_present": transferable,
            }
        )
        if not mechanisms:
            errors.append(f"route_clusters[{index}] must declare mechanisms")
        if not isinstance(mechanism_evidence, list) or not mechanism_evidence:
            errors.append(f"route_clusters[{index}] must include mechanism_evidence")
        if mechanisms and not transferable:
            errors.append(f"route_clusters[{index}] lacks transferable mechanism evidence")
    return {
        "route_count": len(valid_clusters),
        "routes": rows,
        "transferable_route_count": sum(1 for row in rows if row["transferable_mechanism_present"]),
        "errors": errors,
    }, errors


def verify_evidence_mechanism_cards(policy_ir: dict[str, Any], errors: list[str]) -> None:
    cards = policy_ir.get("evidence_mechanism_cards")
    if not isinstance(cards, list):
        errors.append("policy_ir evidence_mechanism_cards must be a list")
        return
    selected_ids = evidence_ids_from_policy(policy_ir)
    mechanism_ids: set[str] = set()
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            errors.append(f"evidence_mechanism_cards[{index}] must be an object")
            continue
        evidence_id = str(card.get("evidence_id") or "").strip()
        if not evidence_id:
            errors.append(f"evidence_mechanism_cards[{index}] missing evidence_id")
        else:
            mechanism_ids.add(evidence_id)
        if card.get("contract_version") != EVIDENCE_MECHANISM_CARD_VERSION:
            errors.append(f"evidence_mechanism_cards[{index}] contract_version must be {EVIDENCE_MECHANISM_CARD_VERSION}")
        et = str(card.get("evidence_type") or "").strip()
        if et and et not in VALID_EVIDENCE_TYPES:
            errors.append(f"evidence_mechanism_cards[{index}] has invalid evidence_type '{et}' (use: {sorted(VALID_EVIDENCE_TYPES)})")
        if not normalize_strings(card.get("mechanisms")):
            errors.append(f"evidence_mechanism_cards[{index}] missing mechanisms")
        mechanism_evidence = card.get("mechanism_evidence")
        if not isinstance(mechanism_evidence, list) or not mechanism_evidence:
            errors.append(f"evidence_mechanism_cards[{index}] missing mechanism_evidence")
        if not normalize_strings(card.get("applicability_conditions")):
            errors.append(f"evidence_mechanism_cards[{index}] missing applicability_conditions")
        for field in ["metric_hypothesis", "edit_surface_hint", "claim_boundary"]:
            if not str(card.get(field) or "").strip():
                errors.append(f"evidence_mechanism_cards[{index}] missing {field}")
        if not normalize_strings(card.get("failure_conditions")):
            errors.append(f"evidence_mechanism_cards[{index}] missing failure_conditions")
    missing = sorted(selected_ids - mechanism_ids)
    if missing:
        errors.append(f"policy_ir evidence_cards missing evidence_mechanism_cards: {', '.join(missing)}")


def verify_route_evidence_mechanism_bindings(policy_ir: dict[str, Any], errors: list[str]) -> None:
    bindings = policy_ir.get("route_evidence_mechanism_bindings")
    if not isinstance(bindings, list):
        errors.append("policy_ir route_evidence_mechanism_bindings must be a list")
        return
    route_clusters = policy_ir.get("route_clusters") if isinstance(policy_ir.get("route_clusters"), list) else []
    by_route_id = {str(binding.get("route_id") or ""): binding for binding in bindings if isinstance(binding, dict)}
    by_family = {str(binding.get("family") or ""): binding for binding in bindings if isinstance(binding, dict)}
    for index, binding in enumerate(bindings):
        if not isinstance(binding, dict):
            errors.append(f"route_evidence_mechanism_bindings[{index}] must be an object")
            continue
        if binding.get("contract_version") != ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION:
            errors.append(f"route_evidence_mechanism_bindings[{index}] contract_version must be {ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION}")
        if binding.get("status") != "ok":
            errors.append(f"route_evidence_mechanism_bindings[{index}] status must be ok")
        if not normalize_strings(binding.get("linked_mechanisms")):
            errors.append(f"route_evidence_mechanism_bindings[{index}] missing linked_mechanisms")
        links = binding.get("evidence_links")
        if not isinstance(links, list) or not links:
            errors.append(f"route_evidence_mechanism_bindings[{index}] missing evidence_links")
            continue
        for link_index, link in enumerate(links):
            if not isinstance(link, dict):
                errors.append(f"route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] must be an object")
                continue
            if link.get("status") != "linked":
                errors.append(f"route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] status must be linked")
            if not str(link.get("evidence_id") or "").strip():
                errors.append(f"route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] missing evidence_id")
            if not normalize_strings(link.get("mechanisms")):
                errors.append(f"route_evidence_mechanism_bindings[{index}].evidence_links[{link_index}] missing mechanisms")
    for route_index, cluster in enumerate(route_clusters):
        if not isinstance(cluster, dict):
            continue
        route_id = str(cluster.get("route_id") or f"{cluster.get('family', 'unknown')}_{route_index}")
        family = str(cluster.get("family") or "")
        binding = by_route_id.get(route_id) or by_family.get(family)
        if not binding:
            errors.append(f"route_clusters[{route_index}] missing route_evidence_mechanism_binding")
            continue
        evidence_ids = set(normalize_strings(cluster.get("supporting_evidence_ids")))
        bound_ids = set(normalize_strings(binding.get("supporting_evidence_ids")))
        if evidence_ids - bound_ids:
            errors.append(f"route_clusters[{route_index}] binding missing evidence ids: {', '.join(sorted(evidence_ids - bound_ids))}")


def load_arm_manifest(task_root: Path, arm: str, warnings: list[str]) -> dict[str, Any]:
    path = task_root / "arm_artifacts" / arm / "mount_manifest.json"
    if not path.is_file():
        return {}
    payload = load_json(path, warnings)
    return payload if isinstance(payload, dict) else {}


def required_mount_files_present(arm: str, mount_files: list[str], required: list[str], errors: list[str]) -> None:
    for name in required:
        if name not in mount_files:
            errors.append(f"{arm} mount_manifest.json must include {name} in mount_files")


def forbidden_mount_files_absent(arm: str, mount_files: list[str], forbidden: list[str], errors: list[str]) -> None:
    for name in forbidden:
        if name in mount_files:
            errors.append(f"{arm} mount_manifest.json must not mount {name}")


def arm_manifest_schema_audit(task_root: Path, warnings: list[str]) -> tuple[dict[str, Any], list[str]]:
    arm_root = task_root / "arm_artifacts"
    if not arm_root.exists():
        return {"present": False, "errors": []}, []

    errors: list[str] = []
    manifests: dict[str, Any] = {}
    bundle_hashes: dict[str, str] = {}

    no_brief_path = arm_root / "NO_BRIEF" / "empty_artifact_declaration.json"
    no_brief = load_json(no_brief_path, errors)
    if isinstance(no_brief, dict):
        manifests["NO_BRIEF"] = {"path": str(no_brief_path), "arm": no_brief.get("arm")}
        no_brief_hash = str(no_brief.get("artifact_bundle_hash") or "").strip()
        bundle_hashes["NO_BRIEF"] = no_brief_hash
        if no_brief.get("arm") != "NO_BRIEF":
            errors.append("NO_BRIEF empty_artifact_declaration.json must declare arm=NO_BRIEF")
        if no_brief_hash != "NO_ARTIFACTS":
            errors.append("NO_BRIEF empty_artifact_declaration.json artifact_bundle_hash must be NO_ARTIFACTS")
        if no_brief.get("mount_allowed") is not False:
            errors.append("NO_BRIEF empty_artifact_declaration.json must set mount_allowed=false")
        forbidden = no_brief.get("forbidden_artifacts")
        if not isinstance(forbidden, list) or not all(isinstance(item, str) and item for item in forbidden):
            errors.append("NO_BRIEF empty_artifact_declaration.json forbidden_artifacts must be a non-empty string list")
        else:
            missing = sorted(set(NO_BRIEF_FORBIDDEN_ARTIFACTS) - set(forbidden))
            if missing:
                errors.append("NO_BRIEF empty_artifact_declaration.json missing forbidden artifacts: " + ", ".join(missing))
    else:
        errors.append("NO_BRIEF empty_artifact_declaration.json must be an object")

    for arm in ("FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"):
        manifest_path = arm_root / arm / "mount_manifest.json"
        manifest = load_json(manifest_path, errors)
        if not isinstance(manifest, dict):
            errors.append(f"{arm} mount_manifest.json must be an object")
            continue
        manifests[arm] = {"path": str(manifest_path), "arm": manifest.get("arm")}
        mount_files = manifest.get("mount_files")
        mount_files = [str(item) for item in mount_files] if isinstance(mount_files, list) else []
        if manifest.get("arm") != arm:
            errors.append(f"{arm} mount_manifest.json must declare arm={arm}")
        if not mount_files:
            errors.append(f"{arm} mount_manifest.json must include non-empty mount_files")
        bundle_hash = str(manifest.get("artifact_bundle_hash") or "").strip()
        bundle_hashes[arm] = bundle_hash
        if not bundle_hash.startswith("sha256:"):
            errors.append(f"{arm} mount_manifest.json must include sha256 artifact_bundle_hash")
        if not isinstance(manifest.get("evidence_fingerprint"), str) or not manifest.get("evidence_fingerprint", "").strip():
            errors.append(f"{arm} mount_manifest.json must include non-empty evidence_fingerprint")
        if not isinstance(manifest.get("evidence_content_rule"), str) or not manifest.get("evidence_content_rule", "").strip():
            errors.append(f"{arm} mount_manifest.json must include evidence_content_rule")
        if arm == "FREE_TEXT_BRIEF":
            if manifest.get("policy_ir_mounted") is not False:
                errors.append("FREE_TEXT_BRIEF mount_manifest.json must set policy_ir_mounted=false")
            if manifest.get("verified_policy_mounted") is not False:
                errors.append("FREE_TEXT_BRIEF mount_manifest.json must set verified_policy_mounted=false")
            required_mount_files_present(arm, mount_files, ["free_text_brief.md"], errors)
            forbidden_mount_files_absent(arm, mount_files, ["agent_brief.md", "agent_brief_audit.md", "policy_ir.json", "evidence_registry.json"], errors)
        if arm == "VERIFIED_POLICY_BRIEF":
            if manifest.get("policy_ir_mounted") is not True:
                errors.append("VERIFIED_POLICY_BRIEF mount_manifest.json must set policy_ir_mounted=true")
            if manifest.get("verified_policy_mounted") is not True:
                errors.append("VERIFIED_POLICY_BRIEF mount_manifest.json must set verified_policy_mounted=true")
            required_mount_files_present(arm, mount_files, ["agent_brief.md", "policy_ir.json"], errors)

    return {"present": True, "manifests": manifests, "bundle_hashes": bundle_hashes, "errors": errors}, errors


def evidence_pool_audit(task_root: Path, warnings: list[str]) -> tuple[dict[str, Any], list[str]]:
    free_text = load_arm_manifest(task_root, "FREE_TEXT_BRIEF", warnings)
    verified = load_arm_manifest(task_root, "VERIFIED_POLICY_BRIEF", warnings)
    if not free_text and not verified:
        return {
            "present": False,
            "free_text_arm": "FREE_TEXT_BRIEF",
            "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
            "fingerprints_match": None,
        }, []

    errors: list[str] = []
    free_fingerprint = str(free_text.get("evidence_fingerprint") or "").strip()
    verified_fingerprint = str(verified.get("evidence_fingerprint") or "").strip()
    if not free_text:
        errors.append("missing FREE_TEXT_BRIEF mount_manifest.json for evidence fingerprint audit")
    if not verified:
        errors.append("missing VERIFIED_POLICY_BRIEF mount_manifest.json for evidence fingerprint audit")
    if free_text and free_text.get("arm") != "FREE_TEXT_BRIEF":
        errors.append("FREE_TEXT_BRIEF mount_manifest.json has wrong arm")
    if verified and verified.get("arm") != "VERIFIED_POLICY_BRIEF":
        errors.append("VERIFIED_POLICY_BRIEF mount_manifest.json has wrong arm")
    if free_text and not free_fingerprint:
        errors.append("FREE_TEXT_BRIEF mount_manifest.json missing evidence_fingerprint")
    if verified and not verified_fingerprint:
        errors.append("VERIFIED_POLICY_BRIEF mount_manifest.json missing evidence_fingerprint")
    fingerprints_match = bool(free_fingerprint and verified_fingerprint and free_fingerprint == verified_fingerprint)
    if free_fingerprint and verified_fingerprint and not fingerprints_match:
        errors.append("FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF evidence fingerprint mismatch")
    return {
        "present": True,
        "free_text_arm": "FREE_TEXT_BRIEF",
        "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
        "free_text_fingerprint": free_fingerprint,
        "verified_policy_fingerprint": verified_fingerprint,
        "fingerprints_match": fingerprints_match,
        "errors": errors,
    }, errors


def no_brief_isolation_audit(task_root: Path, warnings: list[str]) -> tuple[dict[str, Any], list[str]]:
    no_brief_dir = task_root / "arm_artifacts" / "NO_BRIEF"
    declaration_path = no_brief_dir / "empty_artifact_declaration.json"
    if not no_brief_dir.exists():
        return {
            "present": False,
            "arm": "NO_BRIEF",
            "contaminating_artifacts": [],
        }, []
    errors: list[str] = []
    declaration = load_json(declaration_path, errors)
    declaration = declaration if isinstance(declaration, dict) else {}
    if declaration.get("arm") != "NO_BRIEF":
        errors.append("NO_BRIEF empty_artifact_declaration.json has wrong arm")
    if declaration.get("mount_allowed") is not False:
        errors.append("NO_BRIEF empty_artifact_declaration.json must set mount_allowed=false")
    forbidden = declaration.get("forbidden_artifacts")
    forbidden_names = [str(item) for item in forbidden] if isinstance(forbidden, list) else list(NO_BRIEF_FORBIDDEN_ARTIFACTS)
    if not forbidden_names:
        errors.append("NO_BRIEF empty_artifact_declaration.json must list forbidden_artifacts")
        forbidden_names = list(NO_BRIEF_FORBIDDEN_ARTIFACTS)
    contaminating = sorted(name for name in forbidden_names if (no_brief_dir / name).exists())
    for name in contaminating:
        errors.append(f"NO_BRIEF arm contains forbidden EGAB artifact: {name}")
    return {
        "present": True,
        "arm": "NO_BRIEF",
        "mount_allowed": declaration.get("mount_allowed"),
        "forbidden_artifacts": forbidden_names,
        "contaminating_artifacts": contaminating,
        "errors": errors,
    }, errors


def diagnostic_arm_audit(task_root: Path, warnings: list[str]) -> tuple[dict[str, Any], list[str]]:
    arm_root = task_root / "arm_artifacts"
    if not arm_root.exists():
        return {"present": False, "arms": []}, []

    present_arms = [arm for arm in DIAGNOSTIC_ARM_CONTRACTS if (arm_root / arm).exists()]
    if not present_arms:
        return {"present": False, "arms": []}, []

    errors: list[str] = []
    manifests: dict[str, Any] = {}
    for arm in present_arms:
        arm_dir = arm_root / arm
        manifest_path = arm_dir / "mount_manifest.json"
        manifest = load_json(manifest_path, errors)
        if not isinstance(manifest, dict):
            errors.append(f"{arm} mount_manifest.json must be an object")
            continue
        manifests[arm] = {"path": str(manifest_path), "arm": manifest.get("arm")}
        mount_files = manifest.get("mount_files")
        mount_files = [str(item) for item in mount_files] if isinstance(mount_files, list) else []
        if manifest.get("arm") != arm:
            errors.append(f"{arm} mount_manifest.json must declare arm={arm}")
        if manifest.get("diagnostic_arm") is not True:
            errors.append(f"{arm} mount_manifest.json must set diagnostic_arm=true")
        if manifest.get("policy_ir_mounted") is not False:
            errors.append(f"{arm} mount_manifest.json must set policy_ir_mounted=false")
        if manifest.get("verified_policy_mounted") is not False:
            errors.append(f"{arm} mount_manifest.json must set verified_policy_mounted=false")
        if manifest.get("reviewed_memo_mounted") is not False:
            errors.append(f"{arm} mount_manifest.json must set reviewed_memo_mounted=false")
        bundle_hash = str(manifest.get("artifact_bundle_hash") or "").strip()
        if not bundle_hash.startswith("sha256:"):
            errors.append(f"{arm} mount_manifest.json must include sha256 artifact_bundle_hash")
        for name in DIAGNOSTIC_ARM_CONTRACTS[arm]["required"]:
            if name not in mount_files:
                errors.append(f"{arm} mount_manifest.json must include {name} in mount_files")
            if not (arm_dir / name).is_file():
                errors.append(f"{arm} mounted file is missing: {name}")
        for name in DIAGNOSTIC_ARM_CONTRACTS[arm]["forbidden"]:
            if name in mount_files:
                errors.append(f"{arm} mount_manifest.json must not mount {name}")
            if (arm_dir / name).exists():
                errors.append(f"{arm} arm contains forbidden diagnostic artifact: {name}")
        if arm == "IRRELEVANT_BRIEF" and manifest.get("task_relevance") != "intentionally_irrelevant":
            errors.append("IRRELEVANT_BRIEF mount_manifest.json must set task_relevance=intentionally_irrelevant")
        if arm == "SEARCH_ONLY":
            if not isinstance(manifest.get("evidence_fingerprint"), str) or not manifest.get("evidence_fingerprint", "").strip():
                errors.append("SEARCH_ONLY mount_manifest.json must include non-empty evidence_fingerprint")
            if not isinstance(manifest.get("evidence_content_rule"), str) or not manifest.get("evidence_content_rule", "").strip():
                errors.append("SEARCH_ONLY mount_manifest.json must include evidence_content_rule")

    return {"present": True, "arms": present_arms, "manifests": manifests, "errors": errors}, errors


def verify_task_root(task_root: Path, include_arm_artifacts: bool = True) -> dict[str, Any]:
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
    verify_evidence_mechanism_cards(policy_ir, errors)
    verify_route_evidence_mechanism_bindings(policy_ir, errors)
    if not isinstance(policy_ir.get("route_clusters"), list):
        errors.append("policy_ir route_clusters must be a list")
    if not isinstance(policy_ir.get("review_actions"), dict):
        errors.append("policy_ir review_actions must be an object")
    if not isinstance(policy_ir.get("abstention"), dict):
        errors.append("policy_ir abstention must be an object")

    # -- Enhanced verification: evidence type validation --
    evidence_cards_list = policy_ir.get("evidence_cards") or []
    if isinstance(evidence_cards_list, list):
        for idx, card in enumerate(evidence_cards_list):
            if not isinstance(card, dict):
                continue
            et = str(card.get("evidence_type") or "").strip()
            if et and et not in VALID_EVIDENCE_TYPES:
                errors.append(f"evidence_cards[{idx}] has invalid evidence_type '{et}' (use: {sorted(VALID_EVIDENCE_TYPES)})")

    # -- Enhanced verification: pivot rule semantics --
    pivots = policy_ir.get("pivot_rules") or []
    route_clusters_raw = policy_ir.get("route_clusters") or []
    if isinstance(pivots, list) and isinstance(route_clusters_raw, list):
        route_families_for_pivot = sorted({
            str(cluster.get("family") or "").strip()
            for cluster in route_clusters_raw
            if isinstance(cluster, dict) and str(cluster.get("family") or "").strip()
        })
        pivot_from_set: set[str] = set()
        for idx_p, p in enumerate(pivots):
            if not isinstance(p, dict):
                # string entries are legacy compatible
                continue
            from_r = str(p.get("from_route") or "").strip()
            to_r = str(p.get("to_route") or "").strip()
            condition = p.get("condition")
            if not from_r:
                errors.append(f"pivot_rules[{idx_p}] missing from_route")
            if not to_r:
                errors.append(f"pivot_rules[{idx_p}] missing to_route")
            if from_r and to_r and from_r == to_r and to_r != "abstain":
                errors.append(f"pivot_rules[{idx_p}] self-loop: {from_r}->{to_r}")
            if not isinstance(condition, dict):
                errors.append(f"pivot_rules[{idx_p}] condition must be an object")
            else:
                cond_type = str(condition.get("type") or "").strip()
                if cond_type not in VALID_PIVOT_CONDITION_TYPES:
                    errors.append(f"pivot_rules[{idx_p}] has unknown condition.type '{cond_type}' (use: {sorted(VALID_PIVOT_CONDITION_TYPES)})")
            pivot_from_set.add(from_r)

        # Every route except the last should have a pivot defined
        sorted_routes = sorted(
            [(cluster.get("priority") or 999,
              str(cluster.get("family") or "").strip())
             for cluster in route_clusters_raw
             if isinstance(cluster, dict) and str(cluster.get("family") or "").strip()]
        )
        for _, fam in sorted_routes[:-1]:
            if fam not in pivot_from_set:
                errors.append(f"route '{fam}' has no pivot rule — every non-last route needs a pivot")

    # -- Enhanced: route priority uniqueness --
    if isinstance(route_clusters_raw, list) and route_clusters_raw:
        priorities: list[int] = []
        for idx_r, cluster in enumerate(route_clusters_raw):
            if not isinstance(cluster, dict):
                continue
            prio = cluster.get("priority")
            if isinstance(prio, int) and prio >= 1:
                priorities.append(prio)
            # priority is optional for backward compat
        # priority uniqueness is recommended but not required for backward compat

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
    mechanism_audit, mechanism_errors = route_mechanism_audit(route_clusters)
    if not no_strong_route:
        errors.extend(mechanism_errors)

    generated = policy_ir.get("generated_artifacts") if isinstance(policy_ir.get("generated_artifacts"), dict) else {}
    expected_brief = generated.get("agent_brief")
    if expected_brief and Path(str(expected_brief)).name != "agent_brief.md":
        errors.append(f"generated_artifacts.agent_brief must be agent_brief.md, got: {expected_brief}")
    if route_clusters and "policy_ir.json" not in brief_text:
        errors.append("agent_brief.md must mention policy_ir.json when policy_ir contains route clusters")
    if no_strong_route and "## Strong route plan" in brief_text and "`no_strong_route_available`" not in brief_text:
        errors.append("policy_ir abstains but agent_brief.md contains a Strong route plan without `no_strong_route_available`")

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

    local_feedback = policy_ir.get("local_feedback") if isinstance(policy_ir.get("local_feedback"), dict) else {}
    if local_feedback and local_feedback.get("present") and not local_feedback.get("leakage_safe"):
        feedback_summary = str(local_feedback.get("summary") or "")
        if contains_leakage_marker(feedback_summary) or contains_leakage_marker(brief_text):
            errors.append("current ablation or matched-control feedback appears in an unverified treatment artifact")

    task_context = load_task_context(task_root, policy_ir)
    taxonomy = route_taxonomy_payload(policy_ir)
    taxonomy_mode = str(taxonomy.get("mode") or "").strip()
    lm_domain_pack_used = taxonomy.get("lm_domain_pack_used") is True or taxonomy_mode == "lm_static_pack"
    route_families = route_cluster_families(route_clusters)
    explicit_non_lm_task = is_explicit_non_lm_task(str(policy_ir.get("task") or ""), task_context)
    taxonomy_errors: list[str] = []
    if explicit_non_lm_task:
        if lm_domain_pack_used:
            taxonomy_errors.append("route taxonomy uses LM static pack for an explicit non-LM task")
        lm_specific_families = sorted(set(route_families) & LM_STATIC_ROUTE_FAMILIES)
        if lm_specific_families:
            taxonomy_errors.append(
                "route taxonomy includes LM-specific route families for an explicit non-LM task: "
                + ", ".join(lm_specific_families)
            )
    errors.extend(taxonomy_errors)
    task_consistency, task_consistency_errors = task_artifact_consistency_audit(task_root, policy_ir, brief_text)
    errors.extend(task_consistency_errors)
    task_execution_contract = (
        policy_ir.get("task_execution_contract")
        if isinstance(policy_ir.get("task_execution_contract"), dict)
        else {}
    )
    task_execution_errors = check_task_execution_contract(task_execution_contract, brief_text)
    errors.extend(task_execution_errors)
    if include_arm_artifacts:
        evidence_pool, evidence_pool_errors = evidence_pool_audit(task_root, warnings)
        errors.extend(evidence_pool_errors)
        no_brief_isolation, no_brief_errors = no_brief_isolation_audit(task_root, warnings)
        errors.extend(no_brief_errors)
        arm_manifest_schema, arm_manifest_errors = arm_manifest_schema_audit(task_root, warnings)
        errors.extend(arm_manifest_errors)
        diagnostic_arms, diagnostic_arm_errors = diagnostic_arm_audit(task_root, warnings)
        errors.extend(diagnostic_arm_errors)
    else:
        evidence_pool, evidence_pool_errors = {"present": False, "skipped": True, "errors": []}, []
        no_brief_isolation, no_brief_errors = {"present": False, "skipped": True, "errors": []}, []
        arm_manifest_schema, arm_manifest_errors = {"present": False, "skipped": True, "errors": []}, []
        diagnostic_arms, diagnostic_arm_errors = {"present": False, "skipped": True, "errors": []}, []
    taxonomy_summary = {
        "mode": taxonomy_mode or "unknown",
        "lm_domain_pack_used": lm_domain_pack_used,
        "explicit_non_lm_task": explicit_non_lm_task,
        "route_families": route_families,
        "declared_route_family_count": len(taxonomy.get("route_families") or {}) if isinstance(taxonomy.get("route_families"), dict) else 0,
        "errors": taxonomy_errors,
    }

    return {
        "status": "ok" if not errors else "failed",
        "task_root": str(task_root),
        "errors": errors,
        "warnings": warnings,
        "policy_evidence_count": len(policy_evidence_ids),
        "registry_evidence_count": len(registry_evidence_ids),
        "route_cluster_count": len(route_clusters),
        "no_strong_route_available": no_strong_route,
        "no_brief_isolation_status": "ok" if not no_brief_errors else "failed",
        "no_brief_isolation": no_brief_isolation,
        "arm_manifest_schema_status": "ok" if not arm_manifest_errors else "failed",
        "arm_manifest_schema": arm_manifest_schema,
        "diagnostic_arm_status": "ok" if not diagnostic_arm_errors else "failed",
        "diagnostic_arms": diagnostic_arms,
        "evidence_pool_status": "ok" if not evidence_pool_errors else "failed",
        "evidence_pool": evidence_pool,
        "route_taxonomy_status": "ok" if not taxonomy_errors else "failed",
        "route_taxonomy": taxonomy_summary,
        "task_artifact_consistency_status": "ok" if not task_consistency_errors else "failed",
        "task_artifact_consistency": task_consistency,
        "task_execution_contract_status": "ok" if not task_execution_errors else "failed",
        "task_execution_contract": {
            "present": bool(task_execution_contract),
            "status": task_execution_contract.get("status") if isinstance(task_execution_contract, dict) else "",
            "errors": task_execution_errors,
        },
        "route_mechanism_status": "ok" if no_strong_route or not mechanism_errors else "failed",
        "route_mechanisms": mechanism_audit,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args(argv[1:])
    result = verify_task_root(args.task_root)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


def verify_ekb_integration(task_root: Path) -> dict[str, Any]:
    """Validate EKB trace and ekb.db artifacts."""
    errors: list[str] = []
    ekb_db = task_root / "ekb.db"
    ekb_trace = task_root / "ekb_trace.json"

    if not ekb_trace.exists():
        errors.append(f"ekb_trace.json missing: {ekb_trace}")
    else:
        try:
            trace_data = json.loads(ekb_trace.read_text(encoding="utf-8"))
            if not isinstance(trace_data, dict):
                errors.append("ekb_trace.json must be a JSON object")
            else:
                if "scored_at" not in trace_data:
                    errors.append("ekb_trace.json missing 'scored_at' timestamp")
                if "pipeline_label" not in trace_data:
                    errors.append("ekb_trace.json missing 'pipeline_label'")
                if "evidence_scores" not in trace_data:
                    errors.append("ekb_trace.json missing 'evidence_scores' array")
                elif not isinstance(trace_data.get("evidence_scores"), list):
                    errors.append("ekb_trace.json 'evidence_scores' must be an array")
                if "calibration" not in trace_data:
                    errors.append("ekb_trace.json missing 'calibration' object")
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"ekb_trace.json parse error: {exc}")

    if not ekb_db.exists():
        errors.append(f"ekb.db missing: {ekb_db}")

    return {"status": "ok" if not errors else "failed", "errors": errors, "ekb_db_path": str(ekb_db), "ekb_trace_path": str(ekb_trace)}


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
