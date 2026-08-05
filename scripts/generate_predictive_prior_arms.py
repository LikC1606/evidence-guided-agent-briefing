#!/usr/bin/env python3
"""Generate isolated V13 arms from a frozen reference-class predictive prior."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.evidence_use_contracts import (
    OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    SCIENTIFIC_HYPOTHESIS_CONTRACT,
)

from scripts.generate_fixed_prior_arms import (
    build_compact_evidence_packet,
    build_frozen_evidence_packet,
)
from scripts.latent_scientific_prior import contains_route_directive
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.reference_class_predictive_prior import (
    DEFAULT_MAX_PREDICTIVE_PRIOR_CARD_BYTES,
    PREDICTIVE_PRIOR_CARD_CONTRACT,
    SOURCE_CONDITIONED_PROBABILITY_MODEL,
    build_predictive_prior_curation_audit,
    build_predictive_prior_card,
    validate_headroom_audit,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.source_conditioned_predictive_prior import (
    validate_source_conditioning_audit,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes
from scripts.startup_belief import (
    PREDICTIVE_STATE_AUDIT_CONTRACT,
    PREDICTIVE_STATE_CARD_CONTRACT,
)
from scripts.source_bundle_binding import freeze_source_bundle


PREDICTIVE_ARM_CONTRACT = "egab.predictive_prior_arm.v1"
PREDICTIVE_STATE_ARM_CONTRACT = "egab.predictive_prior_arm.v2"
PREDICTIVE_ISOLATED_ARM_CONTRACT = "egab.predictive_base_prior_arm.v1"
MAIN_ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
DIAGNOSTIC_ARMS = ("PERMUTED_PRIOR",)
ALL_ARMS = (*MAIN_ARMS, *DIAGNOSTIC_ARMS)
EVIDENCE_ARMS = set(ALL_ARMS) - {"NATIVE"}
PRIOR_MODES = {
    "UNIFORM_PRIOR": "uniform",
    "LITERATURE_PRIOR": "literature",
    "PERMUTED_PRIOR": "permuted",
}
MAX_AGENT_PRIOR_BYTES = DEFAULT_MAX_PREDICTIVE_PRIOR_CARD_BYTES
MAX_STARTUP_KNOWLEDGE_BYTES = 12_000
ARM_FIELDS = {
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
    "headroom_audit_sha256",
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
STATE_ARM_FIELDS = {
    *ARM_FIELDS,
    "prior_delivery_mode",
    "startup_sampler_contract",
    "agent_state_card_contract",
}


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _file_manifest(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
        if path.name != "arm_manifest.json"
    ]


def _compact_packet_projection(compiled: dict[str, Any]) -> dict[str, object]:
    properties: list[dict[str, object]] = []
    for factor in compiled["factors"]:
        if not factor["informative"]:
            continue
        evidence_ids = [str(row["evidence_id"]) for row in factor["source_refs"]]
        counterevidence_ids = [
            str(row["evidence_id"])
            for row in factor["source_refs"]
            if row["state"] == "false"
        ]
        agent_text = (
            factor["question"],
            factor["state_true"],
            factor["state_false"],
            factor["observable_if_true"],
            factor["observable_if_false"],
            *factor["scope_conditions"],
        )
        if any(contains_route_directive(str(value)) for value in agent_text):
            raise ValueError("predictive prior contains route-directive language")
        properties.append(
            {
                "property_id": factor["factor_id"],
                "proposition": factor["question"],
                "observable_implications": [
                    factor["observable_if_true"],
                    factor["observable_if_false"],
                ],
                "scope_conditions": copy.deepcopy(factor["scope_conditions"]),
                "evidence_ids": evidence_ids,
                "counterevidence_ids": counterevidence_ids,
            }
        )
    return {"task_id": compiled["task_id"], "properties": properties}


def _balanced_state_semantics_projection(
    compiled: dict[str, Any],
) -> dict[str, object]:
    """Expose matched state semantics without exposing reference-case frequency."""
    properties: list[dict[str, object]] = []
    for factor in compiled["factors"]:
        if not factor["informative"]:
            continue
        refs_by_state: dict[str, list[dict[str, Any]]] = {"true": [], "false": []}
        for ref in factor["source_refs"]:
            state = str(ref.get("state") or "")
            if state in refs_by_state:
                refs_by_state[state].append(ref)
        if not refs_by_state["true"] or not refs_by_state["false"]:
            raise ValueError(
                "V14 requires at least one explicit reference case for each factor state"
            )
        selected = [
            sorted(
                refs_by_state[state],
                key=lambda row: (
                    str(row["source_id"]),
                    str(row["evidence_id"]),
                    str(row["case_id"]),
                ),
            )[0]
            for state in ("true", "false")
        ]
        agent_text = (
            factor["question"],
            factor["state_true"],
            factor["state_false"],
            factor["observable_if_true"],
            factor["observable_if_false"],
            *factor["scope_conditions"],
        )
        if any(contains_route_directive(str(value)) for value in agent_text):
            raise ValueError("predictive prior contains route-directive language")
        properties.append(
            {
                "property_id": factor["factor_id"],
                "proposition": factor["question"],
                "observable_implications": [
                    factor["observable_if_true"],
                    factor["observable_if_false"],
                ],
                "scope_conditions": copy.deepcopy(factor["scope_conditions"]),
                "evidence_ids": [str(row["evidence_id"]) for row in selected],
                "counterevidence_ids": [str(selected[1]["evidence_id"])],
            }
        )
    return {"task_id": compiled["task_id"], "properties": properties}


def _build_balanced_state_evidence_packet(
    package: Path,
    store: dict[str, Any],
    compiled: dict[str, Any],
) -> dict[str, object]:
    projection = _balanced_state_semantics_projection(compiled)
    full = build_frozen_evidence_packet(package, store, projection)
    requested = {
        str(evidence_id)
        for factor in projection["properties"]
        for evidence_id in factor["evidence_ids"]
    }
    conditions: dict[str, dict[str, str]] = {}
    for factor in projection["properties"]:
        factor_id = str(factor["property_id"])
        false_ids = {
            str(evidence_id) for evidence_id in factor["counterevidence_ids"]
        }
        for evidence_id in factor["evidence_ids"]:
            evidence_id = str(evidence_id)
            condition = {
                "factor_id": factor_id,
                "sampled_state": "false" if evidence_id in false_ids else "true",
            }
            if evidence_id in conditions and conditions[evidence_id] != condition:
                raise ValueError(
                    f"V14 evidence has conflicting state conditions: {evidence_id}"
                )
            conditions[evidence_id] = condition
    rows_by_id = {
        str(row["query_id"]): row
        for row in full["results"]
        if str(row["query_id"]) in requested
    }
    if set(rows_by_id) != requested:
        raise ValueError("V14 balanced evidence IDs did not resolve")
    compact_results: list[dict[str, object]] = []
    for evidence_id in sorted(requested):
        row = rows_by_id[evidence_id]
        hits = row.get("hits")
        if not isinstance(hits, list) or len(hits) != 1 or not isinstance(hits[0], dict):
            raise ValueError("V14 balanced evidence result must contain one hit")
        hit = hits[0]
        compact_results.append(
            {
                "query_id": row["query_id"],
                **conditions[evidence_id],
                "query": (
                    str(row["query"])
                    if len(str(row["query"])) <= 96
                    else str(row["query"])[:93] + "..."
                ),
                "purpose": row["purpose"],
                "hits": [
                    {
                        field: hit[field]
                        for field in (
                            "document_id",
                            "source_id",
                            "path",
                            "locator",
                            "excerpt_sha256",
                            "content",
                        )
                        if field in hit
                    }
                ],
            }
        )
    return {
        **{
            key: value
            for key, value in full.items()
            if key not in {"results", "store_sha256"}
        },
        "top_k": 1,
        "results": compact_results,
    }


def _control_role(
    arm: str, *, isolate_probability: bool = False
) -> tuple[str, dict[str, bool]]:
    roles = {
        "NATIVE": "cold_start_system_effect_reference",
        "EVIDENCE_ONLY": "retrieved_excerpt_semantics",
        "UNIFORM_PRIOR": "predictive_factor_semantics_without_probability",
        "LITERATURE_PRIOR": "reference_class_probability_assignment",
        "PERMUTED_PRIOR": "probability_assignment_specificity",
    }
    if isolate_probability:
        roles.update(
            {
                "UNIFORM_PRIOR": "uniform_base_probability_prior_only",
                "LITERATURE_PRIOR": "source_grounded_base_probability_prior_only",
            }
        )
    evidence_enabled = arm == "EVIDENCE_ONLY" if isolate_probability else arm != "NATIVE"
    return roles[arm], {
        "retrieved_excerpt_semantics": evidence_enabled,
        "predictive_factor_semantics": arm in PRIOR_MODES,
        "probability_information": arm
        in {"LITERATURE_PRIOR", "PERMUTED_PRIOR"},
        "task_matched_probability_assignment": arm == "LITERATURE_PRIOR",
    }


def validate_predictive_prior_arm_manifest(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version")
        not in {PREDICTIVE_ARM_CONTRACT, PREDICTIVE_ISOLATED_ARM_CONTRACT}
    ):
        return ["invalid predictive-prior arm contract"]
    errors: list[str] = []
    isolated_probability = (
        payload.get("contract_version") == PREDICTIVE_ISOLATED_ARM_CONTRACT
    )
    if set(payload) != ARM_FIELDS:
        errors.append("predictive-prior arm fields do not match the contract")
    arm = payload.get("arm")
    if arm not in ALL_ARMS:
        errors.append("predictive-prior arm name is invalid")
    if not isinstance(payload.get("task_id"), str) or not payload.get(
        "task_id", ""
    ).strip():
        errors.append("predictive-prior arm task ID must be non-empty")
    if payload.get("proposal_space") != "open":
        errors.append("predictive-prior arm proposal space must remain open")
    if payload.get("online_prior_update") is not False:
        errors.append("predictive-prior arm cannot update online")
    expected_evidence = (
        arm == "EVIDENCE_ONLY" if isolated_probability else arm in EVIDENCE_ARMS
    )
    expected_prior = arm in PRIOR_MODES
    if payload.get("evidence_enabled") is not expected_evidence:
        errors.append("predictive-prior arm evidence flag mismatch")
    if payload.get("prior_enabled") is not expected_prior:
        errors.append("predictive-prior arm prior flag mismatch")
    expected_mode = PRIOR_MODES.get(str(arm), "none")
    if payload.get("probability_mode") != expected_mode:
        errors.append("predictive-prior arm probability mode mismatch")
    expected_timing = "task_start_frozen" if expected_prior else "none"
    if payload.get("prior_timing") != expected_timing:
        errors.append("predictive-prior arm timing mismatch")
    if payload.get("model_calls_per_round") != 2:
        errors.append("predictive-prior arm must use the frozen two-stage call budget")
    expected_prompt_profile = (
        "predictive_v8_isolated_base_probability"
        if isolated_probability
        else "predictive_v13_minimal"
    )
    if payload.get("prompt_profile") != expected_prompt_profile:
        errors.append("predictive-prior arm prompt profile mismatch")
    if payload.get("scientific_hypothesis_contract") not in {
        SCIENTIFIC_HYPOTHESIS_CONTRACT,
        OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    }:
        errors.append("predictive-prior scientific hypothesis contract is invalid")
    for field in (
        "predictive_prior_sha256",
        "reference_cases_sha256",
        "headroom_audit_sha256",
    ):
        value = payload.get(field)
        if not isinstance(value, str) or len(value) != 64:
            errors.append(f"predictive-prior arm {field} must be sha256")
    if expected_evidence:
        value = payload.get("evidence_packet_sha256")
        if not isinstance(value, str) or len(value) != 64:
            errors.append("predictive-prior evidence hash must be sha256")
    elif payload.get("evidence_packet_sha256") is not None:
        errors.append("Native predictive-prior arm must not bind evidence")
    if expected_prior:
        value = payload.get("factor_text_sha256")
        if not isinstance(value, str) or len(value) != 64:
            errors.append("predictive-prior factor text hash must be sha256")
    elif payload.get("factor_text_sha256") is not None:
        errors.append("non-prior arm must not bind factor text")
    if payload.get("raw_candidate_scoring_required") is not True:
        errors.append("predictive-prior raw candidate scoring is required")
    if payload.get("fallback_primary_metric_allowed") is not False:
        errors.append("predictive-prior fallback cannot be the primary metric")
    for field in (
        "agent_evidence_bytes",
        "agent_prior_bytes",
        "agent_startup_knowledge_bytes",
    ):
        if type(payload.get(field)) is not int or int(payload.get(field, -1)) < 0:
            errors.append(f"predictive-prior arm {field} must be non-negative")
    if payload.get("agent_startup_knowledge_limit_bytes") != (
        MAX_STARTUP_KNOWLEDGE_BYTES
    ):
        errors.append("predictive-prior arm startup limit mismatch")
    if not isinstance(payload.get("files"), list):
        errors.append("predictive-prior arm files must be a list")
    return errors


def validate_predictive_state_arm_manifest(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_STATE_ARM_CONTRACT
    ):
        return ["invalid predictive-state arm contract"]
    projected = {
        key: value for key, value in payload.items() if key not in STATE_ARM_FIELDS - ARM_FIELDS
    }
    projected["contract_version"] = PREDICTIVE_ARM_CONTRACT
    projected["prompt_profile"] = "predictive_v13_minimal"
    errors = validate_predictive_prior_arm_manifest(projected)
    if set(payload) != STATE_ARM_FIELDS:
        errors.append("predictive-state arm fields do not match the contract")
    if payload.get("prompt_profile") != "predictive_v14_state_sample":
        errors.append("predictive-state arm prompt profile mismatch")
    prior_enabled = payload.get("arm") in PRIOR_MODES
    expected_delivery = (
        "controller_private_probability_to_agent_state_sample"
        if prior_enabled
        else "none"
    )
    if payload.get("prior_delivery_mode") != expected_delivery:
        errors.append("predictive-state arm delivery mode mismatch")
    if payload.get("startup_sampler_contract") != (
        PREDICTIVE_STATE_AUDIT_CONTRACT if prior_enabled else None
    ):
        errors.append("predictive-state arm sampler contract mismatch")
    if payload.get("agent_state_card_contract") != (
        PREDICTIVE_STATE_CARD_CONTRACT if prior_enabled else None
    ):
        errors.append("predictive-state arm state-card contract mismatch")
    return errors


def generate_predictive_prior_v13_arms(
    *,
    package_root: Path,
    reference_cases: dict[str, Any],
    compiled_prior: dict[str, Any],
    headroom_audit: dict[str, Any],
    output_root: Path,
    include_permuted: bool = True,
    isolate_probability: bool = False,
    balance_evidence_states: bool = False,
    maximum_prior_bytes_per_factor: int = MAX_AGENT_PRIOR_BYTES,
) -> dict[str, dict[str, object]]:
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"predictive-prior arm output already exists: {output}")
    reference_errors = validate_reference_class_cases(reference_cases)
    compiled_errors = validate_reference_class_predictive_prior(compiled_prior)
    headroom_errors = validate_headroom_audit(headroom_audit)
    if reference_errors or compiled_errors or headroom_errors:
        raise ValueError(
            "; ".join([*reference_errors, *compiled_errors, *headroom_errors])
        )
    if compiled_prior["reference_cases_sha256"] != canonical_sha256(reference_cases):
        raise ValueError("compiled predictive prior is not bound to reference cases")
    task_ids = {
        str(reference_cases["task_id"]),
        str(compiled_prior["task_id"]),
        str(headroom_audit["task_id"]),
    }
    if len(task_ids) != 1:
        raise ValueError("predictive-prior task identities do not match")
    if compiled_prior["prior_readiness"] != "ready":
        raise ValueError("predictive-prior treatment requires an informative factor")
    if headroom_audit["status"] not in {
        "passed",
        "not_screened_prospective",
    }:
        raise ValueError("predictive-prior treatment blocked by Native ceiling")
    evidence = _load_json(package / "evidence.json")
    store = _load_json(package / "evidence_store.json")
    binding_errors = validate_reference_evidence_bindings(reference_cases, evidence)
    store_errors = validate_local_evidence_store(store, root=package)
    conditioning_errors: list[str] = []
    if compiled_prior.get("probability_model") == SOURCE_CONDITIONED_PROBABILITY_MODEL:
        conditioning_path = package / "source_conditioning.json"
        if not conditioning_path.is_file():
            conditioning_errors.append(
                "source-conditioned predictive prior requires controller audit"
            )
        else:
            conditioning = _load_json(conditioning_path)
            conditioning_errors.extend(validate_source_conditioning_audit(conditioning))
            if conditioning.get("task_id") != compiled_prior.get("task_id"):
                conditioning_errors.append("source-conditioning task identity mismatch")
            if conditioning.get("conditioned_predictive_prior_sha256") != canonical_sha256(
                compiled_prior
            ):
                conditioning_errors.append("source-conditioning output prior hash mismatch")
            if conditioning.get("evidence_snapshot_sha256") != canonical_sha256(evidence):
                conditioning_errors.append("source-conditioning evidence hash mismatch")
            known_evidence = {
                (str(row.get("source_id") or ""), str(row.get("evidence_id") or ""))
                for row in evidence.get("evidence", [])
                if isinstance(row, dict)
            }
            for row in conditioning.get("source_observations", []):
                if isinstance(row, dict) and (
                    str(row.get("source_id") or ""),
                    str(row.get("evidence_id") or ""),
                ) not in known_evidence:
                    conditioning_errors.append(
                        "source-conditioning observation does not resolve to frozen evidence"
                    )
    if binding_errors or store_errors or conditioning_errors:
        raise ValueError(
            "; ".join([*binding_errors, *store_errors, *conditioning_errors])
        )
    packet = build_compact_evidence_packet(
        package,
        store,
        _compact_packet_projection(compiled_prior),
        balance_states=balance_evidence_states,
    )
    cards: dict[str, dict[str, object]] = {
        "uniform": build_predictive_prior_card(
            compiled_prior, probability_mode="uniform"
        ),
        "literature": build_predictive_prior_card(
            compiled_prior, probability_mode="literature"
        ),
    }
    informative_count = int(compiled_prior["informative_factor_count"])
    hypothesis_contract = (
        OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT
        if any(
            isinstance(row, dict) and "operational_boundary" in row
            for row in compiled_prior["factors"]
        )
        else SCIENTIFIC_HYPOTHESIS_CONTRACT
    )
    if (
        type(maximum_prior_bytes_per_factor) is not int
        or maximum_prior_bytes_per_factor <= 0
        or maximum_prior_bytes_per_factor > MAX_STARTUP_KNOWLEDGE_BYTES
    ):
        raise ValueError("predictive-prior per-factor byte budget is invalid")
    prior_budget = min(
        MAX_STARTUP_KNOWLEDGE_BYTES,
        maximum_prior_bytes_per_factor * max(1, informative_count),
    )
    literature_values = [
        float(row["probability_true"])
        for row in cards["literature"]["factors"]
    ]
    permutation_identifiable = (
        informative_count >= 2
        and max(literature_values) - min(literature_values) >= 0.15
    )
    arms = MAIN_ARMS
    if include_permuted and permutation_identifiable:
        cards["permuted"] = build_predictive_prior_card(
            compiled_prior, probability_mode="permuted"
        )
        arms = ALL_ARMS
    packet_hash = canonical_sha256(packet)
    compiled_hash = canonical_sha256(compiled_prior)
    reference_hash = canonical_sha256(reference_cases)
    headroom_hash = canonical_sha256(headroom_audit)
    source_binding, _ = freeze_source_bundle(
        source_root=package / "sources",
        bundle_store_root=output.parent / "source_bundles",
        evidence_snapshot_sha256=canonical_sha256(evidence),
        evidence_store_sha256=canonical_sha256(store),
    )
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in arms:
        arm_root = output / arm
        arm_root.mkdir()
        evidence_enabled = (
            arm == "EVIDENCE_ONLY" if isolate_probability else arm in EVIDENCE_ARMS
        )
        if evidence_enabled:
            atomic_write_json(arm_root / "evidence_packet.json", packet)
            atomic_write_json(
                arm_root / "source_bundle_binding.json", source_binding
            )
        card = None
        mode = "none"
        if arm in PRIOR_MODES:
            mode = PRIOR_MODES[arm]
            card = copy.deepcopy(cards[mode])
            if card.get("contract_version") != PREDICTIVE_PRIOR_CARD_CONTRACT:
                raise ValueError("invalid predictive-prior card projection")
            atomic_write_json(arm_root / "task_start_prior.json", card)
            curation_audit = build_predictive_prior_curation_audit(
                card, maximum_bytes=prior_budget
            )
            if curation_audit["status"] != "passed":
                raise ValueError("predictive-prior card failed curation audit")
            atomic_write_json(
                arm_root / "prior_curation_audit.json", curation_audit
            )
        evidence_bytes = len(canonical_json_bytes(packet)) if evidence_enabled else 0
        prior_bytes = len(canonical_json_bytes(card)) if card is not None else 0
        if prior_bytes > prior_budget:
            raise ValueError(
                f"{arm} predictive prior exceeds budget: "
                f"{prior_bytes} > {prior_budget} bytes"
            )
        startup_bytes = evidence_bytes + prior_bytes
        if startup_bytes > MAX_STARTUP_KNOWLEDGE_BYTES:
            raise ValueError(
                f"{arm} startup knowledge exceeds budget: "
                f"{startup_bytes} > {MAX_STARTUP_KNOWLEDGE_BYTES} bytes"
            )
        role, components = _control_role(
            arm, isolate_probability=isolate_probability
        )
        manifest: dict[str, object] = {
            "contract_version": (
                PREDICTIVE_ISOLATED_ARM_CONTRACT
                if isolate_probability
                else PREDICTIVE_ARM_CONTRACT
            ),
            "arm": arm,
            "task_id": compiled_prior["task_id"],
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if card is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": evidence_enabled,
            "prior_enabled": card is not None,
            "probability_mode": mode,
            "model_calls_per_round": 2,
            "prompt_profile": (
                "predictive_v8_isolated_base_probability"
                if isolate_probability
                else "predictive_v13_minimal"
            ),
            "scientific_hypothesis_contract": hypothesis_contract,
            "evidence_packet_sha256": packet_hash if evidence_enabled else None,
            "factor_text_sha256": card["factor_text_sha256"] if card else None,
            "predictive_prior_sha256": compiled_hash,
            "reference_cases_sha256": reference_hash,
            "headroom_audit_sha256": headroom_hash,
            "control_role": role,
            "intervention_components": components,
            "agent_evidence_bytes": evidence_bytes,
            "agent_prior_bytes": prior_bytes,
            "agent_startup_knowledge_bytes": startup_bytes,
            "agent_startup_knowledge_limit_bytes": MAX_STARTUP_KNOWLEDGE_BYTES,
            "raw_candidate_scoring_required": True,
            "fallback_primary_metric_allowed": False,
            "files": _file_manifest(arm_root),
        }
        errors = validate_predictive_prior_arm_manifest(manifest)
        if errors:
            raise ValueError("; ".join(errors))
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests


def generate_predictive_prior_v14_arms(
    *,
    package_root: Path,
    reference_cases: dict[str, Any],
    compiled_prior: dict[str, Any],
    headroom_audit: dict[str, Any],
    output_root: Path,
    include_permuted: bool = True,
) -> dict[str, dict[str, object]]:
    """Generate V14 arms that sample a state instead of exposing probabilities."""
    manifests = generate_predictive_prior_v13_arms(
        package_root=package_root,
        reference_cases=reference_cases,
        compiled_prior=compiled_prior,
        headroom_audit=headroom_audit,
        output_root=output_root,
        include_permuted=include_permuted,
    )
    output = output_root.expanduser().resolve()
    package = package_root.expanduser().resolve()
    store = _load_json(package / "evidence_store.json")
    balanced_packet = _build_balanced_state_evidence_packet(
        package, store, compiled_prior
    )
    balanced_packet_hash = canonical_sha256(balanced_packet)
    balanced_evidence_bytes = len(canonical_json_bytes(balanced_packet))
    upgraded: dict[str, dict[str, object]] = {}
    for arm, source in manifests.items():
        prior_enabled = arm in PRIOR_MODES
        arm_root = output / arm
        if arm in EVIDENCE_ARMS:
            atomic_write_json(arm_root / "evidence_packet.json", balanced_packet)
        manifest = copy.deepcopy(source)
        manifest.update(
            {
                "contract_version": PREDICTIVE_STATE_ARM_CONTRACT,
                "prompt_profile": "predictive_v14_state_sample",
                "prior_delivery_mode": (
                    "controller_private_probability_to_agent_state_sample"
                    if prior_enabled
                    else "none"
                ),
                "startup_sampler_contract": (
                    PREDICTIVE_STATE_AUDIT_CONTRACT if prior_enabled else None
                ),
                "agent_state_card_contract": (
                    PREDICTIVE_STATE_CARD_CONTRACT if prior_enabled else None
                ),
                "evidence_packet_sha256": (
                    balanced_packet_hash if arm in EVIDENCE_ARMS else None
                ),
                "agent_evidence_bytes": (
                    balanced_evidence_bytes if arm in EVIDENCE_ARMS else 0
                ),
            }
        )
        manifest["agent_startup_knowledge_bytes"] = int(
            manifest["agent_evidence_bytes"]
        ) + int(manifest["agent_prior_bytes"])
        if (
            int(manifest["agent_startup_knowledge_bytes"])
            > MAX_STARTUP_KNOWLEDGE_BYTES
        ):
            raise ValueError(
                f"{arm} V14 startup knowledge exceeds budget: "
                f"{manifest['agent_startup_knowledge_bytes']} > "
                f"{MAX_STARTUP_KNOWLEDGE_BYTES} bytes"
            )
        components = dict(manifest["intervention_components"])
        components.update(
            {
                "probability_information": False,
                "probability_information_visible_to_agent": False,
                "predictive_state_advisory": prior_enabled,
                "task_matched_state_distribution": arm == "LITERATURE_PRIOR",
                "common_random_number_sampling": prior_enabled,
            }
        )
        manifest["intervention_components"] = components
        manifest["control_role"] = {
            "NATIVE": "cold_start_system_effect_reference",
            "EVIDENCE_ONLY": "retrieved_excerpt_semantics",
            "UNIFORM_PRIOR": "neutral_state_sampling_distribution",
            "LITERATURE_PRIOR": "reference_class_state_sampling_distribution",
            "PERMUTED_PRIOR": "probability_assignment_specificity",
        }[arm]
        manifest["files"] = _file_manifest(arm_root)
        errors = validate_predictive_state_arm_manifest(manifest)
        if errors:
            raise ValueError("; ".join(errors))
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        upgraded[arm] = manifest
    return upgraded
