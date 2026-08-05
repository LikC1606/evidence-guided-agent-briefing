#!/usr/bin/env python3
"""Compile auditable reference-class evidence into a frozen predictive prior."""

from __future__ import annotations

import copy
import json
import math
from typing import Any

from scripts.latent_scientific_prior import contains_route_directive
from scripts.task_belief_contracts import canonical_sha256


REFERENCE_CASES_CONTRACT = "egab.reference_class_cases.v1"
PREDICTIVE_PRIOR_CONTRACT = "egab.reference_class_predictive_prior.v1"
PREDICTIVE_PRIOR_CARD_CONTRACT = "egab.predictive_prior_card.v1"
PREDICTIVE_PRIOR_CURATION_AUDIT_CONTRACT = "egab.predictive_prior_curation_audit.v1"
HEADROOM_AUDIT_CONTRACT = "egab.predictive_prior_headroom.v1"
REFERENCE_CLASS_PROBABILITY_MODEL = "beta_binomial_reference_class"
SOURCE_CONDITIONED_PROBABILITY_MODEL = (
    "beta_binomial_reference_class_then_bounded_source_likelihood_ratio"
)
VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL = (
    "beta_binomial_reference_class_then_visible_task_likelihood_ratio"
)
UNIFORM_REFERENCE_CONTROL_PROBABILITY_MODEL = "uniform_beta_reference_control"
PROBABILITY_MODES = {
    "uniform",
    "literature",
    "permuted",
    "uniform_posterior",
    "literature_posterior",
}
FACTOR_TYPES = {"property", "mechanism", "assumption", "failure_mode"}
CASE_STATES = {"true", "false", "unknown"}
MIN_MATCHED_SOURCES = 5
NON_NEUTRAL_DISTANCE = 0.10
CREDIBLE_LEVEL = 0.90
ALPHA_PRIOR = 1.0
BETA_PRIOR = 1.0
DEFAULT_MAX_PREDICTIVE_PRIOR_CARD_BYTES = 4_000
PREDICTIVE_PRIOR_QUALITY_DIMENSIONS = [
    "atomicity",
    "scope_boundedness",
    "actionability",
    "source_traceability",
    "compactness",
]

REFERENCE_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_snapshot_sha256",
    "target_context",
    "reference_class_rule",
    "factors",
}
REFERENCE_FACTOR_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
    "cases",
}
OPERATIONAL_BOUNDARY_FIELDS = {
    "supported_structure",
    "required_invariants",
    "unsupported_substitutions",
}
REFERENCE_CASE_FIELDS = {
    "case_id",
    "state",
    "source_id",
    "evidence_id",
    "context_match",
    "explicit_support",
    "locator",
}
REFERENCE_CASE_CLUSTER_FIELDS = {*REFERENCE_CASE_FIELDS, "source_cluster_id"}
COMPILED_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_snapshot_sha256",
    "reference_cases_sha256",
    "prior_timing",
    "proposal_space",
    "probability_model",
    "alpha_prior",
    "beta_prior",
    "minimum_matched_sources",
    "non_neutral_distance",
    "credible_level",
    "factor_count",
    "informative_factor_count",
    "prior_readiness",
    "factor_text_sha256",
    "factors",
}
COMPILED_FACTOR_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
    "matched_true_count",
    "matched_false_count",
    "matched_source_count",
    "posterior_alpha",
    "posterior_beta",
    "probability_true",
    "probability_false",
    "credible_interval",
    "leave_one_source_out",
    "source_refs",
    "informative",
    "abstain_reasons",
}
SOURCE_REF_FIELDS = {"case_id", "state", "source_id", "evidence_id", "locator"}
CARD_FIELDS = {
    "contract_version",
    "task_id",
    "prior_timing",
    "proposal_space",
    "factor_semantics",
    "probability_mode",
    "factor_count",
    "factor_text_sha256",
    "factors",
}
CARD_FACTOR_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
    "reference_count",
    "probability_true",
    "probability_false",
    "credible_interval",
    "source_refs",
}
CARD_SOURCE_REF_FIELDS = {"source_id", "evidence_id", "locator"}
INTERVAL_FIELDS = {"level", "lower", "upper", "method"}
LOO_FIELDS = {"probability_min", "probability_max", "direction_stable"}
HEADROOM_FIELDS = {
    "contract_version",
    "task_id",
    "status",
    "ceiling_reached",
    "native_artifact_sha256",
    "evaluator_sha256",
    "treatment_outcomes_seen",
    "reason_codes",
}
CURATION_AUDIT_FIELDS = {
    "contract_version",
    "task_id",
    "predictive_prior_card_sha256",
    "prior_timing",
    "proposal_space",
    "online_update",
    "quality_dimensions",
    "factor_count",
    "factor_audits",
    "canonical_bytes",
    "maximum_bytes",
    "compactness",
    "status",
}
CURATION_FACTOR_AUDIT_FIELDS = {
    "factor_id",
    "atomicity",
    "scope_boundedness",
    "actionability",
    "source_traceability",
    "failure_reasons",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _probability(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _string_list(value: object, *, nonempty: bool = False) -> bool:
    return (
        isinstance(value, list)
        and (bool(value) or not nonempty)
        and all(_text(item) for item in value)
    )


def _operational_boundary_errors(value: object, *, context: str) -> list[str]:
    if not isinstance(value, dict) or set(value) != OPERATIONAL_BOUNDARY_FIELDS:
        return [f"{context} operational boundary fields do not match"]
    errors: list[str] = []
    for field in sorted(OPERATIONAL_BOUNDARY_FIELDS):
        if not _string_list(value.get(field), nonempty=True):
            errors.append(
                f"{context} operational boundary {field} must be non-empty strings"
            )
        elif len(value[field]) != len(set(value[field])):
            errors.append(
                f"{context} operational boundary {field} must be unique"
            )
    return errors


def validate_reference_class_cases(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != REFERENCE_CASES_CONTRACT
    ):
        return ["invalid reference-class cases contract"]
    errors: list[str] = []
    if set(payload) != REFERENCE_FIELDS:
        errors.append("reference-class cases fields do not match the contract")
    if not _text(payload.get("task_id")):
        errors.append("reference-class task ID must be non-empty")
    if not _sha256(payload.get("evidence_snapshot_sha256")):
        errors.append("reference-class evidence snapshot must be sha256")
    if not isinstance(payload.get("target_context"), dict) or not payload.get(
        "target_context"
    ):
        errors.append("reference-class target context must be a non-empty object")
    if not _text(payload.get("reference_class_rule")):
        errors.append("reference-class rule must be non-empty")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("reference-class factors must be non-empty")
        factors = []
    factor_ids: list[str] = []
    for factor in factors:
        if not isinstance(factor, dict) or set(factor) not in {
            frozenset(REFERENCE_FACTOR_FIELDS),
            frozenset({*REFERENCE_FACTOR_FIELDS, "operational_boundary"}),
        }:
            errors.append("reference-class factor fields do not match the contract")
            continue
        factor_id = factor.get("factor_id")
        if not _text(factor_id):
            errors.append("reference-class factor ID must be non-empty")
        else:
            factor_ids.append(str(factor_id))
        if factor.get("factor_type") not in FACTOR_TYPES:
            errors.append("reference-class factor type is invalid")
        for field in (
            "question",
            "state_true",
            "state_false",
            "observable_if_true",
            "observable_if_false",
        ):
            if not _text(factor.get(field)):
                errors.append(f"reference-class factor {field} must be non-empty")
        if (
            str(factor.get("observable_if_true") or "").casefold()
            == str(factor.get("observable_if_false") or "").casefold()
        ):
            errors.append("reference-class true and false observables must differ")
        if not _string_list(factor.get("scope_conditions"), nonempty=True):
            errors.append("reference-class scope conditions must be non-empty strings")
        if "operational_boundary" in factor:
            errors.extend(
                _operational_boundary_errors(
                    factor["operational_boundary"], context="reference-class factor"
                )
            )
        cases = factor.get("cases")
        if not isinstance(cases, list) or not cases:
            errors.append("reference-class factor cases must be non-empty")
            continue
        case_ids: list[str] = []
        counted_sources: list[str] = []
        counted_clusters: dict[str, str] = {}
        clustered_cases = any(
            isinstance(case, dict) and "source_cluster_id" in case for case in cases
        )
        for case in cases:
            if not isinstance(case, dict) or set(case) not in {
                frozenset(REFERENCE_CASE_FIELDS),
                frozenset(REFERENCE_CASE_CLUSTER_FIELDS),
            }:
                errors.append("reference-class case fields do not match the contract")
                continue
            if not _text(case.get("case_id")):
                errors.append("reference-class case ID must be non-empty")
            else:
                case_ids.append(str(case["case_id"]))
            state = case.get("state")
            if state not in CASE_STATES:
                errors.append("reference-class case state is invalid")
            for field in ("source_id", "evidence_id"):
                if not _text(case.get(field)):
                    errors.append(f"reference-class case {field} must be non-empty")
            if "source_cluster_id" in case and not _text(
                case.get("source_cluster_id")
            ):
                errors.append(
                    "reference-class case source_cluster_id must be non-empty"
                )
            if not isinstance(case.get("context_match"), bool):
                errors.append("reference-class context_match must be boolean")
            if not isinstance(case.get("explicit_support"), bool):
                errors.append("reference-class explicit_support must be boolean")
            if not isinstance(case.get("locator"), dict) or not case.get("locator"):
                errors.append("reference-class case locator must be a non-empty object")
            if state in {"true", "false"} and case.get("explicit_support") is not True:
                errors.append(
                    "counted true/false cases require explicit source support"
                )
            if (
                state in {"true", "false"}
                and case.get("context_match") is True
                and _text(case.get("source_id"))
            ):
                counted_sources.append(str(case["source_id"]))
                if clustered_cases:
                    cluster_id = case.get("source_cluster_id")
                    if not _text(cluster_id):
                        errors.append(
                            "all counted reference cases require source_cluster_id "
                            "when source clustering is used"
                        )
                    else:
                        previous = counted_clusters.get(str(cluster_id))
                        if previous is not None and previous != state:
                            errors.append(
                                "reference cases in one source cluster must share a state"
                            )
                        counted_clusters[str(cluster_id)] = str(state)
        if len(case_ids) != len(set(case_ids)):
            errors.append("reference-class case IDs must be unique within a factor")
        if len(counted_sources) != len(set(counted_sources)):
            errors.append(
                "counted reference cases must use independent source IDs within a factor"
            )
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("reference-class factor IDs must be unique")
    return errors


def validate_reference_evidence_bindings(
    reference_cases: dict[str, Any], evidence_snapshot: dict[str, Any]
) -> list[str]:
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        return errors
    if (
        canonical_sha256(evidence_snapshot)
        != reference_cases["evidence_snapshot_sha256"]
    ):
        errors.append("reference-class evidence snapshot hash mismatch")
    evidence_rows = evidence_snapshot.get("evidence")
    if not isinstance(evidence_rows, list):
        return [*errors, "evidence snapshot requires evidence rows"]
    known = {
        (str(row.get("source_id") or ""), str(row.get("evidence_id") or ""))
        for row in evidence_rows
        if isinstance(row, dict)
    }
    for factor in reference_cases["factors"]:
        for case in factor["cases"]:
            if (case["source_id"], case["evidence_id"]) not in known:
                errors.append(
                    "reference-class case does not resolve to frozen evidence: "
                    f"{case['source_id']}/{case['evidence_id']}"
                )
    return errors


def _beta_fraction(a: float, b: float, x: float) -> float:
    maximum_iterations = 200
    epsilon = 3e-14
    minimum = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < minimum:
        d = minimum
    d = 1.0 / d
    result = d
    for iteration in range(1, maximum_iterations + 1):
        even = 2 * iteration
        aa = iteration * (b - iteration) * x / ((qam + even) * (a + even))
        d = 1.0 + aa * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + aa / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        result *= d * c
        aa = -(a + iteration) * (qab + iteration) * x / ((a + even) * (qap + even))
        d = 1.0 + aa * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + aa / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        delta = d * c
        result *= delta
        if abs(delta - 1.0) < epsilon:
            break
    return result


def _regularized_beta(x: float, a: float, b: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_fraction(a, b, x) / a
    return 1.0 - front * _beta_fraction(b, a, 1.0 - x) / b


def _beta_quantile(probability: float, a: float, b: float) -> float:
    if probability <= 0.0:
        return 0.0
    if probability >= 1.0:
        return 1.0
    lower = 0.0
    upper = 1.0
    for _ in range(80):
        midpoint = (lower + upper) / 2.0
        if _regularized_beta(midpoint, a, b) < probability:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2.0


def _rounded(value: float) -> float:
    return round(float(value), 12)


def _factor_text_projection(factor: dict[str, Any]) -> dict[str, object]:
    projection = {
        "factor_id": factor["factor_id"],
        "factor_type": factor["factor_type"],
        "question": factor["question"],
        "state_true": factor["state_true"],
        "state_false": factor["state_false"],
        "observable_if_true": factor["observable_if_true"],
        "observable_if_false": factor["observable_if_false"],
        "scope_conditions": copy.deepcopy(factor["scope_conditions"]),
        "reference_count": factor.get(
            "reference_count", factor.get("matched_source_count")
        ),
        "source_refs": [
            {
                "source_id": row["source_id"],
                "evidence_id": row["evidence_id"],
                "locator": copy.deepcopy(row["locator"]),
            }
            for row in factor["source_refs"]
        ],
    }
    if "operational_boundary" in factor:
        projection["operational_boundary"] = copy.deepcopy(
            factor["operational_boundary"]
        )
    return projection


def predictive_factor_text_sha256(factors: list[dict[str, Any]]) -> str:
    return canonical_sha256([_factor_text_projection(row) for row in factors])


def compile_reference_class_predictive_prior(
    reference_cases: dict[str, Any],
    *,
    source_group_by_case: dict[str, str] | None = None,
) -> dict[str, object]:
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        raise ValueError("; ".join(errors))
    compiled_factors: list[dict[str, object]] = []
    informative_count = 0
    for factor in reference_cases["factors"]:
        matched = [
            case
            for case in factor["cases"]
            if case["context_match"]
            and case["explicit_support"]
            and case["state"] in {"true", "false"}
        ]
        explicit_clusters = {
            str(case["case_id"]): str(case["source_cluster_id"])
            for case in matched
            if "source_cluster_id" in case
        }
        if source_group_by_case is not None and explicit_clusters:
            disagreements = [
                case_id
                for case_id, cluster_id in explicit_clusters.items()
                if source_group_by_case.get(case_id) != cluster_id
            ]
            if disagreements:
                raise ValueError(
                    "source-group map disagrees with source_cluster_id values"
                )
        group_by_case = source_group_by_case or (
            explicit_clusters if explicit_clusters else None
        )
        if group_by_case is not None:
            if any(
                str(case["case_id"]) not in group_by_case for case in matched
            ):
                raise ValueError(
                    "source-group map does not cover matched reference cases"
                )
            # A family contributes one exchangeable observation.  Keeping the
            # first deterministic case prevents one repository or generator
            # family from masquerading as many independent studies.
            retained: list[dict[str, Any]] = []
            seen_groups: set[str] = set()
            for case in sorted(
                matched,
                key=lambda row: (
                    str(group_by_case[str(row["case_id"])]),
                    str(row["source_id"]),
                    str(row["case_id"]),
                ),
            ):
                group = str(group_by_case[str(case["case_id"])])
                if group in seen_groups:
                    continue
                seen_groups.add(group)
                retained.append(case)
            matched = retained
        true_count = sum(case["state"] == "true" for case in matched)
        false_count = sum(case["state"] == "false" for case in matched)
        alpha = ALPHA_PRIOR + true_count
        beta = BETA_PRIOR + false_count
        probability_true = alpha / (alpha + beta)
        tail = (1.0 - CREDIBLE_LEVEL) / 2.0
        interval = {
            "level": CREDIBLE_LEVEL,
            "lower": _rounded(_beta_quantile(tail, alpha, beta)),
            "upper": _rounded(_beta_quantile(1.0 - tail, alpha, beta)),
            "method": "beta_equal_tail",
        }
        loo_probabilities: list[float] = []
        for case in matched:
            loo_true = true_count - int(case["state"] == "true")
            loo_false = false_count - int(case["state"] == "false")
            loo_probabilities.append(
                (ALPHA_PRIOR + loo_true)
                / (ALPHA_PRIOR + BETA_PRIOR + loo_true + loo_false)
            )
        if not loo_probabilities:
            loo_probabilities = [0.5]
        if probability_true > 0.5:
            direction_stable = all(value > 0.5 for value in loo_probabilities)
        elif probability_true < 0.5:
            direction_stable = all(value < 0.5 for value in loo_probabilities)
        else:
            direction_stable = False
        reasons: list[str] = []
        if len(matched) < MIN_MATCHED_SOURCES:
            reasons.append("insufficient_independent_matched_sources")
        distance_from_neutral = abs(probability_true - 0.5)
        if distance_from_neutral < NON_NEUTRAL_DISTANCE and not math.isclose(
            distance_from_neutral,
            NON_NEUTRAL_DISTANCE,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            reasons.append("posterior_mean_is_neutral")
        if not direction_stable:
            reasons.append("leave_one_source_out_direction_is_unstable")
        informative = not reasons
        informative_count += int(informative)
        compiled_factor: dict[str, object] = {
                "factor_id": factor["factor_id"],
                "factor_type": factor["factor_type"],
                "question": factor["question"],
                "state_true": factor["state_true"],
                "state_false": factor["state_false"],
                "observable_if_true": factor["observable_if_true"],
                "observable_if_false": factor["observable_if_false"],
                "scope_conditions": copy.deepcopy(factor["scope_conditions"]),
                "matched_true_count": true_count,
                "matched_false_count": false_count,
                "matched_source_count": len(matched),
                "posterior_alpha": alpha,
                "posterior_beta": beta,
                "probability_true": _rounded(probability_true),
                "probability_false": _rounded(1.0 - probability_true),
                "credible_interval": interval,
                "leave_one_source_out": {
                    "probability_min": _rounded(min(loo_probabilities)),
                    "probability_max": _rounded(max(loo_probabilities)),
                    "direction_stable": direction_stable,
                },
                "source_refs": [
                    {
                        "case_id": case["case_id"],
                        "state": case["state"],
                        "source_id": case["source_id"],
                        "evidence_id": case["evidence_id"],
                        "locator": copy.deepcopy(case["locator"]),
                    }
                    for case in matched
                ],
                "informative": informative,
                "abstain_reasons": reasons,
            }
        if "operational_boundary" in factor:
            compiled_factor["operational_boundary"] = copy.deepcopy(
                factor["operational_boundary"]
            )
        compiled_factors.append(compiled_factor)
    result: dict[str, object] = {
        "contract_version": PREDICTIVE_PRIOR_CONTRACT,
        "task_id": reference_cases["task_id"],
        "evidence_snapshot_sha256": reference_cases["evidence_snapshot_sha256"],
        "reference_cases_sha256": canonical_sha256(reference_cases),
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "probability_model": REFERENCE_CLASS_PROBABILITY_MODEL,
        "alpha_prior": ALPHA_PRIOR,
        "beta_prior": BETA_PRIOR,
        "minimum_matched_sources": MIN_MATCHED_SOURCES,
        "non_neutral_distance": NON_NEUTRAL_DISTANCE,
        "credible_level": CREDIBLE_LEVEL,
        "factor_count": len(compiled_factors),
        "informative_factor_count": informative_count,
        "prior_readiness": "ready" if informative_count else "abstain",
        "factor_text_sha256": predictive_factor_text_sha256(compiled_factors),
        "factors": compiled_factors,
    }
    compiled_errors = validate_reference_class_predictive_prior(result)
    if compiled_errors:
        raise ValueError("; ".join(compiled_errors))
    return result


def _validate_interval(value: object, *, methods: set[str]) -> list[str]:
    if not isinstance(value, dict) or set(value) != INTERVAL_FIELDS:
        return ["predictive prior credible interval fields do not match"]
    errors: list[str] = []
    if value.get("level") != CREDIBLE_LEVEL:
        errors.append("predictive prior credible interval level mismatch")
    if not _probability(value.get("lower")) or not _probability(value.get("upper")):
        errors.append("predictive prior credible bounds must be probabilities")
    elif float(value["lower"]) > float(value["upper"]):
        errors.append("predictive prior credible interval is reversed")
    if value.get("method") not in methods:
        errors.append("predictive prior credible interval method is invalid")
    return errors


def validate_reference_class_predictive_prior(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_PRIOR_CONTRACT
    ):
        return ["invalid reference-class predictive prior contract"]
    errors: list[str] = []
    if set(payload) != COMPILED_FIELDS:
        errors.append("predictive prior fields do not match the contract")
    if not _text(payload.get("task_id")):
        errors.append("predictive prior task ID must be non-empty")
    for field in ("evidence_snapshot_sha256", "reference_cases_sha256"):
        if not _sha256(payload.get(field)):
            errors.append(f"predictive prior {field} must be sha256")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("predictive prior timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("predictive prior proposal space must remain open")
    if payload.get("probability_model") not in {
        REFERENCE_CLASS_PROBABILITY_MODEL,
        SOURCE_CONDITIONED_PROBABILITY_MODEL,
        VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL,
        UNIFORM_REFERENCE_CONTROL_PROBABILITY_MODEL,
    }:
        errors.append("predictive prior probability model is invalid")
    if (
        payload.get("alpha_prior") != ALPHA_PRIOR
        or payload.get("beta_prior") != BETA_PRIOR
    ):
        errors.append("predictive prior beta hyperparameters mismatch")
    if payload.get("minimum_matched_sources") != MIN_MATCHED_SOURCES:
        errors.append("predictive prior source threshold mismatch")
    if payload.get("non_neutral_distance") != NON_NEUTRAL_DISTANCE:
        errors.append("predictive prior non-neutral threshold mismatch")
    if payload.get("credible_level") != CREDIBLE_LEVEL:
        errors.append("predictive prior credible level mismatch")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("predictive prior factors must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("predictive prior factor count mismatch")
    informative_count = 0
    factor_ids: list[str] = []
    for factor in factors:
        if not isinstance(factor, dict) or set(factor) not in {
            frozenset(COMPILED_FACTOR_FIELDS),
            frozenset({*COMPILED_FACTOR_FIELDS, "operational_boundary"}),
        }:
            errors.append("predictive prior factor fields do not match the contract")
            continue
        if not _text(factor.get("factor_id")):
            errors.append("predictive prior factor ID must be non-empty")
        else:
            factor_ids.append(str(factor["factor_id"]))
        for field in (
            "question",
            "state_true",
            "state_false",
            "observable_if_true",
            "observable_if_false",
        ):
            if not _text(factor.get(field)):
                errors.append(f"predictive prior factor {field} must be non-empty")
        if factor.get("factor_type") not in FACTOR_TYPES:
            errors.append("predictive prior factor type is invalid")
        if not _string_list(factor.get("scope_conditions"), nonempty=True):
            errors.append("predictive prior scope conditions are invalid")
        if "operational_boundary" in factor:
            errors.extend(
                _operational_boundary_errors(
                    factor["operational_boundary"], context="predictive prior factor"
                )
            )
        for field in (
            "matched_true_count",
            "matched_false_count",
            "matched_source_count",
        ):
            if type(factor.get(field)) is not int or int(factor[field]) < 0:
                errors.append(f"predictive prior {field} must be non-negative integer")
        if factor.get("matched_source_count") != factor.get(
            "matched_true_count"
        ) + factor.get("matched_false_count"):
            errors.append("predictive prior matched source count mismatch")
        if not _probability(factor.get("probability_true")) or not _probability(
            factor.get("probability_false")
        ):
            errors.append("predictive prior probabilities are invalid")
        elif not math.isclose(
            float(factor["probability_true"]) + float(factor["probability_false"]),
            1.0,
            abs_tol=1e-10,
        ):
            errors.append("predictive prior probabilities must sum to one")
        errors.extend(
            _validate_interval(
                factor.get("credible_interval"),
                methods={
                    "beta_equal_tail",
                    "bounded_source_lr_transformed_beta_equal_tail",
                    "visible_task_lr_transformed_beta_equal_tail",
                },
            )
        )
        loo = factor.get("leave_one_source_out")
        if not isinstance(loo, dict) or set(loo) != LOO_FIELDS:
            errors.append("predictive prior leave-one-source-out fields mismatch")
        elif not _probability(loo.get("probability_min")) or not _probability(
            loo.get("probability_max")
        ):
            errors.append("predictive prior leave-one-source-out bounds invalid")
        elif not isinstance(loo.get("direction_stable"), bool):
            errors.append("predictive prior LOO direction flag must be boolean")
        refs = factor.get("source_refs")
        if not isinstance(refs, list):
            errors.append("predictive prior source refs must be a list")
            refs = []
        for ref in refs:
            if not isinstance(ref, dict) or set(ref) != SOURCE_REF_FIELDS:
                errors.append("predictive prior source ref fields mismatch")
        if not isinstance(factor.get("informative"), bool):
            errors.append("predictive prior informative flag must be boolean")
        else:
            informative_count += int(factor["informative"])
        if not _string_list(factor.get("abstain_reasons")):
            errors.append("predictive prior abstain reasons must be strings")
        if bool(factor.get("informative")) == bool(factor.get("abstain_reasons")):
            errors.append("predictive prior informative and abstain states conflict")
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("predictive prior factor IDs must be unique")
    if payload.get("informative_factor_count") != informative_count:
        errors.append("predictive prior informative factor count mismatch")
    expected_readiness = "ready" if informative_count else "abstain"
    if payload.get("prior_readiness") != expected_readiness:
        errors.append("predictive prior readiness mismatch")
    if factors and payload.get("factor_text_sha256") != predictive_factor_text_sha256(
        factors
    ):
        errors.append("predictive prior factor text hash mismatch")
    return errors


def build_predictive_prior_card(
    compiled_prior: dict[str, Any], *, probability_mode: str
) -> dict[str, object]:
    errors = validate_reference_class_predictive_prior(compiled_prior)
    if errors:
        raise ValueError("; ".join(errors))
    if probability_mode not in PROBABILITY_MODES:
        raise ValueError(f"unsupported predictive probability mode: {probability_mode}")
    admitted = [row for row in compiled_prior["factors"] if row["informative"]]
    if not admitted:
        raise ValueError("predictive prior has no admitted factors")
    assignments = [
        (
            row["probability_true"],
            row["probability_false"],
            copy.deepcopy(row["credible_interval"]),
        )
        for row in admitted
    ]
    if probability_mode == "uniform":
        assignments = [
            (
                0.5,
                0.5,
                {
                    "level": CREDIBLE_LEVEL,
                    "lower": 0.0,
                    "upper": 1.0,
                    "method": "neutral_control",
                },
            )
            for _ in admitted
        ]
    elif probability_mode == "permuted":
        if len(assignments) < 2:
            raise ValueError("permuted predictive prior requires at least two factors")
        assignments = [*assignments[1:], assignments[0]]
    factors: list[dict[str, object]] = []
    for source, assignment in zip(admitted, assignments, strict=True):
        probability_true, probability_false, interval = assignment
        source_refs: list[dict[str, object]] = []
        seen_refs: set[tuple[str, str]] = set()
        for ref in source["source_refs"]:
            key = (str(ref["source_id"]), str(ref["evidence_id"]))
            if key in seen_refs:
                continue
            seen_refs.add(key)
            source_refs.append(
                {
                    "source_id": ref["source_id"],
                    "evidence_id": ref["evidence_id"],
                    "locator": copy.deepcopy(ref["locator"]),
                }
            )
        card_factor: dict[str, object] = {
                "factor_id": source["factor_id"],
                "factor_type": source["factor_type"],
                "question": source["question"],
                "state_true": source["state_true"],
                "state_false": source["state_false"],
                "observable_if_true": source["observable_if_true"],
                "observable_if_false": source["observable_if_false"],
                "scope_conditions": copy.deepcopy(source["scope_conditions"]),
                "reference_count": source["matched_source_count"],
                "probability_true": probability_true,
                "probability_false": probability_false,
                "credible_interval": interval,
                "source_refs": source_refs,
            }
        if "operational_boundary" in source:
            card_factor["operational_boundary"] = copy.deepcopy(
                source["operational_boundary"]
            )
        factors.append(card_factor)
    card: dict[str, object] = {
        "contract_version": PREDICTIVE_PRIOR_CARD_CONTRACT,
        "task_id": compiled_prior["task_id"],
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "reference_class_predictive_state",
        "probability_mode": probability_mode,
        "factor_count": len(factors),
        "factor_text_sha256": predictive_factor_text_sha256(factors),
        "factors": factors,
    }
    card_errors = validate_predictive_prior_card(card)
    if card_errors:
        raise ValueError("; ".join(card_errors))
    return card


def validate_predictive_prior_card(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_PRIOR_CARD_CONTRACT
    ):
        return ["invalid predictive prior card contract"]
    errors: list[str] = []
    if set(payload) != CARD_FIELDS:
        errors.append("predictive prior card fields do not match the contract")
    if not _text(payload.get("task_id")):
        errors.append("predictive prior card task ID must be non-empty")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("predictive prior card timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("predictive prior card proposal space must remain open")
    if payload.get("factor_semantics") != "reference_class_predictive_state":
        errors.append("predictive prior card factor semantics are invalid")
    mode = payload.get("probability_mode")
    if mode not in PROBABILITY_MODES:
        errors.append("predictive prior card probability mode is invalid")
    factors = payload.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("predictive prior card factors must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("predictive prior card factor count mismatch")
    factor_ids: list[str] = []
    for factor in factors:
        if not isinstance(factor, dict) or set(factor) not in {
            frozenset(CARD_FACTOR_FIELDS),
            frozenset({*CARD_FACTOR_FIELDS, "operational_boundary"}),
        }:
            errors.append("predictive prior card factor fields do not match")
            continue
        if not _text(factor.get("factor_id")):
            errors.append("predictive prior card factor ID must be non-empty")
        else:
            factor_ids.append(str(factor["factor_id"]))
        for field in (
            "question",
            "state_true",
            "state_false",
            "observable_if_true",
            "observable_if_false",
        ):
            if not _text(factor.get(field)):
                errors.append(f"predictive prior card {field} must be non-empty")
        if factor.get("factor_type") not in FACTOR_TYPES:
            errors.append("predictive prior card factor type is invalid")
        if not _string_list(factor.get("scope_conditions"), nonempty=True):
            errors.append("predictive prior card scope conditions are invalid")
        if "operational_boundary" in factor:
            errors.extend(
                _operational_boundary_errors(
                    factor["operational_boundary"],
                    context="predictive prior card factor",
                )
            )
        if (
            type(factor.get("reference_count")) is not int
            or int(factor.get("reference_count", -1)) < MIN_MATCHED_SOURCES
        ):
            errors.append("predictive prior card reference count is too small")
        if not _probability(factor.get("probability_true")) or not _probability(
            factor.get("probability_false")
        ):
            errors.append("predictive prior card probabilities are invalid")
        elif not math.isclose(
            float(factor["probability_true"]) + float(factor["probability_false"]),
            1.0,
            abs_tol=1e-10,
        ):
            errors.append("predictive prior card probabilities must sum to one")
        errors.extend(
            _validate_interval(
                factor.get("credible_interval"),
                methods={
                    "beta_equal_tail",
                    "bounded_source_lr_transformed_beta_equal_tail",
                    "visible_task_lr_transformed_beta_equal_tail",
                    "neutral_control",
                },
            )
        )
        refs = factor.get("source_refs")
        if not isinstance(refs, list) or not refs:
            errors.append("predictive prior card source refs must be non-empty")
            refs = []
        for ref in refs:
            if not isinstance(ref, dict) or set(ref) != CARD_SOURCE_REF_FIELDS:
                errors.append("predictive prior card source ref fields mismatch")
        if mode == "uniform" and (
            factor.get("probability_true") != 0.5
            or factor.get("probability_false") != 0.5
            or not isinstance(factor.get("credible_interval"), dict)
            or factor["credible_interval"].get("method") != "neutral_control"
        ):
            errors.append("uniform predictive prior card must be neutral")
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("predictive prior card factor IDs must be unique")
    if factors and payload.get("factor_text_sha256") != predictive_factor_text_sha256(
        factors
    ):
        errors.append("predictive prior card factor text hash mismatch")
    return errors


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _factor_curation_audit(factor: dict[str, Any]) -> dict[str, object]:
    text_fields = [
        str(factor["question"]),
        str(factor["state_true"]),
        str(factor["state_false"]),
        str(factor["observable_if_true"]),
        str(factor["observable_if_false"]),
        *(str(value) for value in factor["scope_conditions"]),
    ]
    atomicity = len(
        {
            str(factor["question"]).strip().casefold(),
            str(factor["state_true"]).strip().casefold(),
            str(factor["state_false"]).strip().casefold(),
        }
    ) == 3 and not any(contains_route_directive(value) for value in text_fields)
    source_refs = factor["source_refs"]
    reference_count = int(factor["reference_count"])
    independent_source_ids = {str(ref["source_id"]) for ref in source_refs}
    evidence_bindings = {
        (str(ref["source_id"]), str(ref["evidence_id"])) for ref in source_refs
    }
    checks = {
        "atomicity": atomicity,
        "scope_boundedness": bool(factor["scope_conditions"]),
        "actionability": (
            str(factor["observable_if_true"]).strip().casefold()
            != str(factor["observable_if_false"]).strip().casefold()
        ),
        "source_traceability": (
            reference_count >= MIN_MATCHED_SOURCES
            and len(source_refs) == reference_count
            and len(independent_source_ids) == reference_count
            and len(evidence_bindings) == reference_count
        ),
    }
    return {
        "factor_id": factor["factor_id"],
        **checks,
        "failure_reasons": [name for name, passed in checks.items() if not passed],
    }


def build_predictive_prior_curation_audit(
    card: dict[str, Any],
    *,
    maximum_bytes: int = DEFAULT_MAX_PREDICTIVE_PRIOR_CARD_BYTES,
) -> dict[str, object]:
    """Audit whether an agent-facing prior is compact, bounded, and usable."""
    errors = validate_predictive_prior_card(card)
    if errors:
        raise ValueError("; ".join(errors))
    if type(maximum_bytes) is not int or maximum_bytes <= 0:
        raise ValueError("maximum predictive prior bytes must be positive")

    factor_audits = [_factor_curation_audit(factor) for factor in card["factors"]]

    canonical_bytes = len(_canonical_bytes(card))
    compactness = canonical_bytes <= maximum_bytes
    passed = compactness and all(not row["failure_reasons"] for row in factor_audits)
    audit: dict[str, object] = {
        "contract_version": PREDICTIVE_PRIOR_CURATION_AUDIT_CONTRACT,
        "task_id": card["task_id"],
        "predictive_prior_card_sha256": canonical_sha256(card),
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "online_update": False,
        "quality_dimensions": list(PREDICTIVE_PRIOR_QUALITY_DIMENSIONS),
        "factor_count": len(factor_audits),
        "factor_audits": factor_audits,
        "canonical_bytes": canonical_bytes,
        "maximum_bytes": maximum_bytes,
        "compactness": compactness,
        "status": "passed" if passed else "rejected",
    }
    audit_errors = validate_predictive_prior_curation_audit(audit, card=card)
    if audit_errors:
        raise ValueError("; ".join(audit_errors))
    return audit


def validate_predictive_prior_curation_audit(
    payload: object,
    *,
    card: dict[str, Any] | None = None,
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != PREDICTIVE_PRIOR_CURATION_AUDIT_CONTRACT
    ):
        return ["invalid predictive prior curation audit contract"]
    errors: list[str] = []
    if set(payload) != CURATION_AUDIT_FIELDS:
        errors.append("predictive prior curation audit fields do not match")
    if not _text(payload.get("task_id")):
        errors.append("predictive prior curation audit task ID is invalid")
    if not _sha256(payload.get("predictive_prior_card_sha256")):
        errors.append("predictive prior curation card hash is invalid")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("predictive prior curation timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("predictive prior curation must preserve open proposals")
    if payload.get("online_update") is not False:
        errors.append("predictive prior curation must be frozen")
    if payload.get("quality_dimensions") != PREDICTIVE_PRIOR_QUALITY_DIMENSIONS:
        errors.append("predictive prior curation dimensions do not match")
    maximum_bytes = payload.get("maximum_bytes")
    canonical_bytes = payload.get("canonical_bytes")
    if type(maximum_bytes) is not int or maximum_bytes <= 0:
        errors.append("predictive prior curation maximum bytes are invalid")
    if type(canonical_bytes) is not int or canonical_bytes <= 0:
        errors.append("predictive prior curation canonical bytes are invalid")
    expected_compactness = (
        type(maximum_bytes) is int
        and type(canonical_bytes) is int
        and canonical_bytes <= maximum_bytes
    )
    if payload.get("compactness") is not expected_compactness:
        errors.append("predictive prior curation compactness mismatch")

    rows = payload.get("factor_audits")
    if not isinstance(rows, list) or not rows:
        errors.append("predictive prior curation factor audits are invalid")
        rows = []
    if payload.get("factor_count") != len(rows):
        errors.append("predictive prior curation factor count mismatch")
    factor_ids: list[str] = []
    any_factor_failure = False
    for row in rows:
        if not isinstance(row, dict) or set(row) != CURATION_FACTOR_AUDIT_FIELDS:
            errors.append("predictive prior factor audit fields do not match")
            continue
        if not _text(row.get("factor_id")):
            errors.append("predictive prior curation factor ID is invalid")
        factor_ids.append(str(row.get("factor_id") or ""))
        failed = [
            name
            for name in (
                "atomicity",
                "scope_boundedness",
                "actionability",
                "source_traceability",
            )
            if row.get(name) is not True
        ]
        if row.get("failure_reasons") != failed:
            errors.append("predictive prior factor audit reasons do not match")
        any_factor_failure = any_factor_failure or bool(failed)
    if len(factor_ids) != len(set(factor_ids)):
        errors.append("predictive prior curation factor IDs must be unique")
    expected_status = (
        "passed" if expected_compactness and not any_factor_failure else "rejected"
    )
    if payload.get("status") != expected_status:
        errors.append("predictive prior curation status mismatch")

    if card is not None:
        card_errors = validate_predictive_prior_card(card)
        if card_errors:
            errors.extend(card_errors)
        else:
            if payload.get("task_id") != card.get("task_id"):
                errors.append("predictive prior curation task mismatch")
            if payload.get("predictive_prior_card_sha256") != canonical_sha256(card):
                errors.append("predictive prior curation card hash mismatch")
            if payload.get("canonical_bytes") != len(_canonical_bytes(card)):
                errors.append("predictive prior curation card byte count mismatch")
            expected_ids = [str(row["factor_id"]) for row in card["factors"]]
            if factor_ids != expected_ids:
                errors.append("predictive prior curation factor order mismatch")
            expected_factor_audits = [
                _factor_curation_audit(factor) for factor in card["factors"]
            ]
            if rows != expected_factor_audits:
                errors.append(
                    "predictive prior curation factor audit does not match card"
                )
    return errors


def build_headroom_audit(
    *,
    task_id: str,
    ceiling_reached: bool,
    native_artifact_sha256: str,
    evaluator_sha256: str,
) -> dict[str, object]:
    result: dict[str, object] = {
        "contract_version": HEADROOM_AUDIT_CONTRACT,
        "task_id": task_id,
        "status": "rejected" if ceiling_reached else "passed",
        "ceiling_reached": ceiling_reached,
        "native_artifact_sha256": native_artifact_sha256,
        "evaluator_sha256": evaluator_sha256,
        "treatment_outcomes_seen": False,
        "reason_codes": ["native_first_round_ceiling"] if ceiling_reached else [],
    }
    errors = validate_headroom_audit(result)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def build_prospective_headroom_audit(
    *, task_id: str, evaluator_sha256: str
) -> dict[str, object]:
    """Record that target headroom was intentionally not screened."""
    result: dict[str, object] = {
        "contract_version": HEADROOM_AUDIT_CONTRACT,
        "task_id": task_id,
        "status": "not_screened_prospective",
        "ceiling_reached": False,
        "native_artifact_sha256": None,
        "evaluator_sha256": evaluator_sha256,
        "treatment_outcomes_seen": False,
        "reason_codes": ["prospective_outcome_blind_design"],
    }
    errors = validate_headroom_audit(result)
    if errors:
        raise ValueError("; ".join(errors))
    return result


def validate_headroom_audit(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != HEADROOM_AUDIT_CONTRACT
    ):
        return ["invalid predictive-prior headroom audit contract"]
    errors: list[str] = []
    if set(payload) != HEADROOM_FIELDS:
        errors.append("predictive-prior headroom fields do not match")
    if not _text(payload.get("task_id")):
        errors.append("predictive-prior headroom task ID must be non-empty")
    prospective = payload.get("status") == "not_screened_prospective"
    if payload.get("status") not in {
        "passed",
        "rejected",
        "not_screened_prospective",
    }:
        errors.append("predictive-prior headroom status is invalid")
    if not isinstance(payload.get("ceiling_reached"), bool):
        errors.append("predictive-prior ceiling flag must be boolean")
    expected = "rejected" if payload.get("ceiling_reached") else "passed"
    if not prospective and payload.get("status") != expected:
        errors.append("predictive-prior headroom status mismatch")
    if prospective:
        if payload.get("ceiling_reached") is not False:
            errors.append("prospective headroom audit cannot declare a ceiling")
        if payload.get("native_artifact_sha256") is not None:
            errors.append("prospective headroom audit cannot bind a Native outcome")
        if payload.get("reason_codes") != ["prospective_outcome_blind_design"]:
            errors.append("prospective headroom audit reason mismatch")
    elif not _sha256(payload.get("native_artifact_sha256")):
        errors.append("predictive-prior headroom native_artifact_sha256 must be sha256")
    if not _sha256(payload.get("evaluator_sha256")):
        errors.append("predictive-prior headroom evaluator_sha256 must be sha256")
    if payload.get("treatment_outcomes_seen") is not False:
        errors.append("predictive-prior headroom audit must be treatment-blind")
    if not _string_list(payload.get("reason_codes")):
        errors.append("predictive-prior headroom reason codes must be strings")
    if payload.get("ceiling_reached") and not payload.get("reason_codes"):
        errors.append("rejected headroom audit requires a reason")
    if (
        not prospective
        and not payload.get("ceiling_reached")
        and payload.get("reason_codes")
    ):
        errors.append("passed headroom audit must not have reasons")
    return errors
