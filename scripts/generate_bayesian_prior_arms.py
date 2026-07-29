#!/usr/bin/env python3
"""Generate PriorBench-v5 arms with a shared likelihood and two Beta bases."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.generate_fixed_prior_arms import build_compact_evidence_packet
from scripts.generate_predictive_prior_arms import (
    MAX_STARTUP_KNOWLEDGE_BYTES,
    _compact_packet_projection,
)
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.priorbench_v5_bayes import validate_bayesian_update_audit
from scripts.reference_class_predictive_prior import (
    build_predictive_prior_card,
    validate_predictive_prior_card,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


V5_ARM_CONTRACT = "egab.predictive_prior_arm.v4"
V6_ARM_CONTRACT = "egab.predictive_prior_arm.v5"
V5_ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
V5_PRIOR_MODES = {
    "UNIFORM_PRIOR": "uniform_posterior",
    "LITERATURE_PRIOR": "literature_posterior",
}
V5_ARM_FIELDS = {
    "contract_version",
    "arm",
    "task_id",
    "proposal_space",
    "prior_timing",
    "online_prior_update",
    "evidence_enabled",
    "prior_enabled",
    "probability_mode",
    "model_calls_per_round",
    "prompt_profile",
    "evidence_packet_sha256",
    "factor_text_sha256",
    "reference_cases_sha256",
    "literature_posterior_sha256",
    "uniform_posterior_sha256",
    "bayesian_update_audit_sha256",
    "control_role",
    "intervention_components",
    "agent_evidence_bytes",
    "agent_prior_bytes",
    "agent_startup_knowledge_bytes",
    "agent_startup_knowledge_limit_bytes",
    "raw_candidate_scoring_required",
    "fallback_primary_metric_allowed",
    "files",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _file_manifest(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name != "arm_manifest.json"
    ]


def validate_bayesian_prior_arm_manifest(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        V5_ARM_CONTRACT,
        V6_ARM_CONTRACT,
    }:
        return ["invalid PriorBench Bayesian arm contract"]
    errors: list[str] = []
    isolated_probability = payload.get("contract_version") == V6_ARM_CONTRACT
    if set(payload) != V5_ARM_FIELDS:
        errors.append("PriorBench-v5 arm fields do not match")
    arm = payload.get("arm")
    if arm not in V5_ARMS:
        errors.append("PriorBench-v5 arm is invalid")
        arm = "NATIVE"
    evidence_enabled = (
        arm == "EVIDENCE_ONLY" if isolated_probability else arm != "NATIVE"
    )
    prior_enabled = arm in V5_PRIOR_MODES
    if payload.get("evidence_enabled") is not evidence_enabled:
        errors.append("PriorBench-v5 evidence flag is invalid")
    if payload.get("prior_enabled") is not prior_enabled:
        errors.append("PriorBench-v5 prior flag is invalid")
    expected_mode = V5_PRIOR_MODES.get(str(arm), "none")
    if payload.get("probability_mode") != expected_mode:
        errors.append("PriorBench-v5 probability mode is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("PriorBench-v5 proposal space must remain open")
    if payload.get("online_prior_update") is not False:
        errors.append("PriorBench-v5 cannot update the prior online")
    if payload.get("prior_timing") != ("task_start_frozen" if prior_enabled else "none"):
        errors.append("PriorBench-v5 prior timing is invalid")
    if payload.get("model_calls_per_round") != 2:
        errors.append("PriorBench-v5 must retain the two-stage call budget")
    expected_prompt_profile = (
        "priorbench_v6_isolated_probability"
        if isolated_probability
        else "priorbench_v5_shared_likelihood"
    )
    if payload.get("prompt_profile") != expected_prompt_profile:
        errors.append("PriorBench prompt profile is invalid")
    for field in (
        "reference_cases_sha256",
        "literature_posterior_sha256",
        "uniform_posterior_sha256",
        "bayesian_update_audit_sha256",
    ):
        value = payload.get(field)
        if not isinstance(value, str) or len(value) != 64:
            errors.append(f"PriorBench-v5 {field} must be sha256")
    if evidence_enabled:
        value = payload.get("evidence_packet_sha256")
        if not isinstance(value, str) or len(value) != 64:
            errors.append("PriorBench-v5 evidence packet hash is invalid")
    elif payload.get("evidence_packet_sha256") is not None:
        errors.append("PriorBench arm without evidence must not bind evidence")
    if prior_enabled:
        value = payload.get("factor_text_sha256")
        if not isinstance(value, str) or len(value) != 64:
            errors.append("PriorBench-v5 factor text hash is invalid")
    elif payload.get("factor_text_sha256") is not None:
        errors.append("PriorBench-v5 non-prior arm must not bind factor text")
    for field in (
        "agent_evidence_bytes",
        "agent_prior_bytes",
        "agent_startup_knowledge_bytes",
    ):
        if type(payload.get(field)) is not int or int(payload.get(field, -1)) < 0:
            errors.append(f"PriorBench-v5 {field} is invalid")
    if payload.get("agent_startup_knowledge_limit_bytes") != MAX_STARTUP_KNOWLEDGE_BYTES:
        errors.append("PriorBench-v5 startup knowledge limit changed")
    if payload.get("raw_candidate_scoring_required") is not True:
        errors.append("PriorBench-v5 raw candidate scoring is required")
    if payload.get("fallback_primary_metric_allowed") is not False:
        errors.append("PriorBench-v5 fallback cannot be the primary metric")
    if not isinstance(payload.get("files"), list):
        errors.append("PriorBench-v5 files must be a list")
    return errors


def _role(
    arm: str, *, isolated_probability: bool
) -> tuple[str, dict[str, bool]]:
    roles = {
        "NATIVE": "cold_start_reference",
        "EVIDENCE_ONLY": "same_sources_without_probability_card",
        "UNIFORM_PRIOR": (
            "beta_1_1_then_shared_likelihood_prior_only"
            if isolated_probability
            else "beta_1_1_then_shared_likelihood"
        ),
        "LITERATURE_PRIOR": (
            "beta_11_4_then_shared_likelihood_prior_only"
            if isolated_probability
            else "beta_11_4_then_shared_likelihood"
        ),
    }
    return roles[arm], {
        "source_material": (
            arm == "EVIDENCE_ONLY" if isolated_probability else arm != "NATIVE"
        ),
        "factor_semantics": arm in V5_PRIOR_MODES,
        "shared_visible_likelihood": arm in V5_PRIOR_MODES,
        "literature_base_rate": arm == "LITERATURE_PRIOR",
        "candidate_set": False,
        "utility_bridge": False,
    }


def generate_bayesian_prior_arms(
    *,
    package_root: Path,
    reference_cases: dict[str, Any],
    literature_posterior: dict[str, Any],
    uniform_posterior: dict[str, Any],
    bayesian_update_audit: dict[str, Any],
    output_root: Path,
    isolate_probability: bool = False,
) -> dict[str, dict[str, object]]:
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    errors = [
        *validate_reference_class_cases(reference_cases),
        *validate_reference_class_predictive_prior(literature_posterior),
        *validate_reference_class_predictive_prior(uniform_posterior),
        *validate_bayesian_update_audit(
            bayesian_update_audit,
            literature_posterior=literature_posterior,
            uniform_posterior=uniform_posterior,
        ),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if literature_posterior["task_id"] != uniform_posterior["task_id"]:
        raise ValueError("PriorBench-v5 posterior task IDs differ")
    if literature_posterior["factor_text_sha256"] != uniform_posterior["factor_text_sha256"]:
        raise ValueError("PriorBench-v5 posterior factor semantics differ")
    store = json.loads((package / "evidence_store.json").read_text(encoding="utf-8"))
    store_errors = validate_local_evidence_store(store, root=package)
    if store_errors:
        raise ValueError("; ".join(store_errors))
    packet = build_compact_evidence_packet(
        package, store, _compact_packet_projection(literature_posterior)
    )
    packet_hash = canonical_sha256(packet)
    cards = {
        "LITERATURE_PRIOR": build_predictive_prior_card(
            literature_posterior, probability_mode="literature_posterior"
        ),
        "UNIFORM_PRIOR": build_predictive_prior_card(
            uniform_posterior, probability_mode="uniform_posterior"
        ),
    }
    for card in cards.values():
        card_errors = validate_predictive_prior_card(card)
        if card_errors:
            raise ValueError("; ".join(card_errors))
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in V5_ARMS:
        root = output / arm
        root.mkdir()
        evidence_enabled = (
            arm == "EVIDENCE_ONLY" if isolate_probability else arm != "NATIVE"
        )
        if evidence_enabled:
            atomic_write_json(root / "evidence_packet.json", packet)
        card = cards.get(arm)
        if card is not None:
            atomic_write_json(root / "task_start_prior.json", card)
        atomic_write_json(root / "reference_cases.json", reference_cases)
        atomic_write_json(root / "literature_posterior.json", literature_posterior)
        atomic_write_json(root / "uniform_posterior.json", uniform_posterior)
        atomic_write_json(root / "bayesian_update_audit.json", bayesian_update_audit)
        evidence_bytes = len(canonical_json_bytes(packet)) if evidence_enabled else 0
        prior_bytes = len(canonical_json_bytes(card)) if card is not None else 0
        startup_bytes = evidence_bytes + prior_bytes
        if startup_bytes > MAX_STARTUP_KNOWLEDGE_BYTES:
            raise ValueError(f"PriorBench-v5 startup context exceeds budget: {arm}")
        role, components = _role(arm, isolated_probability=isolate_probability)
        manifest = {
            "contract_version": (
                V6_ARM_CONTRACT if isolate_probability else V5_ARM_CONTRACT
            ),
            "arm": arm,
            "task_id": literature_posterior["task_id"],
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if card is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": evidence_enabled,
            "prior_enabled": card is not None,
            "probability_mode": V5_PRIOR_MODES.get(arm, "none"),
            "model_calls_per_round": 2,
            "prompt_profile": (
                "priorbench_v6_isolated_probability"
                if isolate_probability
                else "priorbench_v5_shared_likelihood"
            ),
            "evidence_packet_sha256": packet_hash if evidence_enabled else None,
            "factor_text_sha256": (
                literature_posterior["factor_text_sha256"] if card is not None else None
            ),
            "reference_cases_sha256": canonical_sha256(reference_cases),
            "literature_posterior_sha256": canonical_sha256(literature_posterior),
            "uniform_posterior_sha256": canonical_sha256(uniform_posterior),
            "bayesian_update_audit_sha256": canonical_sha256(bayesian_update_audit),
            "control_role": role,
            "intervention_components": components,
            "agent_evidence_bytes": evidence_bytes,
            "agent_prior_bytes": prior_bytes,
            "agent_startup_knowledge_bytes": startup_bytes,
            "agent_startup_knowledge_limit_bytes": MAX_STARTUP_KNOWLEDGE_BYTES,
            "raw_candidate_scoring_required": True,
            "fallback_primary_metric_allowed": False,
            "files": [],
        }
        manifest["files"] = _file_manifest(root)
        manifest_errors = validate_bayesian_prior_arm_manifest(manifest)
        if manifest_errors:
            raise ValueError("; ".join(manifest_errors))
        atomic_write_json(root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests
