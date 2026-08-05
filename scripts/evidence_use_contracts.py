#!/usr/bin/env python3
"""Contracts for open hypothesis generation from retrieved evidence and latent priors."""

from __future__ import annotations

import math
from pathlib import PurePosixPath
from typing import Any

from scripts.latent_scientific_prior import (
    latent_prior_fixture_mode,
    validate_latent_scientific_prior,
)
from scripts.fixed_task_prior import (
    DECISION_FACTOR_PRIOR_CONTRACT,
    FACTOR_PRIOR_CONTRACT,
    validate_task_start_prior,
)
from scripts.local_evidence_store import (
    EVIDENCE_RESULTS_CONTRACT,
    validate_local_evidence_store,
)
from scripts.egab_lite import (
    LITE_PRIOR_CARD_CONTRACT,
    validate_lite_predictive_prior_card,
)
from scripts.reference_class_predictive_prior import (
    PREDICTIVE_PRIOR_CARD_CONTRACT,
    validate_predictive_prior_card,
)
from scripts.startup_belief import (
    EGAB_LITE_STARTUP_BELIEF_CONTRACT,
    validate_egab_lite_startup_belief,
    validate_startup_belief,
)


SCIENTIFIC_HYPOTHESIS_CONTRACT = "egab.scientific_hypothesis.v1"
OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT = "egab.scientific_hypothesis.v2"
EVIDENCE_USE_TRACE_CONTRACT = "egab.evidence_use_trace.v1"
DECISION_EVIDENCE_USE_TRACE_CONTRACT = "egab.evidence_use_trace.v2"
PREDICTIVE_EVIDENCE_USE_TRACE_CONTRACT = "egab.evidence_use_trace.v3"
V15_EVIDENCE_USE_TRACE_CONTRACT = "egab.evidence_use_trace.v4"
LITE_EVIDENCE_USE_TRACE_V5_CONTRACT = "egab.evidence_use_trace.v5"
LITE_EVIDENCE_USE_TRACE_V6_CONTRACT = "egab.evidence_use_trace.v6"
LITE_EVIDENCE_USE_TRACE_CONTRACT = "egab.evidence_use_trace.v7"
PRIOR_UTILIZATION_CONTRACT = "egab.prior_utilization.v1"
HYPOTHESIS_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "hypothesis_id",
    "statement",
    "mechanism",
    "predicted_direction",
    "metric_key",
    "falsification_threshold",
    "normalization_scale",
    "reference_kind",
    "allowed_edit_surface",
    "isolation_reason",
}
OPERATIONAL_HYPOTHESIS_FIELDS = {*HYPOTHESIS_FIELDS, "operationalization"}
OPERATIONALIZATION_FIELDS = {
    "estimator_family",
    "source_attribution_operator",
    "direction_mapping",
    "implementation_invariants",
}
TRACE_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "arm",
    "proposal_space",
    "prior_available",
    "prior_read",
    "retrieval_available",
    "retrieval_read",
    "prior_decision",
    "retrieval_decision",
    "property_ids_used",
    "citations",
    "generated_hypothesis_id",
}
DECISION_TRACE_FIELDS = {
    *TRACE_FIELDS,
    "expected_utility_rationale",
    "native_default_contrast",
}
PREDICTIVE_TRACE_FIELDS = {
    *TRACE_FIELDS,
    "predictive_rationale",
    "falsifying_observation",
}
V15_TRACE_FIELDS = {
    *PREDICTIVE_TRACE_FIELDS,
    "utility_bridge_available",
    "utility_bridge_read",
    "utility_bridge_decision",
    "utility_bridge_factor_ids_used",
}
LITE_V5_TRACE_FIELDS = {
    *PREDICTIVE_TRACE_FIELDS,
    "expected_utility_if_true",
    "expected_utility_if_false",
    "would_choose_same_at_p_0_5",
}
LITE_V6_TRACE_FIELDS = {
    *PREDICTIVE_TRACE_FIELDS,
    "task_native_comparator",
    "selected_expected_utility_at_supplied_prior",
    "comparator_expected_utility_at_supplied_prior",
    "selected_expected_utility_at_p_0_5",
    "comparator_expected_utility_at_p_0_5",
    "would_choose_same_at_p_0_5",
    "utility_estimate_basis",
}
LITE_TRACE_FIELDS = {
    *PREDICTIVE_TRACE_FIELDS,
    "neutral_prior_counterfactual",
    "selected_expected_utility_at_supplied_prior",
    "neutral_expected_utility_at_supplied_prior",
    "selected_expected_utility_at_p_0_5",
    "neutral_expected_utility_at_p_0_5",
    "would_choose_same_at_p_0_5",
    "utility_estimate_basis",
}
LITE_V6_COMPARATOR_FIELDS = {
    "statement",
    "mechanism",
    "prior_independence_rationale",
}
LITE_COUNTERFACTUAL_FIELDS = {
    "statement",
    "mechanism",
    "neutral_optimality_rationale",
}
CITATION_FIELDS = {
    "query_id",
    "document_id",
    "source_id",
    "path",
    "locator",
    "usage",
    "influence",
}
PRIOR_DECISIONS = {"used", "modified", "rejected", "not_available"}
RETRIEVAL_DECISIONS = {"used", "challenged", "rejected", "not_available"}
CITATION_USAGES = {"supported", "challenged", "contextualized", "rejected"}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _positive_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) > 0.0
    )


def _unit_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _safe_relative(value: object) -> bool:
    if not isinstance(value, str):
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts and str(path) not in {"", "."}


def derive_lite_decision_leverage(
    payload: object, latent_prior: dict[str, Any] | None
) -> dict[str, object]:
    """Derive prior decision leverage from the agent's open-space counterfactual."""
    if latent_prior is None:
        return {
            "status": "not_available",
            "selected_wins_at_supplied_prior": None,
            "selected_remains_argmax_at_p_0_5": None,
        }
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        LITE_EVIDENCE_USE_TRACE_V6_CONTRACT,
        LITE_EVIDENCE_USE_TRACE_CONTRACT,
    }:
        return {
            "status": "not_measured",
            "selected_wins_at_supplied_prior": None,
            "selected_remains_argmax_at_p_0_5": None,
        }
    if payload.get("contract_version") == LITE_EVIDENCE_USE_TRACE_CONTRACT:
        fields = (
            "selected_expected_utility_at_supplied_prior",
            "neutral_expected_utility_at_supplied_prior",
            "selected_expected_utility_at_p_0_5",
            "neutral_expected_utility_at_p_0_5",
        )
    else:
        fields = (
            "selected_expected_utility_at_supplied_prior",
            "comparator_expected_utility_at_supplied_prior",
            "selected_expected_utility_at_p_0_5",
            "comparator_expected_utility_at_p_0_5",
        )
    if not all(_unit_number(payload.get(field)) for field in fields):
        return {
            "status": "invalid",
            "selected_wins_at_supplied_prior": None,
            "selected_remains_argmax_at_p_0_5": None,
        }
    selected_supplied = float(payload[fields[0]])
    neutral_supplied = float(payload[fields[1]])
    selected_neutral = float(payload[fields[2]])
    neutral_neutral = float(payload[fields[3]])
    selected_wins = selected_supplied > neutral_supplied
    selected_remains = selected_neutral >= neutral_neutral
    return {
        "status": (
            "changed_argmax"
            if selected_wins and not selected_remains
            else "no_decision_leverage"
        ),
        "selected_wins_at_supplied_prior": selected_wins,
        "selected_remains_argmax_at_p_0_5": selected_remains,
        "selected_expected_utility_at_supplied_prior": selected_supplied,
        "counterfactual_expected_utility_at_supplied_prior": neutral_supplied,
        "selected_expected_utility_at_p_0_5": selected_neutral,
        "counterfactual_expected_utility_at_p_0_5": neutral_neutral,
    }


def validate_scientific_hypothesis(
    payload: object,
    *,
    task_id: str,
    round_index: int,
    allowed_edit_surface: list[str],
    require_operationalization: bool = False,
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        SCIENTIFIC_HYPOTHESIS_CONTRACT,
        OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    }:
        return ["invalid scientific hypothesis contract"]
    errors: list[str] = []
    operational = (
        payload.get("contract_version")
        == OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT
    )
    expected_fields = (
        OPERATIONAL_HYPOTHESIS_FIELDS if operational else HYPOTHESIS_FIELDS
    )
    if set(payload) != expected_fields:
        errors.append("scientific hypothesis fields do not match the contract")
    if require_operationalization and not operational:
        errors.append("scientific hypothesis requires operationalization")
    if payload.get("task_id") != task_id or payload.get("round") != round_index:
        errors.append("scientific hypothesis task or round mismatch")
    for field in (
        "hypothesis_id",
        "statement",
        "mechanism",
        "metric_key",
        "reference_kind",
        "isolation_reason",
    ):
        if not _text(payload.get(field)):
            errors.append(f"scientific hypothesis {field} must be non-empty")
    if payload.get("predicted_direction") not in {"increase", "decrease"}:
        errors.append("scientific hypothesis predicted_direction is invalid")
    for field in ("falsification_threshold", "normalization_scale"):
        if not _positive_number(payload.get(field)):
            errors.append(f"scientific hypothesis {field} must be finite and positive")
    if payload.get("allowed_edit_surface") != allowed_edit_surface:
        errors.append("scientific hypothesis allowed edit surface mismatch")
    if operational:
        specification = payload.get("operationalization")
        if not isinstance(specification, dict) or set(specification) != OPERATIONALIZATION_FIELDS:
            errors.append("scientific hypothesis operationalization fields do not match")
        else:
            for field in (
                "estimator_family",
                "source_attribution_operator",
                "direction_mapping",
            ):
                if not _text(specification.get(field)):
                    errors.append(
                        f"scientific hypothesis operationalization {field} must be non-empty"
                    )
            invariants = specification.get("implementation_invariants")
            if (
                not isinstance(invariants, list)
                or not invariants
                or not all(_text(value) for value in invariants)
                or len(invariants) != len(set(invariants))
            ):
                errors.append(
                    "scientific hypothesis implementation invariants must be non-empty unique strings"
                )
    return errors


def validate_evidence_use_trace(
    payload: object,
    *,
    hypothesis: dict[str, Any],
    latent_prior: dict[str, Any] | None,
    retrieval_results: dict[str, Any] | None,
    task_id: str,
    round_index: int,
    arm: str,
    startup_belief: dict[str, Any] | None = None,
    utility_bridge: dict[str, Any] | None = None,
    local_evidence_store: dict[str, Any] | None = None,
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        EVIDENCE_USE_TRACE_CONTRACT,
        DECISION_EVIDENCE_USE_TRACE_CONTRACT,
        PREDICTIVE_EVIDENCE_USE_TRACE_CONTRACT,
        V15_EVIDENCE_USE_TRACE_CONTRACT,
        LITE_EVIDENCE_USE_TRACE_V5_CONTRACT,
        LITE_EVIDENCE_USE_TRACE_V6_CONTRACT,
        LITE_EVIDENCE_USE_TRACE_CONTRACT,
    }:
        return ["invalid evidence-use trace contract"]
    errors: list[str] = []
    decision_trace = (
        payload.get("contract_version") == DECISION_EVIDENCE_USE_TRACE_CONTRACT
    )
    predictive_trace = (
        payload.get("contract_version") == PREDICTIVE_EVIDENCE_USE_TRACE_CONTRACT
    )
    v15_trace = payload.get("contract_version") == V15_EVIDENCE_USE_TRACE_CONTRACT
    lite_v5_trace = (
        payload.get("contract_version") == LITE_EVIDENCE_USE_TRACE_V5_CONTRACT
    )
    lite_v6_trace = (
        payload.get("contract_version") == LITE_EVIDENCE_USE_TRACE_V6_CONTRACT
    )
    lite_trace = payload.get("contract_version") == LITE_EVIDENCE_USE_TRACE_CONTRACT
    expected_fields = (
        DECISION_TRACE_FIELDS
        if decision_trace
        else V15_TRACE_FIELDS
        if v15_trace
        else LITE_TRACE_FIELDS
        if lite_trace
        else LITE_V6_TRACE_FIELDS
        if lite_v6_trace
        else LITE_V5_TRACE_FIELDS
        if lite_v5_trace
        else PREDICTIVE_TRACE_FIELDS
        if predictive_trace
        else TRACE_FIELDS
    )
    if set(payload) != expected_fields:
        errors.append("evidence-use trace fields do not match the contract")
    if decision_trace:
        for field in ("expected_utility_rationale", "native_default_contrast"):
            if not _text(payload.get(field)):
                errors.append(f"evidence-use trace {field} must be non-empty")
    if predictive_trace or v15_trace or lite_v5_trace or lite_v6_trace or lite_trace:
        for field in ("predictive_rationale", "falsifying_observation"):
            if not _text(payload.get(field)):
                errors.append(f"evidence-use trace {field} must be non-empty")
    bridge_ids: list[str] = []
    if v15_trace:
        bridge_available = utility_bridge is not None
        if payload.get("utility_bridge_available") is not bridge_available:
            errors.append("V15 utility bridge availability mismatch")
        if bridge_available and not payload.get("utility_bridge_read"):
            errors.append("available V15 utility bridge must be read")
        if not bridge_available and payload.get("utility_bridge_read"):
            errors.append("unavailable V15 utility bridge cannot be read")
        if payload.get("utility_bridge_decision") not in {
            "used",
            "modified",
            "rejected",
            "not_available",
        }:
            errors.append("V15 utility bridge decision is invalid")
        bridge_ids = payload.get("utility_bridge_factor_ids_used")
        if not isinstance(bridge_ids, list) or not all(_text(value) for value in bridge_ids):
            errors.append("V15 utility bridge factor IDs must be strings")
            bridge_ids = []
        if len(bridge_ids) != len(set(bridge_ids)):
            errors.append("V15 utility bridge factor IDs must be unique")
        available_bridge_ids = {
            str(row.get("factor_id"))
            for row in (utility_bridge or {}).get("factors", [])
            if isinstance(row, dict)
        }
        if not set(bridge_ids) <= available_bridge_ids:
            errors.append("V15 utility bridge trace references an unknown factor")
        if payload.get("utility_bridge_decision") in {"used", "modified"} and not bridge_ids:
            errors.append("used V15 utility bridge requires factor IDs")
        if payload.get("utility_bridge_decision") in {"rejected", "not_available"} and bridge_ids:
            errors.append("rejected V15 utility bridge must not claim factor use")
    if (
        payload.get("task_id") != task_id
        or payload.get("round") != round_index
        or payload.get("arm") != arm
    ):
        errors.append("evidence-use trace task, round, or arm mismatch")
    if payload.get("proposal_space") != "open":
        errors.append("evidence-use trace proposal space must remain open")
    prior_available = latent_prior is not None
    retrieval_available = retrieval_results is not None
    if payload.get("prior_available") is not prior_available:
        errors.append("evidence-use trace prior availability mismatch")
    if payload.get("retrieval_available") is not retrieval_available:
        errors.append("evidence-use trace retrieval availability mismatch")
    if not isinstance(payload.get("prior_read"), bool) or not isinstance(
        payload.get("retrieval_read"), bool
    ):
        errors.append("evidence-use trace read fields must be boolean")
    if payload.get("prior_decision") not in PRIOR_DECISIONS:
        errors.append("evidence-use trace prior decision is invalid")
    if payload.get("retrieval_decision") not in RETRIEVAL_DECISIONS:
        errors.append("evidence-use trace retrieval decision is invalid")
    if not prior_available:
        if payload.get("prior_read") or payload.get("prior_decision") != "not_available":
            errors.append("trace must not claim unavailable prior use")
    elif not payload.get("prior_read"):
        errors.append("available startup prior must be read before hypothesis generation")
    elif payload.get("prior_decision") == "not_available":
        errors.append("available startup prior cannot be marked not_available")
    if not retrieval_available:
        if payload.get("retrieval_read") or payload.get("retrieval_decision") != "not_available":
            errors.append("trace must not claim unavailable retrieval use")
    elif not payload.get("retrieval_read"):
        errors.append("available retrieval results must be read before hypothesis generation")
    if lite_v5_trace:
        counterfactual_fields = (
            "expected_utility_if_true",
            "expected_utility_if_false",
            "would_choose_same_at_p_0_5",
        )
        if prior_available:
            for field in counterfactual_fields[:2]:
                if not _unit_number(payload.get(field)):
                    errors.append(
                        f"EGAB-Lite trace {field} must be a normalized utility in [0, 1]"
                    )
            if not isinstance(payload.get("would_choose_same_at_p_0_5"), bool):
                errors.append(
                    "EGAB-Lite trace would_choose_same_at_p_0_5 must be boolean"
                )
        elif any(payload.get(field) is not None for field in counterfactual_fields):
            errors.append(
                "EGAB-Lite counterfactual measurements must be null without a prior"
            )
    if lite_v6_trace or lite_trace:
        if lite_trace:
            counterfactual = payload.get("neutral_prior_counterfactual")
            counterfactual_fields = LITE_COUNTERFACTUAL_FIELDS
            utility_fields = (
                "selected_expected_utility_at_supplied_prior",
                "neutral_expected_utility_at_supplied_prior",
                "selected_expected_utility_at_p_0_5",
                "neutral_expected_utility_at_p_0_5",
            )
        else:
            counterfactual = payload.get("task_native_comparator")
            counterfactual_fields = LITE_V6_COMPARATOR_FIELDS
            utility_fields = (
                "selected_expected_utility_at_supplied_prior",
                "comparator_expected_utility_at_supplied_prior",
                "selected_expected_utility_at_p_0_5",
                "comparator_expected_utility_at_p_0_5",
            )
        if prior_available:
            if (
                not isinstance(counterfactual, dict)
                or set(counterfactual) != counterfactual_fields
                or not all(
                    _text(counterfactual.get(field))
                    for field in counterfactual_fields
                )
            ):
                errors.append(
                    "EGAB-Lite counterfactual fields must be non-empty"
                )
            elif lite_v6_trace:
                if str(counterfactual["statement"]).strip().casefold() == str(
                    hypothesis.get("statement") or ""
                ).strip().casefold():
                    errors.append(
                        "EGAB-Lite comparator statement must differ from the selected hypothesis"
                    )
                if str(counterfactual["mechanism"]).strip().casefold() == str(
                    hypothesis.get("mechanism") or ""
                ).strip().casefold():
                    errors.append(
                        "EGAB-Lite comparator mechanism must differ from the selected hypothesis"
                    )
            for field in utility_fields:
                if not _unit_number(payload.get(field)):
                    errors.append(
                        f"EGAB-Lite trace {field} must be a normalized utility in [0, 1]"
                    )
            if not isinstance(payload.get("would_choose_same_at_p_0_5"), bool):
                errors.append(
                    "EGAB-Lite trace would_choose_same_at_p_0_5 must be boolean"
                )
            if not _text(payload.get("utility_estimate_basis")):
                errors.append("EGAB-Lite utility estimate basis must be non-empty")
            leverage = derive_lite_decision_leverage(payload, latent_prior)
            if leverage["status"] != "invalid":
                selected_supplied = float(payload[utility_fields[0]])
                counterfactual_supplied = float(payload[utility_fields[1]])
                if lite_v6_trace and leverage["selected_wins_at_supplied_prior"] is not True:
                    errors.append(
                        "EGAB-Lite selected hypothesis must beat its comparator under the supplied prior"
                    )
                if lite_trace and selected_supplied < counterfactual_supplied:
                    errors.append(
                        "EGAB-Lite selected hypothesis must be an argmax under the supplied prior"
                    )
                if (
                    payload.get("would_choose_same_at_p_0_5")
                    is not leverage["selected_remains_argmax_at_p_0_5"]
                ):
                    errors.append(
                        "EGAB-Lite neutral-prior choice claim contradicts utility ordering"
                    )
                if (
                    leverage["status"] == "changed_argmax"
                    and payload.get("prior_decision") not in {"used", "modified"}
                ):
                    errors.append(
                        "EGAB-Lite changed argmax requires material prior use"
                    )
                if arm == "UNIFORM_PRIOR" and (
                    not math.isclose(
                        float(payload[utility_fields[0]]),
                        float(payload[utility_fields[2]]),
                        abs_tol=1e-12,
                    )
                    or not math.isclose(
                        float(payload[utility_fields[1]]),
                        float(payload[utility_fields[3]]),
                        abs_tol=1e-12,
                    )
                ):
                    errors.append(
                        "EGAB-Lite uniform supplied-prior utilities must equal p=0.5 utilities"
                    )
        elif (
            counterfactual is not None
            or any(payload.get(field) is not None for field in utility_fields)
            or payload.get("would_choose_same_at_p_0_5") is not None
            or payload.get("utility_estimate_basis") is not None
        ):
            errors.append(
                "EGAB-Lite comparator and utility audit must be null without a prior"
            )

    property_ids = payload.get("property_ids_used")
    if not isinstance(property_ids, list) or not all(_text(value) for value in property_ids):
        errors.append("evidence-use trace property_ids_used must be strings")
        property_ids = []
    if len(property_ids) != len(set(property_ids)):
        errors.append("evidence-use trace property IDs must be unique")
    available_properties: set[str] = set()
    if latent_prior is not None:
        if latent_prior.get("contract_version") in {
            FACTOR_PRIOR_CONTRACT,
            DECISION_FACTOR_PRIOR_CONTRACT,
        }:
            prior_errors = validate_task_start_prior(latent_prior)
            available_properties = {
                str(row.get("factor_id"))
                for row in latent_prior.get("factors", [])
                if isinstance(row, dict)
            }
        elif latent_prior.get("contract_version") == PREDICTIVE_PRIOR_CARD_CONTRACT:
            prior_errors = validate_predictive_prior_card(latent_prior)
            available_properties = {
                str(row.get("factor_id"))
                for row in latent_prior.get("factors", [])
                if isinstance(row, dict)
            }
        elif latent_prior.get("contract_version") == LITE_PRIOR_CARD_CONTRACT:
            prior_errors = validate_lite_predictive_prior_card(latent_prior)
            available_properties = {
                str(row.get("property_id"))
                for row in latent_prior.get("properties", [])
                if isinstance(row, dict)
            }
        else:
            prior_errors = validate_latent_scientific_prior(
                latent_prior, fixture_mode=latent_prior_fixture_mode(latent_prior)
            )
            available_properties = {
                str(row.get("property_id"))
                for row in latent_prior.get("properties", [])
                if isinstance(row, dict)
            }
        if prior_errors:
            errors.extend(prior_errors)
    if startup_belief is not None:
        if (
            startup_belief.get("contract_version")
            == EGAB_LITE_STARTUP_BELIEF_CONTRACT
        ):
            startup_errors = validate_egab_lite_startup_belief(startup_belief)
            visible_properties = {
                str(row.get("property_id"))
                for row in startup_belief.get("properties", [])
                if isinstance(row, dict)
            }
            if not set(property_ids) <= visible_properties:
                errors.append(
                    "evidence-use trace references unavailable EGAB-Lite properties"
                )
        else:
            startup_errors = validate_startup_belief(startup_belief)
            active_properties = set(startup_belief.get("active_property_ids", []))
            if not set(property_ids) <= active_properties:
                errors.append("evidence-use trace references inactive startup properties")
        if startup_errors:
            errors.extend(startup_errors)
    if not set(property_ids) <= available_properties:
        errors.append("evidence-use trace references unavailable latent properties")
    if v15_trace and not set(bridge_ids) <= set(property_ids):
        errors.append("V15 utility bridge factor use must be backed by prior factor use")
    if payload.get("prior_decision") in {"used", "modified"} and not property_ids:
        errors.append("used prior requires at least one latent property reference")
    if payload.get("prior_decision") in {"rejected", "not_available"} and property_ids:
        errors.append("rejected or unavailable prior must not claim property use")

    available_hits: set[tuple[str, str, str, str, str]] = set()
    available_hit_locations: set[tuple[str, str, str, str]] = set()
    available_store_hits: set[tuple[str, str, str, str, str]] = set()
    if retrieval_results is not None:
        if retrieval_results.get("contract_version") != EVIDENCE_RESULTS_CONTRACT:
            errors.append("invalid retrieval results contract")
        for result in retrieval_results.get("results", []):
            if not isinstance(result, dict):
                continue
            query_id = str(result.get("query_id") or "")
            for hit in result.get("hits", []):
                if isinstance(hit, dict):
                    location = (
                        str(hit.get("document_id") or ""),
                        str(hit.get("source_id") or ""),
                        str(hit.get("path") or ""),
                        str(hit.get("locator") or ""),
                    )
                    available_hits.add((query_id, *location))
                    available_hit_locations.add(location)
    if local_evidence_store is not None:
        store_errors = validate_local_evidence_store(local_evidence_store)
        if store_errors:
            errors.extend(store_errors)
        for document in local_evidence_store.get("documents", []):
            if not isinstance(document, dict):
                continue
            available_store_hits.add(
                (
                    "LOCAL_STORE",
                    str(document.get("document_id") or ""),
                    str(document.get("source_id") or ""),
                    str(document.get("path") or ""),
                    "full_document",
                )
            )
    citations = payload.get("citations")
    if not isinstance(citations, list):
        errors.append("evidence-use trace citations must be a list")
        citations = []
    seen_citations: set[tuple[str, str, str, str, str]] = set()
    for citation in citations:
        if not isinstance(citation, dict) or set(citation) != CITATION_FIELDS:
            errors.append("evidence-use trace citation fields do not match the contract")
            continue
        key = tuple(
            str(citation.get(field) or "")
            for field in ("query_id", "document_id", "source_id", "path", "locator")
        )
        if key in seen_citations:
            errors.append("evidence-use trace contains duplicate citations")
        seen_citations.add(key)
        if (
            key not in available_hits
            and key[1:] not in available_hit_locations
            and key not in available_store_hits
        ):
            errors.append("evidence-use trace citation does not resolve to retrieved text")
        if not _safe_relative(citation.get("path")):
            errors.append("evidence-use trace citation path is unsafe")
        if citation.get("usage") not in CITATION_USAGES:
            errors.append("evidence-use trace citation usage is invalid")
        if not _text(citation.get("influence")):
            errors.append("evidence-use trace citation influence must be non-empty")
    if payload.get("retrieval_decision") in {"used", "challenged"} and not citations:
        errors.append("used retrieval requires at least one resolvable citation")
    if payload.get("retrieval_decision") in {"rejected", "not_available"} and citations:
        errors.append("rejected or unavailable retrieval must not claim citation use")
    if payload.get("generated_hypothesis_id") != hypothesis.get("hypothesis_id"):
        errors.append("evidence-use trace hypothesis ID mismatch")
    return errors


def summarize_prior_utilization(
    rows: list[dict[str, object]],
    *,
    known_factor_ids: list[str],
) -> dict[str, object]:
    """Summarize whether curated prior knowledge helped downstream hypotheses."""
    if not rows:
        raise ValueError("prior utilization requires at least one trace row")
    if (
        not known_factor_ids
        or not all(_text(value) for value in known_factor_ids)
        or len(known_factor_ids) != len(set(known_factor_ids))
    ):
        raise ValueError("known prior factor IDs must be unique non-empty strings")

    known = set(known_factor_ids)
    available_count = 0
    read_count = 0
    use_count = 0
    rejection_count = 0
    successful_use_count = 0
    used_factor_total = 0
    factor_use_counts = {factor_id: 0 for factor_id in known_factor_ids}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"trace", "outcome_success"}:
            raise ValueError("prior utilization rows must contain trace and outcome_success")
        trace = row["trace"]
        success = row["outcome_success"]
        if not isinstance(trace, dict) or not isinstance(success, bool):
            raise ValueError("prior utilization trace or outcome is invalid")
        if not _text(trace.get("generated_hypothesis_id")):
            raise ValueError("prior utilization trace needs a hypothesis ID")
        available = trace.get("prior_available")
        read = trace.get("prior_read")
        decision = trace.get("prior_decision")
        factor_ids = trace.get("property_ids_used")
        if (
            not isinstance(available, bool)
            or not isinstance(read, bool)
            or decision not in PRIOR_DECISIONS
            or not isinstance(factor_ids, list)
            or not all(_text(value) for value in factor_ids)
            or len(factor_ids) != len(set(factor_ids))
        ):
            raise ValueError("prior utilization trace fields are invalid")
        if not set(factor_ids) <= known:
            raise ValueError("prior utilization references an unknown factor")
        if not available:
            if read or decision != "not_available" or factor_ids:
                raise ValueError("unavailable prior utilization trace is inconsistent")
            continue
        if not read or decision == "not_available":
            raise ValueError("available prior utilization trace is inconsistent")
        available_count += 1
        read_count += int(read)
        used = decision in {"used", "modified"}
        rejected = decision == "rejected"
        if used != bool(factor_ids):
            raise ValueError("prior utilization decision and factor use disagree")
        use_count += int(used)
        rejection_count += int(rejected)
        successful_use_count += int(used and success)
        used_factor_total += len(factor_ids)
        for factor_id in factor_ids:
            factor_use_counts[str(factor_id)] += 1

    used_factors = sum(count > 0 for count in factor_use_counts.values())
    return {
        "contract_version": PRIOR_UTILIZATION_CONTRACT,
        "trace_count": len(rows),
        "prior_available_count": available_count,
        "prior_read_rate": (
            read_count / available_count if available_count else None
        ),
        "prior_use_rate": use_count / available_count if available_count else None,
        "prior_rejection_rate": (
            rejection_count / available_count if available_count else None
        ),
        "successful_prior_use_rate": (
            successful_use_count / use_count if use_count else None
        ),
        "factor_coverage": used_factors / len(known_factor_ids),
        "mean_factors_per_proposal": used_factor_total / len(rows),
        "factor_use_counts": factor_use_counts,
    }
