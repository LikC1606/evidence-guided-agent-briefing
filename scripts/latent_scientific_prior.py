#!/usr/bin/env python3
"""Compile a frozen Bayesian prior over latent scientific properties."""

from __future__ import annotations

import copy
import math
import re
from pathlib import PurePosixPath
from typing import Any

from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import (
    evidence_snapshot_sha256,
    validate_evidence_snapshot,
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


LEGACY_LATENT_PRIOR_CANDIDATE_CONTRACT = "egab.latent_scientific_prior_candidate.v1"
LATENT_PRIOR_CANDIDATE_CONTRACT = "egab.latent_scientific_prior_candidate.v2"
LEGACY_LATENT_PRIOR_CONTRACT = "egab.latent_scientific_prior.v1"
LATENT_PRIOR_CONTRACT = "egab.latent_scientific_prior.v2"
PROPERTY_TYPES = {"property", "mechanism", "assumption", "failure_mode"}
CONFIDENCE_RELIABILITY = {"low": 0.4, "medium": 0.6, "high": 0.8}
PROPERTY_FIELDS = {
    "property_id",
    "property_type",
    "proposition",
    "scope_conditions",
    "observable_implications",
    "evidence_assessments",
}
ASSESSMENT_FIELDS = {
    "evidence_id",
    "relevance",
    "scope_match",
    "directional_support",
}
SOURCE_LOCATOR_FIELDS = {"source_id", "evidence_id", "path", "locator"}
COMPILED_PROPERTY_FIELDS = {
    "property_id",
    "property_type",
    "proposition",
    "scope_conditions",
    "observable_implications",
    "source_ids",
    "evidence_ids",
    "counterevidence_ids",
    "source_locators",
    "source_reliability",
    "source_contributions",
    "independent_source_count",
    "effective_evidence",
    "log_evidence",
    "uncapped_prior_probability",
    "prior_probability",
    "quality_gate_cap_reasons",
    "uncertainty",
    "sampling_eligible",
}
PRE_CAP_COMPILED_PROPERTY_FIELDS = COMPILED_PROPERTY_FIELDS - {
    "uncapped_prior_probability",
    "quality_gate_cap_reasons",
}
SOURCE_CONTRIBUTION_FIELDS = {
    "source_id",
    "evidence_ids",
    "mean_applicability",
    "source_reliability",
    "directional_support",
    "effective_evidence",
    "log_evidence_contribution",
}
ROUTE_DIRECTIVE = re.compile(
    r"\b(?:recommend(?:ed)?|prioriti[sz]e|try|implement|replace|switch)\b|"
    r"\b(?:must|should)\s+(?:be\s+)?(?:use[ds]?|adopt(?:ed)?|choose|select|run|fit|train)\b",
    re.IGNORECASE,
)
REALIZED_INTERVENTION_CONVENTION = re.compile(
    r"\b(?:task|benchmark|dataset|pipeline|training\s+data|train(?:ing)?\s+labels?|"
    r"public\s+training|targets?|labels?)\b"
    r"(?:(?![.!?]).){0,120}"
    r"\b(?:use(?:s|d)?|employ(?:s|ed)?|adopt(?:s|ed)?|appl(?:y|ies|ied)|"
    r"is|are|was|were|has|have)\b"
    r"(?:(?![.!?]).){0,80}"
    r"\b(?:cap(?:ped|ping)?|clip(?:ped|ping)?|truncat(?:e|ed|ion)|"
    r"normali[sz](?:e|ed|ation)|standardi[sz](?:e|ed|ation)|"
    r"imput(?:e|ed|ation)|smooth(?:ed|ing)?|augment(?:ed|ation)?|"
    r"regulari[sz](?:e|ed|ation)|preprocess(?:ed|ing)?|transform(?:ed|ation)?)\b",
    re.IGNORECASE,
)
HIGH_CONFIDENCE_PRIOR = 0.7
QUALITY_GATE_CAP_REASONS = {
    "missing_explicit_counterevidence",
    "missing_task_relevant_counterevidence",
    "missing_task_repository_evidence",
}
COUNTEREVIDENCE_MIN_RELEVANCE = 0.5
COUNTEREVIDENCE_MIN_SCOPE_MATCH = 0.5
COUNTEREVIDENCE_MAX_SUPPORT = -0.2
MIN_INDEPENDENT_SOURCES_FOR_SAMPLING = 1


def contains_route_directive(value: str) -> bool:
    return ROUTE_DIRECTIVE.search(value) is not None


def contains_realized_intervention_convention(value: str) -> bool:
    return REALIZED_INTERVENTION_CONVENTION.search(value) is not None


def _number(value: object, lower: float, upper: float, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or not lower <= float(value) <= upper
    ):
        raise ValueError(f"{field} must be finite and in [{lower}, {upper}]")
    return float(value)


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value.strip()


def _strings(value: object, field: str) -> list[str]:
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"{field} must be a non-empty string list")
    return [str(item).strip() for item in value]


def _locator_text(locator: dict[str, object]) -> str:
    start = locator.get("character_start")
    end = locator.get("character_end")
    if isinstance(start, int) and isinstance(end, int):
        return f"characters {start}:{end}"
    page = locator.get("page")
    if isinstance(page, int):
        return f"page {page}"
    section = locator.get("section")
    if isinstance(section, str) and section.strip():
        return section.strip()
    return "source record"


def _source_path(evidence: dict[str, object]) -> str:
    locator = evidence.get("locator")
    artifact = locator.get("artifact") if isinstance(locator, dict) else None
    if not isinstance(artifact, str) or not artifact.strip():
        artifact = "parsed.md"
    path = PurePosixPath(artifact)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe evidence artifact for {evidence.get('evidence_id')}")
    return (PurePosixPath("sources") / str(evidence["source_id"]) / path).as_posix()


def _compile_property(
    row: dict[str, object],
    evidence_by_id: dict[str, dict[str, object]],
    kappa: float,
    *,
    repository_source_ids: set[str],
    enforce_quality_gates: bool,
) -> dict[str, object]:
    if set(row) != PROPERTY_FIELDS:
        raise ValueError("latent property candidate fields do not match the contract")
    property_id = _text(row.get("property_id"), "property_id")
    property_type = row.get("property_type")
    if property_type not in PROPERTY_TYPES:
        raise ValueError(f"property {property_id} has invalid property_type")
    proposition = _text(row.get("proposition"), f"property {property_id} proposition")
    implications = _strings(
        row.get("observable_implications"),
        f"property {property_id} observable_implications",
    )
    scopes = _strings(row.get("scope_conditions"), f"property {property_id} scope_conditions")
    if any(
        contains_realized_intervention_convention(value)
        for value in (proposition, *scopes)
    ):
        raise ValueError(
            f"property {property_id} asserts an intervention convention as realized task state"
        )
    if any(
        contains_route_directive(value)
        for value in (proposition, *implications, *scopes)
    ):
        raise ValueError(
            f"property {property_id} contains intervention or route-directive language"
        )
    assessments = row.get("evidence_assessments")
    if not isinstance(assessments, list) or not assessments:
        raise ValueError(f"property {property_id} requires evidence assessments")

    source_ids: set[str] = set()
    evidence_ids: list[str] = []
    counterevidence_ids: list[str] = []
    substantive_counterevidence_ids: list[str] = []
    source_locators: list[dict[str, object]] = []
    seen: set[str] = set()
    source_assessments: dict[str, list[dict[str, float | str]]] = {}
    for assessment in assessments:
        if not isinstance(assessment, dict) or set(assessment) != ASSESSMENT_FIELDS:
            raise ValueError(
                f"property {property_id} evidence assessment fields do not match the contract"
            )
        evidence_id = _text(
            assessment.get("evidence_id"), f"property {property_id} evidence_id"
        )
        if evidence_id in seen:
            raise ValueError(f"property {property_id} repeats evidence {evidence_id}")
        seen.add(evidence_id)
        evidence = evidence_by_id.get(evidence_id)
        if evidence is None:
            raise ValueError(f"property {property_id} references unknown evidence {evidence_id}")
        confidence = str(evidence.get("confidence") or "")
        if confidence not in CONFIDENCE_RELIABILITY:
            raise ValueError(f"evidence {evidence_id} has unsupported confidence")
        reliability = CONFIDENCE_RELIABILITY[confidence]
        relevance = _number(
            assessment.get("relevance"), 0.0, 1.0, f"property {property_id} relevance"
        )
        scope_match = _number(
            assessment.get("scope_match"), 0.0, 1.0, f"property {property_id} scope_match"
        )
        support = _number(
            assessment.get("directional_support"),
            -1.0,
            1.0,
            f"property {property_id} directional_support",
        )
        applicability = relevance * scope_match
        evidence_ids.append(evidence_id)
        if support < 0.0:
            counterevidence_ids.append(evidence_id)
            if (
                support <= COUNTEREVIDENCE_MAX_SUPPORT
                and relevance >= COUNTEREVIDENCE_MIN_RELEVANCE
                and scope_match >= COUNTEREVIDENCE_MIN_SCOPE_MATCH
            ):
                substantive_counterevidence_ids.append(evidence_id)
        source_id = str(evidence["source_id"])
        source_ids.add(source_id)
        source_assessments.setdefault(source_id, []).append(
            {
                "evidence_id": evidence_id,
                "applicability": applicability,
                "reliability": reliability,
                "support": support,
            }
        )
        locator = evidence.get("locator")
        source_locators.append(
            {
                "source_id": source_id,
                "evidence_id": evidence_id,
                "path": _source_path(evidence),
                "locator": _locator_text(locator if isinstance(locator, dict) else {}),
            }
        )

    source_contributions: list[dict[str, object]] = []
    for source_id in sorted(source_assessments):
        source_rows = source_assessments[source_id]
        applicability_sum = sum(float(value["applicability"]) for value in source_rows)
        mean_applicability = applicability_sum / len(source_rows)
        if applicability_sum > 0.0:
            source_reliability = sum(
                float(value["applicability"]) * float(value["reliability"])
                for value in source_rows
            ) / applicability_sum
            directional_support = sum(
                float(value["applicability"]) * float(value["support"])
                for value in source_rows
            ) / applicability_sum
        else:
            source_reliability = 0.0
            directional_support = 0.0
        source_effective_evidence = mean_applicability * source_reliability
        source_log_evidence = source_effective_evidence * directional_support
        source_contributions.append(
            {
                "source_id": source_id,
                "evidence_ids": sorted(str(value["evidence_id"]) for value in source_rows),
                "mean_applicability": mean_applicability,
                "source_reliability": source_reliability,
                "directional_support": directional_support,
                "effective_evidence": source_effective_evidence,
                "log_evidence_contribution": source_log_evidence,
            }
        )

    effective_evidence = sum(
        float(value["effective_evidence"]) for value in source_contributions
    )
    log_evidence = sum(
        float(value["log_evidence_contribution"]) for value in source_contributions
    )
    uncapped_probability = 1.0 / (1.0 + math.exp(-kappa * log_evidence))
    uncapped_probability = min(0.9, max(0.1, uncapped_probability))
    probability = uncapped_probability
    quality_gate_cap_reasons: list[str] = []
    if enforce_quality_gates and probability > HIGH_CONFIDENCE_PRIOR:
        if not counterevidence_ids:
            quality_gate_cap_reasons.append("missing_explicit_counterevidence")
        elif not substantive_counterevidence_ids:
            quality_gate_cap_reasons.append("missing_task_relevant_counterevidence")
        if repository_source_ids and not source_ids.intersection(repository_source_ids):
            quality_gate_cap_reasons.append("missing_task_repository_evidence")
        if quality_gate_cap_reasons:
            probability = HIGH_CONFIDENCE_PRIOR
    source_reliability = (
        sum(
            float(value["source_reliability"])
            * float(value["mean_applicability"])
            for value in source_contributions
        )
        / sum(float(value["mean_applicability"]) for value in source_contributions)
        if any(float(value["mean_applicability"]) > 0.0 for value in source_contributions)
        else 0.0
    )
    independent_source_count = len(source_contributions)
    return {
        "property_id": property_id,
        "property_type": property_type,
        "proposition": proposition,
        "scope_conditions": scopes,
        "observable_implications": implications,
        "source_ids": sorted(source_ids),
        "evidence_ids": sorted(evidence_ids),
        "counterevidence_ids": sorted(counterevidence_ids),
        "source_locators": sorted(
            source_locators,
            key=lambda value: (str(value["evidence_id"]), str(value["path"])),
        ),
        "source_reliability": source_reliability,
        "source_contributions": source_contributions,
        "independent_source_count": independent_source_count,
        "effective_evidence": effective_evidence,
        "log_evidence": log_evidence,
        "uncapped_prior_probability": uncapped_probability,
        "prior_probability": probability,
        "quality_gate_cap_reasons": quality_gate_cap_reasons,
        "uncertainty": 1.0 - abs(2.0 * probability - 1.0),
        "sampling_eligible": (
            not enforce_quality_gates
            or independent_source_count >= MIN_INDEPENDENT_SOURCES_FOR_SAMPLING
        ),
    }


def compile_latent_scientific_prior(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
    *,
    kappa: float = 1.0,
    fixture_mode: bool = False,
) -> dict[str, object]:
    """Compile P(z | task, literature) without defining hypotheses or routes."""
    prior_context = task_contract.get("prior_context")
    controller_only = (
        isinstance(prior_context, dict)
        and prior_context.get("visibility") == "controller_prior_compilation_only"
    )
    task_errors = (
        validate_prior_compiler_task_contract(task_contract)
        if controller_only
        else validate_task_contract(task_contract)
    )
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if task_errors or evidence_errors:
        raise ValueError("; ".join([*task_errors, *evidence_errors]))
    if candidate.get("contract_version") not in {
        LEGACY_LATENT_PRIOR_CANDIDATE_CONTRACT,
        LATENT_PRIOR_CANDIDATE_CONTRACT,
    }:
        raise ValueError("invalid latent scientific prior candidate contract")
    rows = candidate.get("properties")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("latent prior candidate properties must be object records")
    maximum = 8 if fixture_mode else 5
    if not 0 <= len(rows) <= maximum:
        raise ValueError("latent prior requires 0 to 5 properties")
    kappa_value = _number(kappa, 0.000001, 100.0, "kappa")
    task_id = _text(task_contract.get("task_id"), "task_contract.task_id")
    evidence_rows = evidence_snapshot.get("evidence")
    assert isinstance(evidence_rows, list)
    evidence_by_id = {
        str(row["evidence_id"]): row for row in evidence_rows if isinstance(row, dict)
    }
    source_rows = evidence_snapshot.get("sources")
    assert isinstance(source_rows, list)
    repository_source_ids = {
        str(row["source_id"])
        for row in source_rows
        if isinstance(row, dict) and row.get("acquisition_kind") == "repository"
    }
    compiled = [
        _compile_property(
            copy.deepcopy(row),
            evidence_by_id,
            kappa_value,
            repository_source_ids=repository_source_ids,
            enforce_quality_gates=not fixture_mode,
        )
        for row in rows
    ]
    ids = [str(row["property_id"]) for row in compiled]
    if len(ids) != len(set(ids)):
        raise ValueError("latent property IDs must be unique")
    compiled.sort(key=lambda value: str(value["property_id"]))
    result: dict[str, object] = {
        "contract_version": LATENT_PRIOR_CONTRACT,
        "task_id": task_id,
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        "prior_timing": "startup_frozen",
        "hypothesis_space": "open",
        "latent_variable_semantics": "property_active_in_task",
        "compiler": {
            "transform": "source_aggregated_generalized_bayes_with_quality_gates",
            "base_probability": 0.5,
            "kappa": kappa_value,
            "probability_bounds": [0.1, 0.9],
            "high_confidence_threshold": HIGH_CONFIDENCE_PRIOR,
            "minimum_independent_sources_for_sampling": MIN_INDEPENDENT_SOURCES_FOR_SAMPLING,
            "quality_gates_enforced": not fixture_mode,
        },
        "property_count": len(compiled),
        "sampling_eligible_property_count": sum(
            bool(value["sampling_eligible"]) for value in compiled
        ),
        "prior_readiness": (
            "ready" if any(bool(value["sampling_eligible"]) for value in compiled) else "abstain"
        ),
        "properties": compiled,
    }
    errors = validate_latent_scientific_prior(result, fixture_mode=fixture_mode)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_latent_scientific_prior(
    payload: object, *, fixture_mode: bool = False
) -> list[str]:
    if not isinstance(payload, dict):
        return ["invalid latent scientific prior contract"]
    if payload.get("contract_version") == LEGACY_LATENT_PRIOR_CONTRACT:
        return _validate_legacy_latent_scientific_prior(payload, fixture_mode=fixture_mode)
    if payload.get("contract_version") != LATENT_PRIOR_CONTRACT:
        return ["invalid latent scientific prior contract"]
    compiler_payload = payload.get("compiler")
    if (
        isinstance(compiler_payload, dict)
        and compiler_payload.get("quality_gates_enforced") is False
    ):
        fixture_mode = True
    errors: list[str] = []
    expected = {
        "contract_version",
        "task_id",
        "evidence_snapshot_sha256",
        "prior_timing",
        "hypothesis_space",
        "latent_variable_semantics",
        "compiler",
        "property_count",
        "sampling_eligible_property_count",
        "prior_readiness",
        "properties",
    }
    if set(payload) != expected:
        errors.append("latent scientific prior root fields do not match the contract")
    if not isinstance(payload.get("task_id"), str) or not str(payload["task_id"]).strip():
        errors.append("latent prior task_id must be non-empty")
    snapshot_hash = payload.get("evidence_snapshot_sha256")
    if not isinstance(snapshot_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", snapshot_hash):
        errors.append("latent prior evidence hash must be a lowercase sha256")
    if payload.get("prior_timing") != "startup_frozen":
        errors.append("latent prior must be frozen at startup")
    if payload.get("hypothesis_space") != "open":
        errors.append("latent prior hypothesis space must remain open")
    if payload.get("latent_variable_semantics") != "property_active_in_task":
        errors.append("latent prior has invalid latent variable semantics")
    compiler = payload.get("compiler")
    compiler_fields = frozenset(compiler) if isinstance(compiler, dict) else frozenset()
    expected_compiler_fields = {
        "transform",
        "base_probability",
        "kappa",
        "probability_bounds",
        "minimum_independent_sources_for_sampling",
    }
    optional_compiler_fields = {
        "high_confidence_threshold",
        "quality_gates_enforced",
    }
    if (
        not expected_compiler_fields.issubset(compiler_fields)
        or not compiler_fields.issubset(expected_compiler_fields | optional_compiler_fields)
    ):
        errors.append("latent prior compiler fields do not match the contract")
    if isinstance(compiler, dict) and "quality_gates_enforced" in compiler:
        if not isinstance(compiler.get("quality_gates_enforced"), bool):
            errors.append("latent prior quality-gate flag is invalid")
    rows = payload.get("properties")
    if not isinstance(rows, list):
        return [*errors, "latent prior properties must be a list"]
    maximum = 8 if fixture_mode else 5
    if not 0 <= len(rows) <= maximum or payload.get("property_count") != len(rows):
        errors.append("latent prior property count is invalid")
    eligible_count = sum(
        bool(row.get("sampling_eligible")) for row in rows if isinstance(row, dict)
    )
    if payload.get("sampling_eligible_property_count") != eligible_count:
        errors.append("latent prior sampling-eligible property count is invalid")
    expected_readiness = "ready" if eligible_count else "abstain"
    if payload.get("prior_readiness") != expected_readiness:
        errors.append("latent prior readiness is invalid")
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or frozenset(row) not in {
            frozenset(COMPILED_PROPERTY_FIELDS),
            frozenset(PRE_CAP_COMPILED_PROPERTY_FIELDS),
        }:
            errors.append("latent property fields do not match the contract")
            continue
        property_id = str(row.get("property_id") or "")
        if not property_id or property_id in seen:
            errors.append(f"duplicate or missing latent property ID {property_id}")
        seen.add(property_id)
        if row.get("property_type") not in PROPERTY_TYPES:
            errors.append(f"latent property {property_id} has invalid type")
        if not isinstance(row.get("proposition"), str) or not str(row["proposition"]).strip():
            errors.append(f"latent property {property_id} proposition must be non-empty")
        for field in ("scope_conditions", "observable_implications", "source_ids", "evidence_ids"):
            value = row.get(field)
            if not isinstance(value, list) or not value or not all(
                isinstance(item, str) and item.strip() for item in value
            ):
                errors.append(f"latent property {property_id} {field} must be non-empty strings")
        counter = row.get("counterevidence_ids")
        if not isinstance(counter, list) or not set(counter) <= set(row.get("evidence_ids", [])):
            errors.append(f"latent property {property_id} counterevidence is invalid")
        locators = row.get("source_locators")
        if not isinstance(locators, list) or not locators or any(
            not isinstance(locator, dict) or set(locator) != SOURCE_LOCATOR_FIELDS
            for locator in locators
        ):
            errors.append(f"latent property {property_id} source locators are invalid")
        for field in ("source_reliability", "prior_probability", "uncertainty"):
            value = row.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or not 0.0 <= float(value) <= 1.0
            ):
                errors.append(f"latent property {property_id} {field} is invalid")
        if "uncapped_prior_probability" in row:
            uncapped = row.get("uncapped_prior_probability")
            reasons = row.get("quality_gate_cap_reasons")
            if (
                isinstance(uncapped, bool)
                or not isinstance(uncapped, (int, float))
                or not math.isfinite(float(uncapped))
                or not 0.0 <= float(uncapped) <= 1.0
            ):
                errors.append(
                    f"latent property {property_id} uncapped probability is invalid"
                )
            if (
                not isinstance(reasons, list)
                or not set(reasons) <= QUALITY_GATE_CAP_REASONS
                or len(reasons) != len(set(reasons))
            ):
                errors.append(f"latent property {property_id} quality gate cap is invalid")
            elif reasons and (
                row.get("prior_probability") != HIGH_CONFIDENCE_PRIOR
                or not isinstance(uncapped, (int, float))
                or float(uncapped) <= HIGH_CONFIDENCE_PRIOR
            ):
                errors.append(
                    f"latent property {property_id} quality gate cap is inconsistent"
                )
        source_contributions = row.get("source_contributions")
        if not isinstance(source_contributions, list) or not source_contributions:
            errors.append(f"latent property {property_id} source contributions are invalid")
            source_contributions = []
        contribution_sources: list[str] = []
        for contribution in source_contributions:
            if not isinstance(contribution, dict) or set(contribution) != SOURCE_CONTRIBUTION_FIELDS:
                errors.append(
                    f"latent property {property_id} source contribution fields are invalid"
                )
                continue
            contribution_sources.append(str(contribution.get("source_id") or ""))
            contribution_evidence = contribution.get("evidence_ids")
            if not isinstance(contribution_evidence, list) or not contribution_evidence:
                errors.append(
                    f"latent property {property_id} source contribution evidence is invalid"
                )
            for field in (
                "mean_applicability",
                "source_reliability",
                "effective_evidence",
            ):
                value = contribution.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                    or not 0.0 <= float(value) <= 1.0
                ):
                    errors.append(
                        f"latent property {property_id} source contribution {field} is invalid"
                    )
            directional = contribution.get("directional_support")
            if (
                isinstance(directional, bool)
                or not isinstance(directional, (int, float))
                or not math.isfinite(float(directional))
                or not -1.0 <= float(directional) <= 1.0
            ):
                errors.append(
                    f"latent property {property_id} source contribution direction is invalid"
                )
        independent_count = row.get("independent_source_count")
        if (
            type(independent_count) is not int
            or independent_count != len(set(contribution_sources))
            or set(contribution_sources) != set(row.get("source_ids", []))
        ):
            errors.append(f"latent property {property_id} independent source count is invalid")
        if not isinstance(row.get("sampling_eligible"), bool):
            errors.append(f"latent property {property_id} sampling eligibility is invalid")
        elif (
            not fixture_mode
            and row["sampling_eligible"]
            and int(independent_count or 0) < MIN_INDEPENDENT_SOURCES_FOR_SAMPLING
        ):
            errors.append(
                f"latent property {property_id} is sampling-eligible without source diversity"
            )
        for field in ("effective_evidence", "log_evidence"):
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                errors.append(f"latent property {property_id} {field} is invalid")
    return errors


def _validate_legacy_latent_scientific_prior(
    payload: dict[str, object], *, fixture_mode: bool
) -> list[str]:
    errors: list[str] = []
    expected = {
        "contract_version",
        "task_id",
        "evidence_snapshot_sha256",
        "prior_timing",
        "hypothesis_space",
        "latent_variable_semantics",
        "compiler",
        "property_count",
        "properties",
    }
    if set(payload) != expected:
        errors.append("legacy latent scientific prior root fields do not match the contract")
    rows = payload.get("properties")
    minimum = 1 if fixture_mode else 4
    if not isinstance(rows, list):
        return [*errors, "legacy latent prior properties must be a list"]
    if not minimum <= len(rows) <= 8 or payload.get("property_count") != len(rows):
        errors.append("legacy latent prior property count is invalid")
    if payload.get("prior_timing") != "startup_frozen" or payload.get("hypothesis_space") != "open":
        errors.append("legacy latent prior timing or hypothesis space is invalid")
    for row in rows:
        legacy_fields = COMPILED_PROPERTY_FIELDS - {
            "source_contributions",
            "independent_source_count",
            "sampling_eligible",
        }
        if not isinstance(row, dict) or set(row) != legacy_fields:
            errors.append("legacy latent property fields do not match the contract")
    return errors


def latent_prior_sha256(payload: dict[str, object]) -> str:
    errors = validate_latent_scientific_prior(
        payload,
        fixture_mode=latent_prior_fixture_mode(payload),
    )
    if errors:
        raise ValueError("; ".join(errors))
    return canonical_sha256(payload)


def latent_prior_fixture_mode(payload: dict[str, object]) -> bool:
    compiler = payload.get("compiler")
    if isinstance(compiler, dict) and isinstance(
        compiler.get("quality_gates_enforced"), bool
    ):
        return not bool(compiler["quality_gates_enforced"])
    rows = payload.get("properties")
    if not isinstance(rows, list):
        return False
    minimum = 4 if payload.get("contract_version") == LEGACY_LATENT_PRIOR_CONTRACT else 3
    return len(rows) < minimum
