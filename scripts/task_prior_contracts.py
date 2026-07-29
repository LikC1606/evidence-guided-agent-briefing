#!/usr/bin/env python3
"""Canonical contracts and deterministic helpers for task-local soft priors."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path


TASK_CONTRACT = "egab.task_prior_task_contract.v1"
QUERY_CONTRACT = "egab.task_prior_queries.v1"
EVIDENCE_CONTRACT = "egab.task_prior_evidence.v1"
SOFT_PRIOR_CONTRACT = "egab.soft_prior.v1"
BAYESIAN_PRIOR_CONTRACT = "egab.bayesian_prior.v1"
BAYESIAN_PRIOR_V2_CONTRACT = "egab.bayesian_prior.v2"
MANIFEST_CONTRACT = "egab.task_prior_manifest.v1"
PRIOR_TRACE_CONTRACT = "egab.prior_use_trace.v2"
QUERY_BUCKETS = ["benchmark", "baseline", "method", "implementation", "failure", "recent"]
PRIOR_CONTEXT_FIELDS = {
    "timing",
    "visibility",
    "descriptors",
    "exchangeability_scope",
    "excluded_information",
}
PRIOR_CONTEXT_FORBIDDEN_OUTCOME_TERMS = (
    "target labels",
    "target values",
    "validation metrics",
    "endpoint metrics",
    "test metrics",
    "residuals",
    "fitted-error summaries",
    "endpoint outcomes",
    "hidden benchmark identity",
    "hidden task id",
    "sibling trajectories",
    "current-run feedback",
)


def canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def evidence_snapshot_sha256(payload: object) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(canonical_json_bytes(payload))
    os.replace(temporary, path)


def _nonempty_string_list(value: object, *, allow_empty: bool) -> bool:
    return (
        isinstance(value, list)
        and (allow_empty or bool(value))
        and all(isinstance(item, str) and bool(item.strip()) for item in value)
    )


def _validate_task_contract(
    payload: object, *, required_prior_context_visibility: str
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != TASK_CONTRACT:
        return ["invalid task contract"]
    errors: list[str] = []
    scalar_fields = ["task_objective", "benchmark", "budget", "known_baseline", "reproduction_target"]
    required_lists = ["primary_metrics", "allowed_edits", "forbidden_edits", "forbidden_inputs"]
    optional_lists = [
        "secondary_metrics",
        "task_visible_local_files",
        "source_constraints",
        "fixed_conditions",
        "available_capabilities",
        "protected_edit_markers",
    ]
    for field in scalar_fields:
        if not isinstance(payload.get(field), str) or not str(payload[field]).strip():
            errors.append(f"{field} must be non-empty")
    for field in required_lists:
        if not _nonempty_string_list(payload.get(field), allow_empty=False):
            errors.append(f"{field} must be a non-empty list")
    for field in optional_lists:
        if field not in payload:
            continue
        if not _nonempty_string_list(payload.get(field), allow_empty=True):
            errors.append(f"{field} must be a list of non-empty strings")
    prior_context = payload.get("prior_context")
    if prior_context is not None:
        if not isinstance(prior_context, dict) or set(prior_context) != PRIOR_CONTEXT_FIELDS:
            errors.append("prior_context fields do not match the contract")
        else:
            if prior_context.get("timing") != "frozen_before_first_attempt":
                errors.append(
                    "prior_context timing must be frozen_before_first_attempt"
                )
            if prior_context.get("visibility") != required_prior_context_visibility:
                errors.append(
                    "prior_context visibility must be "
                    f"{required_prior_context_visibility}"
                )
            if not _nonempty_string_list(
                prior_context.get("descriptors"), allow_empty=False
            ):
                errors.append("prior_context descriptors must be a non-empty list")
            if not isinstance(
                prior_context.get("exchangeability_scope"), str
            ) or not str(prior_context["exchangeability_scope"]).strip():
                errors.append("prior_context exchangeability_scope must be non-empty")
            if not _nonempty_string_list(
                prior_context.get("excluded_information"), allow_empty=False
            ):
                errors.append(
                    "prior_context excluded_information must be a non-empty list"
                )
            descriptors = prior_context.get("descriptors")
            scope = prior_context.get("exchangeability_scope")
            if _nonempty_string_list(descriptors, allow_empty=False) and isinstance(
                scope, str
            ):
                inferential_context = " ".join([*descriptors, scope]).lower()
                forbidden = [
                    term
                    for term in PRIOR_CONTEXT_FORBIDDEN_OUTCOME_TERMS
                    if term in inferential_context
                ]
                if forbidden:
                    errors.append(
                        "prior_context descriptors and exchangeability_scope contain "
                        f"forbidden outcome information: {', '.join(forbidden)}"
                    )
    return errors


def validate_task_contract(payload: object) -> list[str]:
    return _validate_task_contract(
        payload, required_prior_context_visibility="shared_with_all_arms"
    )


def validate_prior_compiler_task_contract(payload: object) -> list[str]:
    return _validate_task_contract(
        payload,
        required_prior_context_visibility="controller_prior_compilation_only",
    )


def validate_query_plan(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != QUERY_CONTRACT:
        return ["invalid query contract"]
    rows = payload.get("queries")
    if not isinstance(rows, list):
        return ["queries must be a list"]
    errors: list[str] = []
    buckets = [str(row.get("bucket", "")) for row in rows if isinstance(row, dict)]
    if buckets != QUERY_BUCKETS:
        errors.append(
            "query buckets must equal benchmark, baseline, method, implementation, failure, recent"
        )
    query_ids = [str(row.get("query_id", "")) for row in rows if isinstance(row, dict)]
    if (
        len(query_ids) != len(rows)
        or len(query_ids) != len(set(query_ids))
        or any(not value for value in query_ids)
    ):
        errors.append("query_id values must be present and unique")
    for row in rows:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(field), str) and bool(str(row[field]).strip())
            for field in ("query", "success_signal")
        ):
            errors.append("every query requires query and success_signal")
    return errors


def validate_evidence_snapshot(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != EVIDENCE_CONTRACT:
        return ["invalid evidence contract"]
    sources = payload.get("sources")
    evidence = payload.get("evidence")
    if not isinstance(sources, list) or not isinstance(evidence, list):
        return ["sources and evidence must be lists"]
    errors: list[str] = []
    source_ids = [str(row.get("source_id", "")) for row in sources if isinstance(row, dict)]
    if len(source_ids) != len(sources) or any(not value for value in source_ids):
        errors.append("every source requires source_id")
    if len(source_ids) != len(set(source_ids)):
        errors.append("duplicate source_id")
    evidence_ids = [str(row.get("evidence_id", "")) for row in evidence if isinstance(row, dict)]
    if len(evidence_ids) != len(evidence) or any(not value for value in evidence_ids):
        errors.append("every evidence record requires evidence_id")
    if len(evidence_ids) != len(set(evidence_ids)):
        errors.append("duplicate evidence_id")
    for row in evidence:
        if not isinstance(row, dict):
            continue
        evidence_id = str(row.get("evidence_id", ""))
        if row.get("source_id") not in source_ids:
            errors.append(f"unresolved source for {evidence_id}")
        if row.get("evidence_kind") not in {"fact", "inference", "proposal"}:
            errors.append(f"invalid evidence kind for {evidence_id}")
        if row.get("review_status") != "accepted":
            errors.append(f"evidence {evidence_id} must be accepted")
        if row.get("confidence") not in {"low", "medium", "high"}:
            errors.append(f"invalid confidence for {evidence_id}")
        if row.get("evidence_kind") == "fact" and not str(row.get("quote", "")).strip():
            errors.append(f"fact {evidence_id} requires quote")
        if row.get("evidence_kind") == "fact" and not isinstance(row.get("locator"), dict):
            errors.append(f"fact {evidence_id} requires locator")
        for field in ("claim", "task_relation", "route_implication"):
            if not isinstance(row.get(field), str) or not str(row[field]).strip():
                errors.append(f"evidence {evidence_id} requires {field}")
        if not _nonempty_string_list(row.get("limitations"), allow_empty=True):
            errors.append(f"evidence {evidence_id} requires limitations list")
    return errors


def validate_soft_prior(payload: object, accepted_evidence_ids: set[str]) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != SOFT_PRIOR_CONTRACT:
        return ["invalid soft prior contract"]
    routes = payload.get("routes")
    if not isinstance(routes, list):
        return ["routes must be a list"]
    errors: list[str] = validate_task_contract(payload.get("task_contract"))
    route_ids = [str(row.get("route_id", "")) for row in routes if isinstance(row, dict)]
    priorities = [row.get("priority") for row in routes if isinstance(row, dict)]
    if len(route_ids) != len(routes) or any(not value for value in route_ids):
        errors.append("every route requires route_id")
    if len(route_ids) != len(set(route_ids)):
        errors.append("duplicate route_id")
    if len(priorities) != len(routes) or len(priorities) != len(set(priorities)):
        errors.append("duplicate route priority")
    for row in routes:
        if not isinstance(row, dict):
            continue
        route_id = str(row.get("route_id", ""))
        if row.get("advisory") is not True:
            errors.append(f"route {route_id} must be advisory")
        if row.get("role") not in {"baseline", "candidate", "fallback", "deferred"}:
            errors.append(f"invalid role for route {route_id}")
        ids = row.get("evidence_ids")
        if not isinstance(ids, list) or not ids:
            errors.append(f"route {route_id} requires evidence_ids")
        else:
            unresolved = sorted(set(ids) - accepted_evidence_ids)
            if unresolved:
                errors.append(f"route {route_id} has unresolved evidence: {', '.join(unresolved)}")
        experiment = row.get("first_experiment")
        if not isinstance(experiment, dict) or not all(
            experiment.get(key) for key in ("change", "fixed_conditions", "metrics")
        ):
            errors.append(f"route {route_id} requires complete first_experiment")
        for field in ("title", "hypothesis", "mechanism", "success_signal", "failure_signal", "pivot"):
            if not isinstance(row.get(field), str) or not str(row[field]).strip():
                errors.append(f"route {route_id} requires {field}")
        if row.get("estimated_cost") not in {"low", "medium", "high"}:
            errors.append(f"route {route_id} requires estimated_cost")
        if row.get("confidence") not in {"low", "medium", "high"}:
            errors.append(f"route {route_id} requires confidence")
        if not isinstance(row.get("priority"), int) or int(row["priority"]) < 1:
            errors.append(f"route {route_id} requires positive priority")
        if not _nonempty_string_list(row.get("assumptions"), allow_empty=True):
            errors.append(f"route {route_id} requires assumptions list")
    if not _nonempty_string_list(payload.get("uncertainties"), allow_empty=True):
        errors.append("uncertainties must be a list of non-empty strings")
    return errors


def validate_bayesian_prior(
    payload: object, accepted_evidence_ids: set[str]
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != BAYESIAN_PRIOR_CONTRACT:
        return ["invalid Bayesian prior contract"]
    legacy_shape = {**payload, "contract_version": SOFT_PRIOR_CONTRACT}
    errors = validate_soft_prior(legacy_shape, accepted_evidence_ids)
    routes = payload.get("routes")
    if not isinstance(routes, list) or len(routes) < 2:
        errors.append("Bayesian prior requires at least two routes")
        return errors
    probabilities: list[float] = []
    for route in routes:
        if not isinstance(route, dict):
            continue
        route_id = str(route.get("route_id", ""))
        if route.get("role") not in {"candidate", "fallback"}:
            errors.append(f"Bayesian route {route_id} must be candidate or fallback")
        probability = route.get("prior_probability")
        if (
            isinstance(probability, bool)
            or not isinstance(probability, (int, float))
            or not math.isfinite(float(probability))
            or not 0.0 < float(probability) < 1.0
        ):
            errors.append(f"route {route_id} prior_probability must be finite and in (0, 1)")
        else:
            probabilities.append(float(probability))
        log_score = route.get("prior_log_score")
        if (
            isinstance(log_score, bool)
            or not isinstance(log_score, (int, float))
            or not math.isfinite(float(log_score))
        ):
            errors.append(f"route {route_id} prior_log_score must be finite")
    if len(probabilities) == len(routes) and not math.isclose(
        sum(probabilities), 1.0, abs_tol=1e-9
    ):
        errors.append("route prior_probability values must sum to one")
    strength = payload.get("prior_strength")
    if (
        isinstance(strength, bool)
        or not isinstance(strength, (int, float))
        or not math.isfinite(float(strength))
        or not 0.0 <= float(strength) <= 1.0
    ):
        errors.append("prior_strength must be finite and in [0, 1]")
    entropy = payload.get("prior_entropy")
    if (
        isinstance(entropy, bool)
        or not isinstance(entropy, (int, float))
        or not math.isfinite(float(entropy))
        or float(entropy) < 0.0
    ):
        errors.append("prior_entropy must be finite and non-negative")
    if payload.get("prior_kind") not in {"evidence_conditioned", "uniform"}:
        errors.append("prior_kind must be evidence_conditioned or uniform")
    if not isinstance(payload.get("prior_transform"), dict):
        errors.append("prior_transform must be an object")
    return errors


def validate_bayesian_prior_v2(
    payload: object, accepted_evidence_ids: set[str]
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != BAYESIAN_PRIOR_V2_CONTRACT
    ):
        return ["invalid Bayesian prior v2 contract"]
    legacy_shape = {**payload, "contract_version": SOFT_PRIOR_CONTRACT}
    errors = validate_soft_prior(legacy_shape, accepted_evidence_ids)
    snapshot_hash = payload.get("evidence_snapshot_sha256")
    if (
        not isinstance(snapshot_hash, str)
        or len(snapshot_hash) != 64
        or any(character not in "0123456789abcdef" for character in snapshot_hash)
    ):
        errors.append("evidence_snapshot_sha256 must be a lowercase sha256 digest")

    routes = payload.get("routes")
    if not isinstance(routes, list) or len(routes) < 2:
        errors.append("Bayesian prior v2 requires at least two routes")
        return errors
    probabilities: list[float] = []
    raw_probabilities: list[float] = []
    finite_route_fields = (
        "reliability_weight_sum",
        "weighted_directional_sum",
        "route_log_evidence",
        "effective_evidence",
        "directional_certainty_sum",
        "agreement",
        "raw_gibbs_probability",
        "prior_probability",
    )
    nonnegative_fields = {
        "reliability_weight_sum",
        "effective_evidence",
        "directional_certainty_sum",
        "agreement",
        "raw_gibbs_probability",
        "prior_probability",
    }
    for route in routes:
        if not isinstance(route, dict):
            errors.append("every Bayesian prior v2 route must be an object")
            continue
        route_id = str(route.get("route_id", ""))
        if route.get("role") not in {"candidate", "fallback"}:
            errors.append(f"Bayesian route {route_id} must be candidate or fallback")
        for field in finite_route_fields:
            value = route.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
            ):
                errors.append(f"route {route_id} {field} must be finite")
            elif field in nonnegative_fields and float(value) < 0.0:
                errors.append(f"route {route_id} {field} must be non-negative")
        probability = route.get("prior_probability")
        raw_probability = route.get("raw_gibbs_probability")
        if isinstance(probability, (int, float)) and not isinstance(probability, bool):
            probabilities.append(float(probability))
        if isinstance(raw_probability, (int, float)) and not isinstance(raw_probability, bool):
            raw_probabilities.append(float(raw_probability))
    if len(probabilities) == len(routes) and not math.isclose(
        sum(probabilities), 1.0, abs_tol=1e-9
    ):
        errors.append("route prior_probability values must sum to one")
    if len(raw_probabilities) == len(routes) and not math.isclose(
        sum(raw_probabilities), 1.0, abs_tol=1e-9
    ):
        errors.append("route raw_gibbs_probability values must sum to one")

    for field in ("prior_strength", "coverage", "evidence_amount", "certainty", "agreement"):
        value = payload.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or not 0.0 <= float(value) <= 1.0
        ):
            errors.append(f"{field} must be finite and in [0, 1]")
    entropy = payload.get("prior_entropy")
    if (
        isinstance(entropy, bool)
        or not isinstance(entropy, (int, float))
        or not math.isfinite(float(entropy))
        or float(entropy) < 0.0
    ):
        errors.append("prior_entropy must be finite and non-negative")
    transform = payload.get("prior_transform")
    expected_transform_fields = {
        "name",
        "neutral_pseudocount",
        "temperature",
        "effective_evidence_target",
        "maximum_strength",
    }
    if not isinstance(transform, dict) or set(transform) != expected_transform_fields:
        errors.append("prior_transform must contain the exact v2 transform fields")
    elif transform.get("name") != "reliability_weighted_gibbs_with_uniform_shrinkage":
        errors.append("invalid v2 prior_transform name")
    if payload.get("prior_kind") not in {"evidence_conditioned", "uniform"}:
        errors.append("prior_kind must be evidence_conditioned or uniform")
    return errors
