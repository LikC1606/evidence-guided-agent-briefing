#!/usr/bin/env python3
"""Verify EGAB policy IR, evidence registry, and agent brief consistency."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.decision_protocol import (
    flattened_protocol_rules,
    validate_policy_ir_v2,
    validate_policy_ir_v3,
)


CONTRACT_VERSION = "egab.policy_ir.v1"
CONTRACT_VERSIONS = {CONTRACT_VERSION, "egab.policy_ir.v2", "egab.policy_ir.v3"}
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
PROTOCOL_LEAKAGE_MARKERS = [
    "hidden label",
    "private metric",
    "calibration outcome",
    "selected benchmark identity",
]
LM_STATIC_ROUTE_FAMILIES = {
    "attention_kv",
    "value_embedding_optimizer",
}
NO_BRIEF_FORBIDDEN_ARTIFACTS = [
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "agent_brief.md",
    "policy_ir.json",
    "evidence_registry.json",
]
DIAGNOSTIC_ARM_CONTRACTS = {
    "IRRELEVANT_BRIEF": {
        "required": ["irrelevant_brief.md"],
        "forbidden": ["agent_brief.md", "policy_ir.json", "evidence_registry.json", "memo_for_review.md", "reviewed_memo_v2.md", "search_only_brief.md"],
    },
    "SEARCH_ONLY": {
        "required": ["search_only_brief.md"],
        "forbidden": ["agent_brief.md", "policy_ir.json", "evidence_registry.json", "memo_for_review.md", "reviewed_memo_v2.md", "irrelevant_brief.md"],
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
            forbidden_mount_files_absent(arm, mount_files, ["agent_brief.md", "policy_ir.json", "evidence_registry.json"], errors)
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
    free_tokens = free_text.get("token_count")
    verified_tokens = verified.get("token_count")
    token_difference_ratio: float | None = None
    if free_tokens is not None or verified_tokens is not None:
        if type(free_tokens) is not int or free_tokens <= 0:
            errors.append("FREE_TEXT_BRIEF mount_manifest.json must include a positive integer token_count")
        if type(verified_tokens) is not int or verified_tokens <= 0:
            errors.append("VERIFIED_POLICY_BRIEF mount_manifest.json must include a positive integer token_count")
        if type(free_tokens) is int and type(verified_tokens) is int and verified_tokens > 0:
            token_difference_ratio = abs(free_tokens - verified_tokens) / verified_tokens
            if token_difference_ratio > 0.05:
                errors.append("FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF token counts differ by more than 5%")
    return {
        "present": True,
        "free_text_arm": "FREE_TEXT_BRIEF",
        "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
        "free_text_fingerprint": free_fingerprint,
        "verified_policy_fingerprint": verified_fingerprint,
        "fingerprints_match": fingerprints_match,
        "free_text_token_count": free_tokens,
        "verified_policy_token_count": verified_tokens,
        "token_difference_ratio": token_difference_ratio,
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
    contract_version = policy_ir.get("contract_version")
    if contract_version not in CONTRACT_VERSIONS:
        errors.append(
            "policy_ir contract_version must be egab.policy_ir.v1, "
            "egab.policy_ir.v2, or egab.policy_ir.v3"
        )
    if not isinstance(policy_ir.get("evidence_cards"), list):
        errors.append("policy_ir evidence_cards must be a list")
    if not isinstance(policy_ir.get("route_clusters"), list):
        errors.append("policy_ir route_clusters must be a list")
    if not isinstance(policy_ir.get("review_actions"), dict):
        errors.append("policy_ir review_actions must be an object")
    if not isinstance(policy_ir.get("abstention"), dict):
        errors.append("policy_ir abstention must be an object")
    if contract_version in {"egab.policy_ir.v2", "egab.policy_ir.v3"}:
        semantic_findings = (
            validate_policy_ir_v3(policy_ir)
            if contract_version == "egab.policy_ir.v3"
            else validate_policy_ir_v2(policy_ir)
        )
        errors.extend(
            str(row.get("message") or row.get("code")) for row in semantic_findings
        )
        protocol = policy_ir.get("decision_protocol")
        for rule in flattened_protocol_rules(protocol):
            rule_id = str(rule.get("rule_id") or "")
            instruction = str(rule.get("instruction") or rule.get("check") or "")
            if rule_id and brief_text.count(f"`{rule_id}`") != 1:
                errors.append(
                    f"protocol rule {rule_id} must appear exactly once in agent_brief.md"
                )
            if instruction and brief_text.count(instruction) != 1:
                errors.append(
                    f"protocol instruction {rule_id} must appear exactly once in agent_brief.md"
                )
        protocol_heading = brief_text.find("## Decision Protocol")
        task_heading = brief_text.find("## Task objective")
        if protocol_heading < 0 or task_heading < 0 or protocol_heading > task_heading:
            errors.append("agent_brief.md must place Decision Protocol before Task objective")
        protocol_text = json.dumps(protocol, ensure_ascii=False).lower()
        if any(marker in protocol_text for marker in PROTOCOL_LEAKAGE_MARKERS):
            errors.append("decision_protocol contains private or calibration leakage")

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
    evidence_pool, evidence_pool_errors = evidence_pool_audit(task_root, warnings)
    errors.extend(evidence_pool_errors)
    no_brief_isolation, no_brief_errors = no_brief_isolation_audit(task_root, warnings)
    errors.extend(no_brief_errors)
    arm_manifest_schema, arm_manifest_errors = arm_manifest_schema_audit(task_root, warnings)
    errors.extend(arm_manifest_errors)
    diagnostic_arms, diagnostic_arm_errors = diagnostic_arm_audit(task_root, warnings)
    errors.extend(diagnostic_arm_errors)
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
        "contract_version": str(contract_version or ""),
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
