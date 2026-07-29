#!/usr/bin/env python3
"""Generate deterministic V3 task-start prior arms."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.fixed_task_prior import (
    assignment_specificity_diagnostics,
    build_task_start_prior,
    factor_text_sha256,
    prior_actionability_diagnostics,
    validate_task_start_prior,
)
from scripts.fixed_prior_admission import validate_fixed_prior_admission
from scripts.fixed_prior_decision import validate_factor_decision_bridge
from scripts.latent_scientific_prior import (
    contains_route_directive,
    latent_prior_fixture_mode,
    validate_latent_scientific_prior,
)
from scripts.local_evidence_store import (
    EVIDENCE_RESULTS_CONTRACT,
    validate_local_evidence_store,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


ARM_CONTRACT = "egab.fixed_prior_arm.v1"
DECISION_ARM_CONTRACT = "egab.fixed_prior_arm.v2"
MAX_COMPACT_EVIDENCE_BYTES = 6_000
MAX_STARTUP_KNOWLEDGE_BYTES = 12_000
MAIN_ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
DIAGNOSTIC_ARMS = ("PERMUTED_PRIOR",)
ALL_ARMS = (*MAIN_ARMS, *DIAGNOSTIC_ARMS)
LEGACY_ARMS = ("CORRECT_PRIOR", "INVERTED_PRIOR")
SUPPORTED_ARMS = (*ALL_ARMS, *LEGACY_ARMS)
EVIDENCE_ARMS = set(ALL_ARMS) - {"NATIVE"}
PRIOR_MODES = {
    "UNIFORM_PRIOR": "uniform",
    "LITERATURE_PRIOR": "literature",
    "PERMUTED_PRIOR": "permuted",
}


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_text_preserving_newlines(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="strict", newline="") as stream:
        return stream.read()


def _neutral_factor_content(factor: dict[str, Any]) -> str:
    proposition = str(factor.get("proposition") or "").strip()
    implications = factor.get("observable_implications")
    scopes = factor.get("scope_conditions")
    if not proposition or not isinstance(implications, list) or not implications:
        raise ValueError("fixed evidence factor requires a proposition and implications")
    if not all(isinstance(value, str) and value.strip() for value in implications):
        raise ValueError("fixed evidence implications must be non-empty strings")
    if not isinstance(scopes, list) or not all(
        isinstance(value, str) and value.strip() for value in scopes
    ):
        raise ValueError("fixed evidence scope conditions must be strings")
    if any(
        contains_route_directive(value)
        for value in (proposition, *implications, *scopes)
    ):
        raise ValueError("Agent-facing factor contains route-directive language")
    return "\n".join(
        [
            f"Task property: {proposition}",
            "Observable implications:",
            *(f"- {value.strip()}" for value in implications),
        ]
    )


def _agent_prior_context_for_budget(prior: dict[str, Any]) -> dict[str, object]:
    """Mirror the agent-round compact prior used after bundle validation."""
    decision_prior = prior.get("contract_version") == "egab.task_start_factor_prior.v2"
    factors: list[dict[str, object]] = []
    for row in prior["factors"]:
        factor: dict[str, object] = {
            "factor_id": row["factor_id"],
            "factor_type": row["factor_type"],
            "question": row["question"],
            "state_true": row["state_true"],
            "state_false": row["state_false"],
            "scope_conditions": row["scope_conditions"],
            "observable_implications": row["observable_implications"],
            "probability_true": row["probability_true"],
            "probability_false": row["probability_false"],
            "log_odds_true": round(
                math.log(
                    float(row["probability_true"])
                    / float(row["probability_false"])
                ),
                12,
            ),
        }
        factors.append(factor)
    return {
        "contract_version": "egab.agent_task_start_prior.v5"
        if decision_prior
        else "egab.agent_task_start_prior.v3",
        "task_id": prior["task_id"],
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "nonexclusive_marginal_coordinates",
        "joint_model": "independent_bernoulli_maximum_entropy",
        "conditioning_mode": "continuous_expected_utility",
        "decision_rule": "synthesize_one_open_space_hypothesis_for_expected_utility",
        "factor_count": prior["factor_count"],
        "factors": factors,
    }


def build_frozen_evidence_packet(
    package_root: Path,
    evidence_store: dict[str, Any],
    latent_prior: dict[str, Any],
) -> dict[str, object]:
    for factor in latent_prior.get("properties", []):
        if isinstance(factor, dict):
            _neutral_factor_content(factor)
    evidence_snapshot = _load_json(package_root / "evidence.json")
    evidence_rows = evidence_snapshot.get("evidence")
    if not isinstance(evidence_rows, list) or not evidence_rows:
        raise ValueError("fixed evidence packet requires accepted evidence rows")
    document_ids = {
        (str(row["source_id"]), str(row["path"])): str(row["document_id"])
        for row in evidence_store.get("documents", [])
        if isinstance(row, dict)
    }
    rows: list[dict[str, object]] = []
    for evidence in evidence_rows:
        if not isinstance(evidence, dict):
            continue
        evidence_id = str(evidence.get("evidence_id") or "").strip()
        source_id = str(evidence.get("source_id") or "").strip()
        quote = str(evidence.get("quote") or "")
        locator_payload = evidence.get("locator")
        artifact = (
            str(locator_payload.get("artifact") or "")
            if isinstance(locator_payload, dict)
            else ""
        )
        if not evidence_id or not source_id or not artifact or not quote:
            raise ValueError("fixed evidence row is missing identity, locator, or quote")
        path_value = f"sources/{source_id}/{artifact}"
        source_path = package_root.joinpath(*PurePosixPath(path_value).parts)
        if not source_path.is_file() or quote not in _read_text_preserving_newlines(
            source_path
        ):
            raise ValueError(f"fixed evidence quote is not exact source text: {evidence_id}")
        document_id = document_ids.get((source_id, path_value))
        if document_id is None:
            raise ValueError(
                f"fixed evidence locator has no declared document: {source_id}/{path_value}"
            )
        locator = json.dumps(
            locator_payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        )
        rows.append(
            {
                "query_id": evidence_id,
                "query": str(evidence.get("claim") or evidence_id),
                "purpose": str(evidence.get("task_relation") or "Understand the task."),
                "hits": [
                    {
                        "rank": 1,
                        "score": 1.0,
                        "document_id": document_id,
                        "source_id": source_id,
                        "path": path_value,
                        "locator": locator,
                        "excerpt_sha256": hashlib.sha256(
                            quote.encode("utf-8")
                        ).hexdigest(),
                        "content": quote,
                    }
                ],
            }
        )
    if not rows:
        raise ValueError("fixed evidence packet must contain at least one exact excerpt")
    rows.sort(key=lambda row: str(row["query_id"]))
    return {
        "contract_version": EVIDENCE_RESULTS_CONTRACT,
        "task_id": latent_prior["task_id"],
        "round": 0,
        "store_sha256": canonical_sha256(evidence_store),
        "top_k": max(len(row["hits"]) for row in rows),
        "results": rows,
    }


def build_compact_evidence_packet(
    package_root: Path,
    evidence_store: dict[str, Any],
    latent_prior: dict[str, Any],
    *,
    balance_states: bool = False,
) -> dict[str, object]:
    """Retain compact exact excerpts, optionally one per factor state."""
    full = build_frozen_evidence_packet(package_root, evidence_store, latent_prior)
    by_evidence_id = {
        str(row["query_id"]): row for row in full["results"]
    }
    selected: dict[str, dict[str, object]] = {}
    for factor in latent_prior.get("properties", []):
        if not isinstance(factor, dict):
            continue
        counter = set(str(value) for value in factor.get("counterevidence_ids", []))
        positive_ids = [
            str(value)
            for value in factor.get("evidence_ids", [])
            if str(value) not in counter and str(value) in by_evidence_id
        ]
        negative_ids = [
            str(value)
            for value in factor.get("evidence_ids", [])
            if str(value) in counter and str(value) in by_evidence_id
        ]
        candidate_groups = [positive_ids, negative_ids] if balance_states else [positive_ids]
        if not positive_ids and not balance_states:
            fallback_ids = [
                str(value)
                for value in factor.get("evidence_ids", [])
                if str(value) in by_evidence_id
            ]
            candidate_groups = [fallback_ids]
        if not candidate_groups or any(not values for values in candidate_groups):
            raise ValueError(
                f"factor {factor.get('property_id')} lacks the required exact evidence excerpts"
            )
        for evidence_ids in candidate_groups:
            chosen = min(
                evidence_ids,
                key=lambda evidence_id: (
                    len(
                        str(by_evidence_id[evidence_id]["hits"][0]["content"]).encode(
                            "utf-8"
                        )
                    ),
                    evidence_id,
                ),
            )
            selected[chosen] = by_evidence_id[chosen]
    compact_results: list[dict[str, object]] = []
    for key in sorted(selected):
        row = selected[key]
        hits = row.get("hits")
        if not isinstance(hits, list) or len(hits) != 1 or not isinstance(hits[0], dict):
            raise ValueError("compact evidence result must contain one hit")
        hit = hits[0]
        compact_hit = {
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
        compact_results.append(
            {
                "query_id": row["query_id"],
                "query": (
                    str(row["query"])
                    if len(str(row["query"])) <= 96
                    else str(row["query"])[:93] + "..."
                ),
                "purpose": row["purpose"],
                "hits": [compact_hit],
            }
        )
    packet = {
        **{
            key: value
            for key, value in full.items()
            if key not in {"results", "store_sha256"}
        },
        "top_k": 1,
        "results": compact_results,
    }
    size = len(canonical_json_bytes(packet))
    if size > MAX_COMPACT_EVIDENCE_BYTES:
        raise ValueError(
            "compact evidence packet exceeds the agent context budget: "
            f"{size} > {MAX_COMPACT_EVIDENCE_BYTES} bytes"
        )
    return packet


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


def _permuted_probability_control(literature: dict[str, Any]) -> dict[str, Any]:
    errors = validate_task_start_prior(literature)
    if errors:
        raise ValueError("; ".join(errors))
    projected = copy.deepcopy(literature)
    factors = projected["factors"]
    probability_fields = [
        (
            row["probability_true"],
            row["probability_false"],
            row["informative"],
        )
        for row in factors
    ]
    rotated = [*probability_fields[1:], probability_fields[0]]
    for row, values in zip(factors, rotated, strict=True):
        row["probability_true"], row["probability_false"], row["informative"] = values
    projected["probability_mode"] = "permuted"
    projected["informative_factor_count"] = sum(
        bool(row["informative"]) for row in factors
    )
    projected["prior_readiness"] = (
        "ready" if projected["informative_factor_count"] >= 1 else "abstain"
    )
    errors = validate_task_start_prior(projected)
    if errors:
        raise ValueError("; ".join(errors))
    return projected


def _project_decision_bridge(
    bridge: dict[str, Any], eligible_factor_ids: list[str]
) -> dict[str, Any]:
    by_id = {str(row["factor_id"]): row for row in bridge["factors"]}
    missing = [factor_id for factor_id in eligible_factor_ids if factor_id not in by_id]
    if missing:
        raise ValueError(f"admission references unknown decision factors: {missing}")
    projected = copy.deepcopy(bridge)
    projected["factors"] = [
        copy.deepcopy(by_id[factor_id]) for factor_id in eligible_factor_ids
    ]
    projected["factor_count"] = len(eligible_factor_ids)
    errors = validate_factor_decision_bridge(projected)
    if errors:
        raise ValueError("; ".join(errors))
    return projected


def _project_task_start_prior(
    prior: dict[str, Any],
    eligible_factor_ids: list[str],
    *,
    decision_bridge_sha256: str,
) -> dict[str, Any]:
    errors = validate_task_start_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    by_id = {str(row["factor_id"]): row for row in prior["factors"]}
    missing = [factor_id for factor_id in eligible_factor_ids if factor_id not in by_id]
    if missing:
        raise ValueError(f"admission references unknown prior factors: {missing}")
    projected = copy.deepcopy(prior)
    projected["factors"] = [
        copy.deepcopy(by_id[factor_id]) for factor_id in eligible_factor_ids
    ]
    projected["factor_count"] = len(eligible_factor_ids)
    projected["informative_factor_count"] = sum(
        bool(row["informative"]) for row in projected["factors"]
    )
    projected["prior_readiness"] = (
        "ready" if projected["informative_factor_count"] >= 1 else "abstain"
    )
    projected["decision_bridge_sha256"] = decision_bridge_sha256
    projected["factor_text_sha256"] = factor_text_sha256(projected)
    errors = validate_task_start_prior(projected)
    if errors:
        raise ValueError("; ".join(errors))
    return projected


def _project_latent_properties(
    latent_prior: dict[str, Any], eligible_factor_ids: list[str]
) -> dict[str, Any]:
    by_id = {
        str(row["property_id"]): row for row in latent_prior.get("properties", [])
    }
    missing = [factor_id for factor_id in eligible_factor_ids if factor_id not in by_id]
    if missing:
        raise ValueError(f"admission references unknown latent factors: {missing}")
    projected = copy.deepcopy(latent_prior)
    projected["properties"] = [
        copy.deepcopy(by_id[factor_id]) for factor_id in eligible_factor_ids
    ]
    projected["property_count"] = len(eligible_factor_ids)
    projected["sampling_eligible_property_count"] = sum(
        bool(row.get("sampling_eligible")) for row in projected["properties"]
    )
    projected["prior_readiness"] = (
        "ready" if projected["sampling_eligible_property_count"] else "abstain"
    )
    return projected


def generate_fixed_prior_arms(
    package_root: Path,
    output_root: Path,
    *,
    include_permuted: bool = False,
    robustness_report: dict[str, Any] | None = None,
) -> dict[str, dict[str, object]]:
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"fixed-prior arm output already exists: {output}")
    prior = _load_json(package / "latent_prior.json")
    store = _load_json(package / "evidence_store.json")
    prior_errors = validate_latent_scientific_prior(
        prior, fixture_mode=latent_prior_fixture_mode(prior)
    )
    store_errors = validate_local_evidence_store(store, root=package)
    if prior_errors or store_errors:
        raise ValueError("; ".join([*prior_errors, *store_errors]))
    if prior.get("prior_readiness") == "abstain":
        raise ValueError(
            "fixed-prior readiness is abstain; treatment generation is refused"
        )
    packet = build_frozen_evidence_packet(package, store, prior)
    packet_hash = canonical_sha256(packet)
    uniform_prior = build_task_start_prior(prior, probability_mode="uniform")
    literature_prior = build_task_start_prior(prior, probability_mode="literature")
    if robustness_report is not None:
        from scripts.prior_source_robustness import neutralize_fragile_factors

        literature_prior = neutralize_fragile_factors(
            literature_prior, robustness_report
        )
    projected_priors = {
        "uniform": uniform_prior,
        "literature": literature_prior,
        "permuted": _permuted_probability_control(literature_prior),
    }
    arms = ALL_ARMS if include_permuted else MAIN_ARMS
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in arms:
        arm_root = output / arm
        arm_root.mkdir()
        if arm in EVIDENCE_ARMS:
            atomic_write_json(arm_root / "evidence_packet.json", packet)
        projected = None
        probability_mode = "none"
        if arm in PRIOR_MODES:
            probability_mode = PRIOR_MODES[arm]
            projected = copy.deepcopy(projected_priors[probability_mode])
            errors = validate_task_start_prior(projected)
            if errors:
                raise ValueError("; ".join(errors))
            atomic_write_json(arm_root / "task_start_prior.json", projected)
        manifest: dict[str, object] = {
            "contract_version": ARM_CONTRACT,
            "arm": arm,
            "task_id": prior["task_id"],
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if projected is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": arm in EVIDENCE_ARMS,
            "prior_enabled": projected is not None,
            "probability_mode": probability_mode,
            "prior_actionability": (
                prior_actionability_diagnostics(projected)
                if projected is not None
                else None
            ),
            "model_calls_per_round": 2,
            "evidence_packet_sha256": packet_hash if arm in EVIDENCE_ARMS else None,
            "factor_text_sha256": (
                projected["factor_text_sha256"] if projected is not None else None
            ),
            "files": _file_manifest(arm_root),
        }
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests


def _control_role(arm: str) -> tuple[str, dict[str, bool]]:
    roles = {
        "NATIVE": "cold_start_system_effect_reference",
        "EVIDENCE_ONLY": "retrieved_excerpt_semantics",
        "UNIFORM_PRIOR": "factor_semantics_without_probability_information",
        "LITERATURE_PRIOR": "source_grounded_probability_assignment",
        "PERMUTED_PRIOR": "assignment_specificity_diagnostic",
    }
    return roles[arm], {
        "retrieved_excerpt_semantics": arm != "NATIVE",
        "factor_semantics": arm in PRIOR_MODES,
        "probability_information": arm in {
            "LITERATURE_PRIOR",
            "PERMUTED_PRIOR",
        },
        "task_matched_probability_assignment": arm == "LITERATURE_PRIOR",
    }


def generate_fixed_prior_v12_arms(
    package_root: Path,
    admission_audit: dict[str, Any],
    native_hypothesis: dict[str, Any],
    output_root: Path,
) -> dict[str, dict[str, object]]:
    """Generate V12 arms only after a bound treatment-blind admission passes."""
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"fixed-prior arm output already exists: {output}")
    latent = _load_json(package / "latent_prior.json")
    store = _load_json(package / "evidence_store.json")
    bridge = _load_json(package / "factor_decision_bridge.json")
    task_contract = _load_json(package / "task_contract.json")
    robustness = _load_json(package / "prior_robustness.json")
    latent_errors = validate_latent_scientific_prior(
        latent, fixture_mode=latent_prior_fixture_mode(latent)
    )
    store_errors = validate_local_evidence_store(store, root=package)
    bridge_errors = validate_factor_decision_bridge(bridge, latent_prior=latent)
    if latent_errors or store_errors or bridge_errors:
        raise ValueError(
            "; ".join([*latent_errors, *store_errors, *bridge_errors])
        )
    from scripts.prior_source_robustness import neutralize_fragile_factors

    literature = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    literature = neutralize_fragile_factors(literature, robustness)
    admission_errors = validate_fixed_prior_admission(
        admission_audit,
        prior=literature,
        decision_bridge=bridge,
        task_contract=task_contract,
        native_hypothesis=native_hypothesis,
        source_robustness=robustness,
    )
    if admission_errors:
        raise ValueError("; ".join(admission_errors))
    if admission_audit.get("status") != "admitted":
        raise ValueError("treatment generation blocked by fixed-prior admission")
    eligible_factor_ids = [
        str(value) for value in admission_audit.get("eligible_factor_ids", [])
    ]
    if not eligible_factor_ids:
        raise ValueError("admitted treatment requires eligible factors")
    projected_bridge = _project_decision_bridge(bridge, eligible_factor_ids)
    projected_bridge_sha256 = canonical_sha256(projected_bridge)
    literature = _project_task_start_prior(
        literature,
        eligible_factor_ids,
        decision_bridge_sha256=projected_bridge_sha256,
    )
    projected_latent = _project_latent_properties(latent, eligible_factor_ids)
    packet = build_compact_evidence_packet(package, store, projected_latent)
    packet_hash = canonical_sha256(packet)
    uniform = build_task_start_prior(
        latent, probability_mode="uniform", decision_bridge=bridge
    )
    uniform = _project_task_start_prior(
        uniform,
        eligible_factor_ids,
        decision_bridge_sha256=projected_bridge_sha256,
    )
    projected_priors: dict[str, dict[str, Any]] = {
        "uniform": uniform,
        "literature": literature,
    }
    assignment_specificity = assignment_specificity_diagnostics(literature)
    arms = MAIN_ARMS
    if assignment_specificity["status"] == "ready":
        projected_priors["permuted"] = _permuted_probability_control(literature)
        arms = ALL_ARMS
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in arms:
        arm_root = output / arm
        arm_root.mkdir()
        if arm in EVIDENCE_ARMS:
            atomic_write_json(arm_root / "evidence_packet.json", packet)
        projected = None
        probability_mode = "none"
        if arm in PRIOR_MODES:
            probability_mode = PRIOR_MODES[arm]
            projected = copy.deepcopy(projected_priors[probability_mode])
            errors = validate_task_start_prior(projected)
            if errors:
                raise ValueError("; ".join(errors))
            atomic_write_json(arm_root / "task_start_prior.json", projected)
        evidence_bytes = (
            len(canonical_json_bytes(packet)) if arm in EVIDENCE_ARMS else 0
        )
        prior_bytes = (
            len(canonical_json_bytes(_agent_prior_context_for_budget(projected)))
            if projected is not None
            else 0
        )
        startup_bytes = evidence_bytes + prior_bytes
        if startup_bytes > MAX_STARTUP_KNOWLEDGE_BYTES:
            raise ValueError(
                f"{arm} startup knowledge exceeds context budget: "
                f"{startup_bytes} > {MAX_STARTUP_KNOWLEDGE_BYTES} bytes"
            )
        control_role, components = _control_role(arm)
        manifest: dict[str, object] = {
            "contract_version": DECISION_ARM_CONTRACT,
            "arm": arm,
            "task_id": latent["task_id"],
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if projected is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": arm in EVIDENCE_ARMS,
            "prior_enabled": projected is not None,
            "probability_mode": probability_mode,
            "prior_actionability": (
                prior_actionability_diagnostics(projected)
                if projected is not None
                else None
            ),
            "model_calls_per_round": 2,
            "evidence_packet_sha256": (
                packet_hash if arm in EVIDENCE_ARMS else None
            ),
            "factor_text_sha256": (
                projected["factor_text_sha256"] if projected is not None else None
            ),
            "decision_bridge_sha256": projected_bridge_sha256,
            "admission_audit_sha256": canonical_sha256(admission_audit),
            "control_role": control_role,
            "intervention_components": components,
            "agent_evidence_bytes": evidence_bytes,
            "agent_prior_bytes": prior_bytes,
            "agent_startup_knowledge_bytes": startup_bytes,
            "agent_startup_knowledge_limit_bytes": MAX_STARTUP_KNOWLEDGE_BYTES,
            "files": _file_manifest(arm_root),
        }
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root", type=Path)
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--include-permuted", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifests = generate_fixed_prior_arms(
        args.package_root,
        args.output_root,
        include_permuted=args.include_permuted,
    )
    print(json.dumps(manifests, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
