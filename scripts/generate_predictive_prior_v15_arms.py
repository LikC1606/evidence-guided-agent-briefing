#!/usr/bin/env python3
"""Generate clean V15 arms with a full local evidence store."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from scripts.egab_v15 import (
    V15_BENCHMARK_ADMISSION_CONTRACT,
    V15_DECISION_BRIDGE_CONTRACT,
    V15_POSTERIOR_AUDIT_CONTRACT,
    V15_SCOPE_AUDIT_CONTRACT,
    compile_v15_reference_prior,
    validate_benchmark_admission,
    validate_likelihood_calibration,
    validate_visible_task_observations,
    validate_v15_posterior_audit,
    validate_v15_scope_audit,
    validate_v15_utility_bridge,
)
from scripts.evidence_use_contracts import (
    OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    SCIENTIFIC_HYPOTHESIS_CONTRACT,
)
from scripts.generate_fixed_prior_arms import (
    build_compact_evidence_packet,
    build_frozen_evidence_packet,
)
from scripts.generate_predictive_prior_arms import (
    EVIDENCE_ARMS,
    MAX_STARTUP_KNOWLEDGE_BYTES,
    PRIOR_MODES,
)
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.reference_class_predictive_prior import (
    PREDICTIVE_PRIOR_CARD_CONTRACT,
    build_predictive_prior_curation_audit,
    build_predictive_prior_card,
    validate_predictive_prior_curation_audit,
    validate_predictive_prior_card,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes
from scripts.source_bundle_binding import freeze_source_bundle


V15_ARM_CONTRACT = "egab.predictive_prior_arm.v3"
V15_ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
# Keep all eight source bindings while allowing anonymous task identifiers of
# different lengths. The total startup-context limit remains the binding gate.
V15_MAX_AGENT_PRIOR_BYTES = 4_096
V15_FIELDS = {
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
    "scientific_hypothesis_contract",
    "evidence_packet_sha256",
    "factor_text_sha256",
    "predictive_prior_sha256",
    "reference_cases_sha256",
    "scope_audit_sha256",
    "posterior_audit_sha256",
    "visible_observations_sha256",
    "likelihood_calibration_sha256",
    "benchmark_admission_sha256",
    "decision_bridge_sha256",
    "prior_curation_audit_sha256",
    "evidence_store_sha256",
    "evidence_store_file_count",
    "evidence_store_bytes",
    "full_evidence_store",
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


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest_files(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name != "arm_manifest.json"
    ]


def _copy_full_store(package: Path, arm_root: Path) -> tuple[dict[str, Any], int, int]:
    source_store = _load(package / "evidence_store.json")
    errors = validate_local_evidence_store(source_store, root=package)
    if errors:
        raise ValueError("; ".join(errors))
    destination = arm_root / "evidence_store"
    destination.mkdir()
    source_root = package / "sources"
    if source_root.is_dir():
        shutil.copytree(source_root, destination / "sources", dirs_exist_ok=True)
    projected = copy.deepcopy(source_store)
    documents = projected.get("documents")
    assert isinstance(documents, list)
    total_bytes = 0
    for row in documents:
        assert isinstance(row, dict)
        original = package / Path(*str(row["path"]).split("/"))
        if not original.is_file():
            raise ValueError(f"evidence store document is missing: {row['path']}")
        target = destination / Path(*str(row["path"]).split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file():
            shutil.copy2(original, target)
        row["path"] = f"evidence_store/{row['path']}"
        total_bytes += int(row["bytes"])
    validate_errors = validate_local_evidence_store(projected, root=arm_root)
    if validate_errors:
        raise ValueError("; ".join(validate_errors))
    atomic_write_json(arm_root / "evidence_store.json", projected)
    file_count = len(documents)
    return projected, file_count, total_bytes


def _control_role(arm: str) -> tuple[str, dict[str, bool]]:
    return {
        "NATIVE": ("cold_start_system_effect_reference", {
            "retrieved_excerpt_semantics": False,
            "predictive_factor_semantics": False,
            "probability_information": False,
            "task_conditioned_posterior": False,
        }),
        "EVIDENCE_ONLY": ("full_store_retrieval_semantics", {
            "retrieved_excerpt_semantics": True,
            "predictive_factor_semantics": False,
            "probability_information": False,
            "task_conditioned_posterior": False,
        }),
        "UNIFORM_PRIOR": ("neutral_factor_card_control", {
            "retrieved_excerpt_semantics": True,
            "predictive_factor_semantics": True,
            "probability_information": False,
            "task_conditioned_posterior": False,
        }),
        "LITERATURE_PRIOR": ("task_conditioned_reference_posterior", {
            "retrieved_excerpt_semantics": True,
            "predictive_factor_semantics": True,
            "probability_information": True,
            "task_conditioned_posterior": True,
        }),
        "PERMUTED_PRIOR": ("probability_assignment_specificity_control", {
            "retrieved_excerpt_semantics": True,
            "predictive_factor_semantics": True,
            "probability_information": True,
            "task_conditioned_posterior": False,
        }),
    }[arm]


def validate_predictive_prior_v15_arm_manifest(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_ARM_CONTRACT:
        return ["invalid V15 predictive-prior arm contract"]
    errors: list[str] = []
    if set(payload) != V15_FIELDS:
        errors.append("V15 arm fields do not match the contract")
    arm = payload.get("arm")
    if arm not in V15_ARMS:
        errors.append("V15 arm name is invalid")
        arm = "NATIVE"
    if not isinstance(payload.get("task_id"), str) or not payload["task_id"].strip():
        errors.append("V15 arm task ID is invalid")
    if payload.get("proposal_space") != "open" or payload.get("online_prior_update") is not False:
        errors.append("V15 arm proposal-space or timing invariant failed")
    evidence_enabled = arm != "NATIVE"
    prior_enabled = arm in PRIOR_MODES
    if payload.get("evidence_enabled") is not evidence_enabled or payload.get("prior_enabled") is not prior_enabled:
        errors.append("V15 arm intervention flags are inconsistent")
    expected_mode = PRIOR_MODES.get(str(arm), "none")
    if payload.get("probability_mode") != expected_mode:
        errors.append("V15 arm probability mode is inconsistent")
    if payload.get("prior_timing") != ("task_start_frozen" if prior_enabled else "none"):
        errors.append("V15 arm prior timing is inconsistent")
    if payload.get("model_calls_per_round") != 2 or payload.get("prompt_profile") != "predictive_v15_open_posterior":
        errors.append("V15 arm execution profile is invalid")
    if payload.get("scientific_hypothesis_contract") not in {
        SCIENTIFIC_HYPOTHESIS_CONTRACT,
        OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    }:
        errors.append("V15 scientific hypothesis contract is invalid")
    for field in (
        "predictive_prior_sha256", "reference_cases_sha256", "scope_audit_sha256",
        "posterior_audit_sha256", "benchmark_admission_sha256", "evidence_store_sha256",
        "visible_observations_sha256", "likelihood_calibration_sha256",
    ):
        if not isinstance(payload.get(field), str) or len(payload[field]) != 64:
            errors.append(f"V15 arm {field} must be sha256")
    if payload.get("decision_bridge_sha256") is not None and (
        not isinstance(payload["decision_bridge_sha256"], str) or len(payload["decision_bridge_sha256"]) != 64
    ):
        errors.append("V15 arm decision bridge hash is invalid")
    if prior_enabled:
        if not isinstance(payload.get("factor_text_sha256"), str) or len(payload["factor_text_sha256"]) != 64:
            errors.append("V15 prior arm factor text hash is invalid")
        if not isinstance(payload.get("prior_curation_audit_sha256"), str) or len(payload["prior_curation_audit_sha256"]) != 64:
            errors.append("V15 prior arm curation audit hash is invalid")
    elif payload.get("factor_text_sha256") is not None or payload.get("prior_curation_audit_sha256") is not None:
        errors.append("non-prior V15 arm must not bind a factor card")
    if payload.get("full_evidence_store") is not evidence_enabled:
        errors.append("V15 evidence arms must carry the full evidence store")
    if any(type(payload.get(field)) is not int or payload[field] < 0 for field in ("evidence_store_file_count", "evidence_store_bytes", "agent_evidence_bytes", "agent_prior_bytes", "agent_startup_knowledge_bytes")):
        errors.append("V15 arm byte and count fields are invalid")
    if payload.get("agent_startup_knowledge_limit_bytes") != MAX_STARTUP_KNOWLEDGE_BYTES:
        errors.append("V15 arm startup knowledge limit is invalid")
    if payload.get("raw_candidate_scoring_required") is not True or payload.get("fallback_primary_metric_allowed") is not False:
        errors.append("V15 arm candidate-space guard is invalid")
    if not isinstance(payload.get("files"), list):
        errors.append("V15 arm files must be a list")
    return errors


def generate_predictive_prior_v15_arms(
    *,
    package_root: Path,
    reference_cases: dict[str, Any],
    posterior_prior: dict[str, Any],
    scope_audit: dict[str, Any],
    posterior_audit: dict[str, Any],
    visible_task_observations: dict[str, Any],
    likelihood_calibration: dict[str, Any],
    benchmark_admission: dict[str, Any],
    decision_bridge: dict[str, Any] | None,
    output_root: Path,
    include_permuted: bool = True,
) -> dict[str, dict[str, object]]:
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"V15 arm output already exists: {output}")
    reference_errors = validate_reference_class_cases(reference_cases)
    prior_errors = validate_reference_class_predictive_prior(posterior_prior)
    admission_errors = validate_benchmark_admission(
        benchmark_admission, task_root=package
    )
    scope_errors = validate_v15_scope_audit(scope_audit)
    posterior_errors = validate_v15_posterior_audit(
        posterior_audit, posterior=posterior_prior
    )
    observation_errors = validate_visible_task_observations(
        visible_task_observations, task_root=package
    )
    calibration_errors = validate_likelihood_calibration(likelihood_calibration)
    if reference_errors or prior_errors or admission_errors or scope_errors or posterior_errors or observation_errors or calibration_errors:
        raise ValueError("; ".join([
            *reference_errors, *prior_errors, *admission_errors, *scope_errors,
            *posterior_errors, *observation_errors, *calibration_errors,
        ]))
    if benchmark_admission["status"] != "admitted":
        raise ValueError("V15 treatment requires an admitted benchmark")
    case_contexts = {
        str(row["case_id"]): copy.deepcopy(row["context"])
        for row in scope_audit["cases"]
    }
    case_families = {
        str(row["case_id"]): str(row["source_family"])
        for row in scope_audit["cases"]
    }
    _, reconstructed_base_prior, _ = compile_v15_reference_prior(
        reference_cases,
        target_context=scope_audit["target_context"],
        case_contexts=case_contexts,
        case_source_families=case_families,
        scope_schema=scope_audit["scope_schema"],
    )
    if scope_audit["base_prior_sha256"] != canonical_sha256(reconstructed_base_prior):
        raise ValueError("V15 scope audit base prior is not reproducible")
    if posterior_audit["base_prior_sha256"] != canonical_sha256(reconstructed_base_prior):
        raise ValueError("V15 posterior audit base prior hash mismatch")
    if posterior_audit["visible_observations_sha256"] != canonical_sha256(visible_task_observations):
        raise ValueError("V15 posterior audit visible observation hash mismatch")
    if posterior_audit["likelihood_calibration_sha256"] != canonical_sha256(likelihood_calibration):
        raise ValueError("V15 posterior audit likelihood calibration hash mismatch")
    if decision_bridge is not None:
        bridge_errors = validate_v15_utility_bridge(decision_bridge, posterior=posterior_prior)
        if bridge_errors:
            raise ValueError("; ".join(bridge_errors))
    evidence = _load(package / "evidence.json")
    store = _load(package / "evidence_store.json")
    if validate_local_evidence_store(store, root=package):
        raise ValueError("package evidence store is invalid")
    # The compact packet remains useful for a bounded first read.  The full
    # store is mounted alongside it and is the authoritative searchable corpus.
    projection = {
        "task_id": posterior_prior["task_id"],
        "properties": [
            {
                "property_id": factor["factor_id"],
                "proposition": factor["question"],
                "observable_implications": [factor["observable_if_true"], factor["observable_if_false"]],
                "scope_conditions": factor["scope_conditions"],
                "evidence_ids": [ref["evidence_id"] for ref in factor["source_refs"]],
                "counterevidence_ids": [ref["evidence_id"] for ref in factor["source_refs"] if ref["state"] == "false"],
            }
            for factor in posterior_prior["factors"] if factor["informative"]
        ],
    }
    packet = build_compact_evidence_packet(package, store, projection)
    packet_hash = canonical_sha256(packet)
    hypothesis_contract = (
        OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT
        if any(
            isinstance(row, dict) and "operational_boundary" in row
            for row in posterior_prior["factors"]
        )
        else SCIENTIFIC_HYPOTHESIS_CONTRACT
    )
    source_binding, _ = freeze_source_bundle(
        source_root=package / "sources",
        bundle_store_root=output.parent / "source_bundles",
        evidence_snapshot_sha256=canonical_sha256(evidence),
        evidence_store_sha256=canonical_sha256(store),
    )
    output.mkdir(parents=True)
    arms = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
    if include_permuted and sum(bool(row["informative"]) for row in posterior_prior["factors"]) >= 2:
        arms = (*arms, "PERMUTED_PRIOR")
    cards: dict[str, dict[str, Any]] = {}
    for mode in ("uniform", "literature"):
        cards[mode] = build_predictive_prior_card(posterior_prior, probability_mode=mode)
    if "PERMUTED_PRIOR" in arms:
        cards["permuted"] = build_predictive_prior_card(posterior_prior, probability_mode="permuted")
    manifests: dict[str, dict[str, object]] = {}
    for arm in arms:
        arm_root = output / arm
        arm_root.mkdir()
        evidence_store = None
        store_file_count = 0
        store_bytes = 0
        if arm != "NATIVE":
            evidence_store, store_file_count, store_bytes = _copy_full_store(package, arm_root)
            atomic_write_json(arm_root / "evidence_packet.json", packet)
            atomic_write_json(
                arm_root / "source_bundle_binding.json", source_binding
            )
        card = cards.get(PRIOR_MODES.get(arm, ""))
        curation_hash = None
        if card is not None:
            atomic_write_json(arm_root / "task_start_prior.json", card)
            curation = build_predictive_prior_curation_audit(
                card, maximum_bytes=V15_MAX_AGENT_PRIOR_BYTES
            )
            curation_errors = validate_predictive_prior_curation_audit(
                curation, card=card
            )
            if curation_errors or curation["status"] != "passed":
                raise ValueError("V15 predictive-prior curation audit failed")
            atomic_write_json(arm_root / "prior_curation_audit.json", curation)
            curation_hash = canonical_sha256(curation)
        atomic_write_json(arm_root / "scope_audit.json", scope_audit)
        atomic_write_json(arm_root / "posterior_audit.json", posterior_audit)
        atomic_write_json(arm_root / "reference_cases.json", reference_cases)
        atomic_write_json(arm_root / "task_posterior.json", posterior_prior)
        atomic_write_json(arm_root / "visible_task_observations.json", visible_task_observations)
        atomic_write_json(arm_root / "likelihood_calibration.json", likelihood_calibration)
        atomic_write_json(arm_root / "benchmark_admission.json", benchmark_admission)
        if decision_bridge is not None and card is not None:
            atomic_write_json(arm_root / "factor_decision_bridge.json", decision_bridge)
        role, components = _control_role(arm)
        evidence_bytes = len(canonical_json_bytes(packet)) if arm != "NATIVE" else 0
        prior_bytes = len(canonical_json_bytes(card)) if card is not None else 0
        startup_bytes = evidence_bytes + prior_bytes
        if startup_bytes > MAX_STARTUP_KNOWLEDGE_BYTES:
            raise ValueError(f"V15 startup context exceeds budget for {arm}")
        manifest: dict[str, object] = {
            "contract_version": V15_ARM_CONTRACT,
            "arm": arm,
            "task_id": posterior_prior["task_id"],
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if card is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": arm != "NATIVE",
            "prior_enabled": card is not None,
            "probability_mode": PRIOR_MODES.get(arm, "none"),
            "model_calls_per_round": 2,
            "prompt_profile": "predictive_v15_open_posterior",
            "scientific_hypothesis_contract": hypothesis_contract,
            "evidence_packet_sha256": packet_hash if arm != "NATIVE" else None,
            "factor_text_sha256": card["factor_text_sha256"] if card else None,
            "predictive_prior_sha256": canonical_sha256(posterior_prior),
            "reference_cases_sha256": canonical_sha256(reference_cases),
            "scope_audit_sha256": canonical_sha256(scope_audit),
            "posterior_audit_sha256": canonical_sha256(posterior_audit),
            "visible_observations_sha256": canonical_sha256(visible_task_observations),
            "likelihood_calibration_sha256": canonical_sha256(likelihood_calibration),
            "benchmark_admission_sha256": canonical_sha256(benchmark_admission),
            "decision_bridge_sha256": canonical_sha256(decision_bridge) if decision_bridge is not None and card is not None else None,
            "prior_curation_audit_sha256": curation_hash,
            "evidence_store_sha256": canonical_sha256(evidence_store or store),
            "evidence_store_file_count": store_file_count,
            "evidence_store_bytes": store_bytes,
            "full_evidence_store": arm != "NATIVE",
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
        manifest["files"] = _manifest_files(arm_root)
        errors = validate_predictive_prior_v15_arm_manifest(manifest)
        if errors:
            raise ValueError("; ".join(errors))
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests
