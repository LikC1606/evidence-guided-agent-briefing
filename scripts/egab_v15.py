#!/usr/bin/env python3
"""Small, auditable V15 contracts for task-conditioned EGAB priors.

V15 keeps the action space open.  The controller only compiles a posterior
over task properties and exposes the resulting state-dependent consequences;
it never materializes or ranks implementation candidates.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.latent_scientific_prior import contains_route_directive
from scripts.reference_class_predictive_prior import (
    PREDICTIVE_PRIOR_CONTRACT,
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


V15_SCOPE_CONTRACT = "egab.structured_task_scope.v1"
V15_SCOPE_AUDIT_CONTRACT = "egab.structured_task_scope_audit.v1"
V15_VISIBLE_DATA_CONTRACT = "egab.visible_task_observations.v1"
V15_LIKELIHOOD_CALIBRATION_CONTRACT = "egab.visible_task_likelihood_calibration.v1"
V15_POSTERIOR_AUDIT_CONTRACT = "egab.task_posterior_audit.v1"
V15_DECISION_BRIDGE_CONTRACT = "egab.factor_decision_bridge.v2"
V15_BENCHMARK_ADMISSION_CONTRACT = "egab.benchmark_admission.v2"
V15_PREDICTIVE_PROBABILITY_MODEL = (
    "beta_binomial_reference_class_then_visible_task_likelihood_ratio"
)

SCOPE_KINDS = {"integer", "number", "string", "boolean", "set"}
SCOPE_MATCHES = {"exact", "absolute_tolerance", "relative_tolerance", "set_overlap"}
OUTCOME_TERMS = (
    "validation metric",
    "validation error",
    "test metric",
    "test error",
    "hidden score",
    "target outcome",
    "target label",
    "residual",
)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def _number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _safe_relative(path: object) -> bool:
    if not isinstance(path, str):
        return False
    value = PurePosixPath(path)
    return not value.is_absolute() and ".." not in value.parts and str(value) not in {"", "."}


def validate_scope_schema(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_SCOPE_CONTRACT:
        return ["invalid structured task scope contract"]
    errors: list[str] = []
    if set(payload) != {"contract_version", "fields"}:
        errors.append("structured task scope fields do not match")
    fields = payload.get("fields")
    if not isinstance(fields, dict) or not fields:
        return [*errors, "structured task scope requires fields"]
    for name, spec in fields.items():
        if not _text(name) or not isinstance(spec, dict):
            errors.append("structured task scope field specification is invalid")
            continue
        if set(spec) != {"kind", "match", "tolerance", "minimum_jaccard"}:
            errors.append(f"structured task scope specification fields mismatch: {name}")
            continue
        kind = spec.get("kind")
        match = spec.get("match")
        if kind not in SCOPE_KINDS or match not in SCOPE_MATCHES:
            errors.append(f"structured task scope kind or match is invalid: {name}")
        if kind in {"integer", "number"} and match not in {"exact", "absolute_tolerance", "relative_tolerance"}:
            errors.append(f"numeric scope field has invalid matcher: {name}")
        if kind in {"string", "boolean"} and match != "exact":
            errors.append(f"scalar scope field must use exact matching: {name}")
        if kind == "set" and match != "set_overlap":
            errors.append(f"set scope field must use set_overlap matching: {name}")
        tolerance = spec.get("tolerance")
        if match in {"absolute_tolerance", "relative_tolerance"}:
            if not _number(tolerance) or float(tolerance) < 0:
                errors.append(f"scope tolerance is invalid: {name}")
        elif tolerance is not None:
            errors.append(f"scope tolerance must be null for exact or set matching: {name}")
        minimum = spec.get("minimum_jaccard")
        if match == "set_overlap":
            if not _number(minimum) or not 0.0 < float(minimum) <= 1.0:
                errors.append(f"scope minimum_jaccard is invalid: {name}")
        elif minimum is not None:
            errors.append(f"scope minimum_jaccard must be null outside set matching: {name}")
    return errors


def _validate_context_value(kind: str, value: object) -> bool:
    if kind == "integer":
        return type(value) is int
    if kind == "number":
        return _number(value)
    if kind == "string":
        return _text(value)
    if kind == "boolean":
        return type(value) is bool
    if kind == "set":
        return isinstance(value, list) and bool(value) and len(value) == len(set(value)) and all(_text(v) for v in value)
    return False


def match_structured_scope(
    target_context: dict[str, object],
    case_context: dict[str, object],
    scope_schema: dict[str, object],
) -> dict[str, object]:
    """Match a reference context without falling back to natural language."""
    errors = validate_scope_schema(scope_schema)
    if errors:
        raise ValueError("; ".join(errors))
    fields = scope_schema["fields"]
    assert isinstance(fields, dict)
    mismatches: list[str] = []
    diagnostics: dict[str, object] = {}
    for name in sorted(fields):
        spec = fields[name]
        assert isinstance(spec, dict)
        kind = str(spec["kind"])
        target = target_context.get(name)
        case = case_context.get(name)
        valid = _validate_context_value(kind, target) and _validate_context_value(kind, case)
        matched = False
        score: float | None = None
        if valid:
            matcher = str(spec["match"])
            if matcher == "exact":
                matched = target == case
                score = 1.0 if matched else 0.0
            elif matcher == "absolute_tolerance":
                distance = abs(float(target) - float(case))
                tolerance = float(spec["tolerance"])
                matched = distance <= tolerance
                score = max(0.0, 1.0 - distance / max(tolerance, 1e-12)) if tolerance else float(matched)
            elif matcher == "relative_tolerance":
                distance = abs(float(target) - float(case)) / max(abs(float(target)), 1.0)
                tolerance = float(spec["tolerance"])
                matched = distance <= tolerance
                score = max(0.0, 1.0 - distance / max(tolerance, 1e-12)) if tolerance else float(matched)
            elif matcher == "set_overlap":
                target_set = set(target)
                case_set = set(case)
                union = target_set | case_set
                score = len(target_set & case_set) / len(union) if union else 0.0
                matched = score >= float(spec["minimum_jaccard"])
        if not valid:
            mismatches.append(name)
        elif not matched:
            mismatches.append(name)
        diagnostics[name] = {
            "kind": kind,
            "match": str(spec["match"]),
            "target": copy.deepcopy(target),
            "case": copy.deepcopy(case),
            "matched": matched,
            "score": None if score is None else round(score, 12),
        }
    return {
        "matched": not mismatches,
        "mismatch_fields": mismatches,
        "diagnostics": diagnostics,
    }


def _case_identities(reference_cases: dict[str, Any]) -> dict[str, dict[str, str]]:
    identities: dict[str, dict[str, str]] = {}
    for factor in reference_cases["factors"]:
        for case in factor["cases"]:
            case_id = str(case["case_id"])
            identity = {
                "case_id": case_id,
                "source_id": str(case["source_id"]),
                "evidence_id": str(case["evidence_id"]),
            }
            if case_id in identities and identities[case_id] != identity:
                raise ValueError(f"reference case identity conflict: {case_id}")
            identities[case_id] = identity
    return identities


def _validate_case_maps(
    reference_cases: dict[str, Any],
    case_contexts: dict[str, dict[str, object]],
    case_source_families: dict[str, str],
) -> None:
    expected = set(_case_identities(reference_cases))
    if set(case_contexts) != expected:
        raise ValueError("case contexts must cover every reference case exactly once")
    if set(case_source_families) != expected or not all(_text(v) for v in case_source_families.values()):
        raise ValueError("case source families must cover every reference case exactly once")


def build_scope_audit(
    reference_cases: dict[str, Any],
    *,
    target_context: dict[str, object],
    case_contexts: dict[str, dict[str, object]],
    case_source_families: dict[str, str],
    scope_schema: dict[str, object],
) -> tuple[dict[str, Any], dict[str, bool]]:
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        raise ValueError("; ".join(errors))
    _validate_case_maps(reference_cases, case_contexts, case_source_families)
    if not isinstance(target_context, dict) or not target_context:
        raise ValueError("target context must be a non-empty object")
    scope_errors = validate_scope_schema(scope_schema)
    if scope_errors:
        raise ValueError("; ".join(scope_errors))
    fields = scope_schema["fields"]
    assert isinstance(fields, dict)
    missing_target = sorted(set(fields) - set(target_context))
    if missing_target:
        raise ValueError("target context is missing scoped fields: " + ",".join(missing_target))
    case_rows: list[dict[str, object]] = []
    matches: dict[str, bool] = {}
    for case_id in sorted(case_contexts):
        result = match_structured_scope(target_context, case_contexts[case_id], scope_schema)
        matches[case_id] = bool(result["matched"])
        identity = _case_identities(reference_cases)[case_id]
        case_rows.append(
            {
                **identity,
                "source_family": case_source_families[case_id],
                "context": copy.deepcopy(case_contexts[case_id]),
                **result,
            }
        )
    audit: dict[str, Any] = {
        "contract_version": V15_SCOPE_AUDIT_CONTRACT,
        "task_id": str(reference_cases["task_id"]),
        "matching_method": "typed_field_match_no_natural_language_fallback",
        "scope_schema_sha256": canonical_sha256(scope_schema),
        "target_context_sha256": canonical_sha256(target_context),
        "target_context": copy.deepcopy(target_context),
        "case_count": len(case_rows),
        "matched_case_count": sum(matches.values()),
        "independent_source_family_count": len({case_source_families[c] for c, matched in matches.items() if matched}),
        "cases": case_rows,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }
    return audit, matches


def _loo_family_brier(
    cases: list[dict[str, Any]], case_source_families: dict[str, str]
) -> float:
    if not cases:
        return 0.25
    errors: list[float] = []
    groups = sorted({case_source_families[str(case["case_id"])] for case in cases})
    for held_out_group in groups:
        retained = [case for case in cases if case_source_families[str(case["case_id"])] != held_out_group]
        held_out = [case for case in cases if case_source_families[str(case["case_id"])] == held_out_group]
        true_count = sum(case["state"] == "true" for case in retained)
        false_count = sum(case["state"] == "false" for case in retained)
        probability = (1.0 + true_count) / (2.0 + true_count + false_count)
        for case in held_out:
            truth = 1.0 if case["state"] == "true" else 0.0
            errors.append((probability - truth) ** 2)
    return sum(errors) / len(errors) if errors else 0.25


def _family_audit(
    matched_reference: dict[str, Any], case_source_families: dict[str, str]
) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    for factor in matched_reference["factors"]:
        matched = [
            case for case in factor["cases"]
            if case["context_match"] and case["explicit_support"] and case["state"] in {"true", "false"}
        ]
        family_ids = {case_source_families[str(case["case_id"])] for case in matched}
        true_families = {case_source_families[str(case["case_id"])] for case in matched if case["state"] == "true"}
        false_families = {case_source_families[str(case["case_id"])] for case in matched if case["state"] == "false"}
        loo = _loo_family_brier(matched, case_source_families)
        rows.append(
            {
                "factor_id": str(factor["factor_id"]),
                "matched_family_count": len(family_ids),
                "true_family_count": len(true_families),
                "false_family_count": len(false_families),
                "leave_one_family_out_brier": round(loo, 12),
                "status": "admitted" if len(family_ids) >= 5 and true_families and false_families and loo < 0.25 else "abstain",
                "abstain_reasons": [
                    reason for reason, condition in (
                        ("fewer_than_five_independent_source_families", len(family_ids) < 5),
                        ("no_true_state_family", not true_families),
                        ("no_false_state_family", not false_families),
                        ("leave_one_family_out_brier_does_not_beat_uniform", loo >= 0.25),
                    ) if condition
                ],
            }
        )
    return {
        "contract_version": "egab.source_family_admission.v1",
        "independence_unit": "source_family",
        "factor_count": len(rows),
        "factors": rows,
        "admitted_factor_ids": [row["factor_id"] for row in rows if row["status"] == "admitted"],
    }


def compile_v15_reference_prior(
    reference_cases: dict[str, Any],
    *,
    target_context: dict[str, object],
    case_contexts: dict[str, dict[str, object]],
    case_source_families: dict[str, str],
    scope_schema: dict[str, object],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Match structured scope, deduplicate by source family, then compile Bayes prior."""
    scope_audit, matches = build_scope_audit(
        reference_cases,
        target_context=target_context,
        case_contexts=case_contexts,
        case_source_families=case_source_families,
        scope_schema=scope_schema,
    )
    matched = copy.deepcopy(reference_cases)
    matched["target_context"] = copy.deepcopy(target_context)
    for factor in matched["factors"]:
        for case in factor["cases"]:
            case["context_match"] = matches[str(case["case_id"])]
        eligible = [
            case
            for case in factor["cases"]
            if case["context_match"]
            and case["explicit_support"]
            and case["state"] in {"true", "false"}
        ]
        families = [case_source_families[str(case["case_id"])] for case in eligible]
        duplicates = sorted({family for family in families if families.count(family) > 1})
        if duplicates:
            raise ValueError(
                f"factor {factor['factor_id']} has duplicate eligible source families: "
                + ",".join(duplicates)
            )
    prior = compile_reference_class_predictive_prior(
        matched, source_group_by_case=case_source_families
    )
    family_audit = _family_audit(matched, case_source_families)
    scope_audit["factor_admission"] = family_audit
    scope_audit["admitted_factor_count"] = len(family_audit["admitted_factor_ids"])
    if not family_audit["admitted_factor_ids"]:
        prior["prior_readiness"] = "abstain"
        for factor in prior["factors"]:
            factor["informative"] = False
            factor["abstain_reasons"] = [*factor["abstain_reasons"], "source_family_admission_abstained"]
        prior["informative_factor_count"] = 0
        prior["factor_text_sha256"] = canonical_sha256(
            [
                {
                    "factor_id": row["factor_id"],
                    "factor_type": row["factor_type"],
                    "question": row["question"],
                    "state_true": row["state_true"],
                    "state_false": row["state_false"],
                    "observable_if_true": row["observable_if_true"],
                    "observable_if_false": row["observable_if_false"],
                    "scope_conditions": row["scope_conditions"],
                    "reference_count": row["matched_source_count"],
                    "source_refs": row["source_refs"],
                }
                for row in prior["factors"]
            ]
        )
    errors = validate_reference_class_predictive_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    scope_audit["base_prior_sha256"] = canonical_sha256(prior)
    scope_audit["status"] = "admitted" if prior["prior_readiness"] == "ready" else "abstain"
    scope_audit["scope_schema"] = copy.deepcopy(scope_schema)
    scope_audit["case_source_families_sha256"] = canonical_sha256(case_source_families)
    return matched, prior, scope_audit


def validate_v15_scope_audit(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_SCOPE_AUDIT_CONTRACT:
        return ["invalid V15 scope audit contract"]
    required = {
        "contract_version", "task_id", "matching_method", "scope_schema_sha256",
        "target_context_sha256", "target_context", "case_count", "matched_case_count",
        "independent_source_family_count", "cases", "target_outcomes_seen",
        "treatment_outcomes_seen", "factor_admission", "admitted_factor_count",
        "base_prior_sha256", "status", "scope_schema", "case_source_families_sha256",
    }
    errors: list[str] = []
    if set(payload) != required:
        errors.append("V15 scope audit fields do not match")
    if not _text(payload.get("task_id")) or payload.get("matching_method") != "typed_field_match_no_natural_language_fallback":
        errors.append("V15 scope audit identity or method is invalid")
    for field in ("scope_schema_sha256", "target_context_sha256", "base_prior_sha256", "case_source_families_sha256"):
        if not _sha256(payload.get(field)):
            errors.append(f"V15 scope audit {field} is invalid")
    if validate_scope_schema(payload.get("scope_schema")):
        errors.append("V15 scope audit embeds an invalid scope schema")
    if payload.get("target_context_sha256") != canonical_sha256(payload.get("target_context")):
        errors.append("V15 scope audit target context hash mismatch")
    cases = payload.get("cases")
    if not isinstance(cases, list) or payload.get("case_count") != len(cases):
        errors.append("V15 scope audit case count is invalid")
        cases = []
    if payload.get("matched_case_count") != sum(bool(row.get("matched")) for row in cases if isinstance(row, dict)):
        errors.append("V15 scope audit matched case count is invalid")
    matched_families = {
        str(row.get("source_family"))
        for row in cases
        if isinstance(row, dict) and row.get("matched") is True
    }
    if payload.get("independent_source_family_count") != len(matched_families):
        errors.append("V15 scope audit source family count is invalid")
    admission = payload.get("factor_admission")
    admitted_ids = admission.get("admitted_factor_ids", []) if isinstance(admission, dict) else []
    if not isinstance(admitted_ids, list) or payload.get("admitted_factor_count") != len(admitted_ids):
        errors.append("V15 scope audit admitted factor count is invalid")
    expected_status = "admitted" if admitted_ids else "abstain"
    if payload.get("status") != expected_status:
        errors.append("V15 scope audit status is invalid")
    if payload.get("target_outcomes_seen") is not False or payload.get("treatment_outcomes_seen") is not False:
        errors.append("V15 scope audit contains target or treatment outcomes")
    return errors


VISIBLE_FIELDS = {
    "factor_id",
    "observation_id",
    "value",
    "profile_field",
    "observed_value",
    "calibration_entry_id",
    "evidence_path",
    "evidence_sha256",
    "rationale",
}
CALIBRATION_ROOT_FIELDS = {
    "contract_version",
    "calibration_id",
    "frozen_before_target_profile",
    "target_profile_seen",
    "target_outcomes_seen",
    "treatment_outcomes_seen",
    "entries",
}
CALIBRATION_ENTRY_FIELDS = {
    "calibration_entry_id",
    "factor_id",
    "likelihood_model",
    "signal_definition",
    "cases",
}
CALIBRATION_CASE_FIELDS = {"case_id", "source_family", "state", "signal_present"}
SIGNAL_DEFINITION_FIELDS = {"profile_field", "operator", "reference_value"}
SIGNAL_OPERATORS = {"equals", "less_than", "greater_than", "contains"}


def _profile_value(profile: dict[str, Any], field: str) -> object:
    current: object = profile
    for part in field.split("."):
        if not part or not isinstance(current, dict) or part not in current:
            raise ValueError(f"public profile field is missing: {field}")
        current = current[part]
    return current


def _evaluate_signal(value: object, definition: dict[str, Any]) -> bool:
    operator = definition["operator"]
    reference = definition["reference_value"]
    if operator == "equals":
        return value == reference
    if operator in {"less_than", "greater_than"}:
        if not _number(value) or not _number(reference):
            raise ValueError("numeric signal predicate requires numeric values")
        return float(value) < float(reference) if operator == "less_than" else float(value) > float(reference)
    if operator == "contains":
        if isinstance(value, str) and isinstance(reference, str):
            return reference in value
        if isinstance(value, list):
            return reference in value
        raise ValueError("contains signal predicate requires a string or list profile value")
    raise ValueError("unsupported signal predicate")


def _calibration_entry_statistics(entry: dict[str, Any]) -> dict[str, object]:
    cases = entry["cases"]
    true_cases = [row for row in cases if row["state"] == "true"]
    false_cases = [row for row in cases if row["state"] == "false"]
    likelihood_true = (1.0 + sum(bool(row["signal_present"]) for row in true_cases)) / (2.0 + len(true_cases))
    likelihood_false = (1.0 + sum(bool(row["signal_present"]) for row in false_cases)) / (2.0 + len(false_cases))
    errors: list[float] = []
    for held_out in cases:
        retained = [
            row
            for row in cases
            if row["source_family"] != held_out["source_family"]
            and row["state"] == held_out["state"]
        ]
        probability = (1.0 + sum(bool(row["signal_present"]) for row in retained)) / (2.0 + len(retained))
        errors.append((probability - float(bool(held_out["signal_present"]))) ** 2)
    return {
        "source_family_count": len({str(row["source_family"]) for row in cases}),
        "likelihood_signal_if_true": round(likelihood_true, 12),
        "likelihood_signal_if_false": round(likelihood_false, 12),
        "leave_one_family_out_brier": round(sum(errors) / len(errors), 12),
    }


def validate_likelihood_calibration(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_LIKELIHOOD_CALIBRATION_CONTRACT:
        return ["invalid visible-task likelihood calibration contract"]
    errors: list[str] = []
    if set(payload) != CALIBRATION_ROOT_FIELDS:
        errors.append("visible-task likelihood calibration fields do not match")
    if not _text(payload.get("calibration_id")):
        errors.append("visible-task likelihood calibration ID is invalid")
    if (
        payload.get("frozen_before_target_profile") is not True
        or payload.get("target_profile_seen") is not False
        or payload.get("target_outcomes_seen") is not False
        or payload.get("treatment_outcomes_seen") is not False
    ):
        errors.append("visible-task likelihood calibration was not frozen before target information")
    entries = payload.get("entries")
    if not isinstance(entries, list) or not entries:
        return [*errors, "visible-task likelihood calibration requires entries"]
    entry_ids: list[str] = []
    factor_ids: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != CALIBRATION_ENTRY_FIELDS:
            errors.append("visible-task likelihood calibration entry fields mismatch")
            continue
        entry_id = str(entry.get("calibration_entry_id") or "")
        factor_id = str(entry.get("factor_id") or "")
        entry_ids.append(entry_id)
        factor_ids.append(factor_id)
        if not _text(entry_id) or not _text(factor_id):
            errors.append("visible-task likelihood calibration entry identity is invalid")
        if entry.get("likelihood_model") != "beta_binomial_binary_signal":
            errors.append(f"visible-task likelihood calibration model is invalid: {entry_id}")
        definition = entry.get("signal_definition")
        if (
            not isinstance(definition, dict)
            or set(definition) != SIGNAL_DEFINITION_FIELDS
            or not _text(definition.get("profile_field"))
            or definition.get("operator") not in SIGNAL_OPERATORS
        ):
            errors.append(f"visible-task likelihood calibration signal definition is invalid: {entry_id}")
        elif definition["operator"] in {"less_than", "greater_than"} and not _number(definition.get("reference_value")):
            errors.append(f"visible-task likelihood calibration numeric signal reference is invalid: {entry_id}")
        cases = entry.get("cases")
        if not isinstance(cases, list) or not cases:
            errors.append(f"visible-task likelihood calibration cases are missing: {entry_id}")
            continue
        case_ids: list[str] = []
        families: list[str] = []
        states: list[str] = []
        valid_cases = True
        for case in cases:
            if not isinstance(case, dict) or set(case) != CALIBRATION_CASE_FIELDS:
                errors.append(f"visible-task likelihood calibration case fields mismatch: {entry_id}")
                valid_cases = False
                continue
            case_ids.append(str(case.get("case_id") or ""))
            families.append(str(case.get("source_family") or ""))
            states.append(str(case.get("state") or ""))
            if (
                not _text(case.get("case_id"))
                or not _text(case.get("source_family"))
                or case.get("state") not in {"true", "false"}
                or type(case.get("signal_present")) is not bool
            ):
                errors.append(f"visible-task likelihood calibration case is invalid: {entry_id}")
                valid_cases = False
        if len(case_ids) != len(set(case_ids)):
            errors.append(f"visible-task likelihood calibration case IDs repeat: {entry_id}")
        if len(families) != len(set(families)):
            errors.append(f"visible-task likelihood calibration source families repeat: {entry_id}")
        if len(set(families)) < 5:
            errors.append(f"visible-task likelihood calibration needs five source families: {entry_id}")
        if set(states) != {"true", "false"}:
            errors.append(f"visible-task likelihood calibration needs both factor states: {entry_id}")
        if valid_cases and len(families) == len(set(families)) and set(states) == {"true", "false"}:
            statistics = _calibration_entry_statistics(entry)
            if float(statistics["leave_one_family_out_brier"]) >= 0.25:
                errors.append(f"visible-task likelihood calibration does not beat uniform: {entry_id}")
    if len(entry_ids) != len(set(entry_ids)) or len(factor_ids) != len(set(factor_ids)):
        errors.append("visible-task likelihood calibration entries must be unique by entry and factor")
    return errors


def validate_visible_task_observations(
    payload: object, *, task_root: Path | None = None
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_VISIBLE_DATA_CONTRACT:
        return ["invalid visible task observation contract"]
    errors: list[str] = []
    if set(payload) != {
        "contract_version", "task_id", "timing", "outcome_blind",
        "calibration_artifact_path", "calibration_artifact_sha256", "observations",
    }:
        errors.append("visible task observation fields do not match")
    if not _text(payload.get("task_id")) or payload.get("timing") != "before_first_attempt":
        errors.append("visible task observations must be frozen before the first attempt")
    if payload.get("outcome_blind") is not True:
        errors.append("visible task observations must be outcome blind")
    rows = payload.get("observations")
    if not isinstance(rows, list) or not rows:
        return [*errors, "visible task observations must be non-empty"]
    ids: list[str] = []
    factors: list[str] = []
    root = task_root.expanduser().resolve() if task_root is not None else None
    for row in rows:
        if not isinstance(row, dict) or set(row) != VISIBLE_FIELDS:
            errors.append("visible task observation fields mismatch")
            continue
        factor_id = str(row.get("factor_id") or "")
        observation_id = str(row.get("observation_id") or "")
        factors.append(factor_id)
        ids.append(observation_id)
        if not _text(factor_id) or not _text(observation_id):
            errors.append("visible task observation IDs must be non-empty")
        if not _text(row.get("profile_field")) or not _text(row.get("calibration_entry_id")):
            errors.append("visible task observation calibration binding is invalid")
        if not _text(row.get("value")) or not _text(row.get("rationale")):
            errors.append("visible task observation text fields must be non-empty")
        if not _safe_relative(row.get("evidence_path")) or not _sha256(row.get("evidence_sha256")):
            errors.append("visible task observation evidence binding is invalid")
        forbidden_text = " ".join(str(row.get(field) or "") for field in ("value", "rationale")).casefold()
        if any(term in forbidden_text for term in OUTCOME_TERMS):
            errors.append(f"visible task observation contains outcome information: {observation_id}")
        if root is not None:
            path = root.joinpath(*PurePosixPath(str(row["evidence_path"])).parts).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                errors.append(f"visible task observation evidence is missing: {observation_id}")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != row["evidence_sha256"]:
                errors.append(f"visible task observation evidence hash mismatch: {observation_id}")
            else:
                try:
                    profile = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(profile, dict):
                        raise ValueError("public profile must be a JSON object")
                    actual = _profile_value(profile, str(row["profile_field"]))
                    if actual != row.get("observed_value"):
                        errors.append(f"visible task observation value mismatch: {observation_id}")
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    errors.append(f"visible task observation profile is invalid: {observation_id}:{exc}")
    if len(ids) != len(set(ids)):
        errors.append("visible task observation IDs must be unique")
    if len(factors) != len(set(factors)):
        errors.append("visible task observations require one row per factor")
    if not _safe_relative(payload.get("calibration_artifact_path")) or not _sha256(payload.get("calibration_artifact_sha256")):
        errors.append("visible task likelihood calibration artifact binding is invalid")
    elif root is not None:
        calibration_path = root.joinpath(
            *PurePosixPath(str(payload["calibration_artifact_path"])).parts
        ).resolve()
        if not calibration_path.is_relative_to(root) or not calibration_path.is_file():
            errors.append("visible task likelihood calibration artifact is missing")
        elif hashlib.sha256(calibration_path.read_bytes()).hexdigest() != payload["calibration_artifact_sha256"]:
            errors.append("visible task likelihood calibration artifact hash mismatch")
    return errors


def _transform_probability(probability: float, likelihood_ratio: float) -> float:
    odds = probability / (1.0 - probability)
    posterior_odds = odds * likelihood_ratio
    return posterior_odds / (1.0 + posterior_odds)


def condition_visible_task_posterior(
    base_prior: dict[str, Any], observations: dict[str, Any], *, task_root: Path | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    errors = validate_reference_class_predictive_prior(base_prior)
    errors.extend(validate_visible_task_observations(observations, task_root=task_root))
    if errors:
        raise ValueError("; ".join(errors))
    if task_root is None:
        raise ValueError("visible task posterior requires a task root for calibration verification")
    root = task_root.expanduser().resolve()
    calibration_path = root.joinpath(
        *PurePosixPath(str(observations["calibration_artifact_path"])).parts
    ).resolve()
    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    calibration_errors = validate_likelihood_calibration(calibration)
    if calibration_errors:
        raise ValueError("; ".join(calibration_errors))
    if base_prior.get("prior_readiness") != "ready":
        raise ValueError("visible task posterior requires an admitted reference prior")
    if observations["task_id"] != base_prior["task_id"]:
        raise ValueError("visible task observations and prior task IDs differ")
    by_factor = {str(row["factor_id"]): row for row in observations["observations"]}
    expected = {str(row["factor_id"]) for row in base_prior["factors"] if row["informative"]}
    if set(by_factor) != expected:
        raise ValueError("visible task observations must cover every informative factor exactly once")
    calibration_by_id = {
        str(row["calibration_entry_id"]): row for row in calibration["entries"]
    }
    posterior = copy.deepcopy(base_prior)
    posterior["probability_model"] = V15_PREDICTIVE_PROBABILITY_MODEL
    audit_rows: list[dict[str, object]] = []
    for factor in posterior["factors"]:
        factor_id = str(factor["factor_id"])
        if not factor["informative"]:
            continue
        observation = by_factor[factor_id]
        entry_id = str(observation["calibration_entry_id"])
        if entry_id not in calibration_by_id:
            raise ValueError(f"visible task observation calibration entry is missing: {entry_id}")
        calibration_entry = calibration_by_id[entry_id]
        if calibration_entry["factor_id"] != factor_id:
            raise ValueError(f"visible task observation calibration factor mismatch: {factor_id}")
        definition = calibration_entry["signal_definition"]
        if observation["profile_field"] != definition["profile_field"]:
            raise ValueError(f"visible task observation profile field mismatch: {factor_id}")
        calibration_statistics = _calibration_entry_statistics(calibration_entry)
        signal_present = _evaluate_signal(observation["observed_value"], definition)
        likelihood_true = float(calibration_statistics["likelihood_signal_if_true"])
        likelihood_false = float(calibration_statistics["likelihood_signal_if_false"])
        if not signal_present:
            likelihood_true = 1.0 - likelihood_true
            likelihood_false = 1.0 - likelihood_false
        base_probability = float(factor["probability_true"])
        likelihood_ratio = likelihood_true / likelihood_false
        conditioned_probability = _transform_probability(base_probability, likelihood_ratio)
        interval = factor["credible_interval"]
        factor["credible_interval"] = {
            "level": interval["level"],
            "lower": round(
                _transform_probability(float(interval["lower"]), likelihood_ratio),
                12,
            ),
            "upper": round(
                _transform_probability(float(interval["upper"]), likelihood_ratio),
                12,
            ),
            "method": "visible_task_lr_transformed_beta_equal_tail",
        }
        loo = factor["leave_one_source_out"]
        loo_min = _transform_probability(
            float(loo["probability_min"]), likelihood_ratio
        )
        loo_max = _transform_probability(
            float(loo["probability_max"]), likelihood_ratio
        )
        factor["leave_one_source_out"] = {
            "probability_min": round(loo_min, 12),
            "probability_max": round(loo_max, 12),
            "direction_stable": (loo_min > 0.5 and loo_max > 0.5)
            or (loo_min < 0.5 and loo_max < 0.5),
        }
        factor["probability_true"] = round(conditioned_probability, 12)
        factor["probability_false"] = round(1.0 - conditioned_probability, 12)
        if (
            abs(conditioned_probability - 0.5) < 0.1
            or not factor["leave_one_source_out"]["direction_stable"]
        ):
            factor["informative"] = False
            factor["abstain_reasons"] = [
                *factor["abstain_reasons"],
                *(
                    ["visible_task_posterior_is_neutral"]
                    if abs(conditioned_probability - 0.5) < 0.1
                    else []
                ),
                *(
                    ["visible_task_leave_one_family_out_direction_is_unstable"]
                    if not factor["leave_one_source_out"]["direction_stable"]
                    else []
                ),
            ]
        audit_rows.append(
            {
                "factor_id": factor_id,
                "observation_id": observation["observation_id"],
                "base_probability_true": base_probability,
                "calibration_entry_id": entry_id,
                "signal_present": signal_present,
                "calibration_source_family_count": calibration_statistics["source_family_count"],
                "calibration_leave_one_family_out_brier": calibration_statistics["leave_one_family_out_brier"],
                "likelihood_if_true": round(likelihood_true, 12),
                "likelihood_if_false": round(likelihood_false, 12),
                "likelihood_ratio": round(likelihood_ratio, 12),
                "posterior_probability_true": round(conditioned_probability, 12),
                "evidence_path": observation["evidence_path"],
                "evidence_sha256": observation["evidence_sha256"],
            }
        )
    posterior["informative_factor_count"] = sum(bool(row["informative"]) for row in posterior["factors"])
    posterior["prior_readiness"] = "ready" if posterior["informative_factor_count"] else "abstain"
    # Probability is deliberately excluded from factor_text_sha256 by the existing contract.
    prior_errors = validate_reference_class_predictive_prior(posterior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    audit: dict[str, Any] = {
        "contract_version": V15_POSTERIOR_AUDIT_CONTRACT,
        "task_id": observations["task_id"],
        "base_prior_sha256": canonical_sha256(base_prior),
        "visible_observations_sha256": canonical_sha256(observations),
        "likelihood_calibration_sha256": canonical_sha256(calibration),
        "posterior_sha256": canonical_sha256(posterior),
        "update_rule": "posterior_odds=reference_class_odds*visible_task_likelihood_ratio",
        "factor_count": len(audit_rows),
        "factors": audit_rows,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "outcome_blind": True,
        "agent_visibility": "posterior_factor_card_without_likelihood_model",
    }
    return posterior, audit


POSTERIOR_AUDIT_FACTOR_FIELDS = {
    "factor_id", "observation_id", "base_probability_true", "calibration_entry_id", "signal_present",
    "calibration_source_family_count", "calibration_leave_one_family_out_brier",
    "likelihood_if_true", "likelihood_if_false", "likelihood_ratio",
    "posterior_probability_true", "evidence_path", "evidence_sha256",
}


def validate_v15_posterior_audit(
    payload: object, *, posterior: dict[str, Any] | None = None
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_POSTERIOR_AUDIT_CONTRACT:
        return ["invalid V15 posterior audit contract"]
    required = {
        "contract_version", "task_id", "base_prior_sha256", "visible_observations_sha256",
        "likelihood_calibration_sha256", "posterior_sha256", "update_rule", "factor_count",
        "factors", "prior_timing", "proposal_space", "outcome_blind", "agent_visibility",
    }
    errors: list[str] = []
    if set(payload) != required:
        errors.append("V15 posterior audit fields do not match")
    for field in ("base_prior_sha256", "visible_observations_sha256", "likelihood_calibration_sha256", "posterior_sha256"):
        if not _sha256(payload.get(field)):
            errors.append(f"V15 posterior audit {field} is invalid")
    if (
        payload.get("update_rule") != "posterior_odds=reference_class_odds*visible_task_likelihood_ratio"
        or payload.get("prior_timing") != "task_start_frozen"
        or payload.get("proposal_space") != "open"
        or payload.get("outcome_blind") is not True
        or payload.get("agent_visibility") != "posterior_factor_card_without_likelihood_model"
    ):
        errors.append("V15 posterior audit invariants are invalid")
    rows = payload.get("factors")
    if not isinstance(rows, list) or payload.get("factor_count") != len(rows):
        errors.append("V15 posterior audit factor count is invalid")
        rows = []
    ids: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != POSTERIOR_AUDIT_FACTOR_FIELDS:
            errors.append("V15 posterior audit factor fields do not match")
            continue
        ids.append(str(row.get("factor_id") or ""))
        if (
            not _text(row.get("factor_id"))
            or not _text(row.get("observation_id"))
            or not _text(row.get("calibration_entry_id"))
            or type(row.get("signal_present")) is not bool
            or type(row.get("calibration_source_family_count")) is not int
            or int(row["calibration_source_family_count"]) < 5
            or not _number(row.get("calibration_leave_one_family_out_brier"))
            or float(row["calibration_leave_one_family_out_brier"]) >= 0.25
        ):
            errors.append("V15 posterior audit factor calibration is invalid")
        likelihood_true = row.get("likelihood_if_true")
        likelihood_false = row.get("likelihood_if_false")
        likelihood_ratio = row.get("likelihood_ratio")
        if (
            not _number(likelihood_true)
            or not _number(likelihood_false)
            or not _number(likelihood_ratio)
            or not 0.0 < float(likelihood_true) < 1.0
            or not 0.0 < float(likelihood_false) < 1.0
            or not math.isclose(float(likelihood_ratio), float(likelihood_true) / float(likelihood_false), abs_tol=1e-10)
        ):
            errors.append("V15 posterior audit likelihood ratio is invalid")
        if not _safe_relative(row.get("evidence_path")) or not _sha256(row.get("evidence_sha256")):
            errors.append("V15 posterior audit evidence binding is invalid")
    if len(ids) != len(set(ids)):
        errors.append("V15 posterior audit factor IDs must be unique")
    if posterior is not None:
        prior_errors = validate_reference_class_predictive_prior(posterior)
        errors.extend(prior_errors)
        if payload.get("task_id") != posterior.get("task_id"):
            errors.append("V15 posterior audit task mismatch")
        if payload.get("posterior_sha256") != canonical_sha256(posterior):
            errors.append("V15 posterior audit posterior hash mismatch")
        posterior_by_id = {str(row["factor_id"]): row for row in posterior.get("factors", [])}
        for row in rows:
            if isinstance(row, dict) and str(row.get("factor_id")) in posterior_by_id:
                expected_probability = posterior_by_id[str(row["factor_id"])]["probability_true"]
                if not _number(row.get("posterior_probability_true")) or not math.isclose(float(row["posterior_probability_true"]), float(expected_probability), abs_tol=1e-10):
                    errors.append("V15 posterior audit factor probability mismatch")
            elif isinstance(row, dict):
                errors.append("V15 posterior audit references an unknown factor")
    return errors


BRIDGE_ROOT_FIELDS = {
    "contract_version",
    "task_id",
    "posterior_sha256",
    "proposal_space",
    "candidate_set_defined",
    "factor_count",
    "factors",
}
BRIDGE_FACTOR_FIELDS = {
    "factor_id",
    "utility_if_true",
    "utility_if_false",
    "discriminating_observation",
}


def build_v15_utility_bridge(
    posterior: dict[str, Any], utility_rows: list[dict[str, Any]]
) -> dict[str, object]:
    if validate_reference_class_predictive_prior(posterior):
        raise ValueError("utility bridge requires a valid predictive prior")
    by_id = {str(row.get("factor_id") or ""): row for row in utility_rows if isinstance(row, dict)}
    expected = {str(row["factor_id"]) for row in posterior["factors"] if row["informative"]}
    if set(by_id) != expected:
        raise ValueError("utility bridge must cover every informative factor")
    factors: list[dict[str, str]] = []
    for factor_id in sorted(expected):
        row = by_id[factor_id]
        values = {field: row.get(field) for field in ("utility_if_true", "utility_if_false", "discriminating_observation")}
        if not all(_text(value) for value in values.values()):
            raise ValueError(f"utility bridge text is incomplete: {factor_id}")
        if any(contains_route_directive(str(value)) for value in values.values()):
            raise ValueError(f"utility bridge contains a route directive: {factor_id}")
        if str(values["utility_if_true"]).casefold() == str(values["utility_if_false"]).casefold():
            raise ValueError(f"utility bridge states do not separate utility: {factor_id}")
        factors.append({"factor_id": factor_id, **{key: str(value).strip() for key, value in values.items()}})
    result: dict[str, object] = {
        "contract_version": V15_DECISION_BRIDGE_CONTRACT,
        "task_id": posterior["task_id"],
        "posterior_sha256": canonical_sha256(posterior),
        "proposal_space": "open",
        "candidate_set_defined": False,
        "factor_count": len(factors),
        "factors": factors,
    }
    return result


def validate_v15_utility_bridge(payload: object, *, posterior: dict[str, Any] | None = None) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_DECISION_BRIDGE_CONTRACT:
        return ["invalid V15 utility bridge contract"]
    errors: list[str] = []
    if set(payload) != BRIDGE_ROOT_FIELDS:
        errors.append("V15 utility bridge fields do not match")
    if not _text(payload.get("task_id")) or not _sha256(payload.get("posterior_sha256")):
        errors.append("V15 utility bridge identity is invalid")
    if payload.get("proposal_space") != "open" or payload.get("candidate_set_defined") is not False:
        errors.append("V15 utility bridge must preserve the open proposal space")
    rows = payload.get("factors")
    if not isinstance(rows, list) or not rows or payload.get("factor_count") != len(rows):
        errors.append("V15 utility bridge factors are invalid")
        rows = []
    ids: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != BRIDGE_FACTOR_FIELDS:
            errors.append("V15 utility bridge factor fields do not match")
            continue
        factor_id = str(row.get("factor_id") or "")
        ids.append(factor_id)
        values = [row.get(field) for field in ("utility_if_true", "utility_if_false", "discriminating_observation")]
        if not factor_id or not all(_text(value) for value in values):
            errors.append(f"V15 utility bridge factor is incomplete: {factor_id}")
        if any(contains_route_directive(str(value)) for value in values):
            errors.append(f"V15 utility bridge factor contains route language: {factor_id}")
    if len(ids) != len(set(ids)):
        errors.append("V15 utility bridge factor IDs must be unique")
    if posterior is not None:
        prior_errors = validate_reference_class_predictive_prior(posterior)
        errors.extend(prior_errors)
        expected = {str(row["factor_id"]) for row in posterior["factors"] if row["informative"]}
        if payload.get("task_id") != posterior.get("task_id"):
            errors.append("V15 utility bridge task mismatch")
        if payload.get("posterior_sha256") != canonical_sha256(posterior):
            errors.append("V15 utility bridge posterior hash mismatch")
        if set(ids) != expected:
            errors.append("V15 utility bridge factor IDs do not match posterior")
    return errors


def build_benchmark_admission(
    *,
    task_id: str,
    benchmark_id: str,
    source_url: str,
    metric_key: str,
    task_root: Path,
    visible_files: list[str],
    outcome_files: list[str],
    scope_schema: dict[str, object],
    observed_source_family_count: int,
    planned_rounds: int,
    public_validation_defined: bool,
    independent_validation_defined: bool,
    metric_non_degenerate: bool,
    metric_resolution: float,
    validation_sample_count: int,
    train_validation_feature_overlap: float,
    estimated_round_seconds: int,
    native_headroom: float,
) -> dict[str, object]:
    scope_errors = validate_scope_schema(scope_schema)
    if scope_errors:
        raise ValueError("; ".join(scope_errors))
    root = task_root.expanduser().resolve()
    reasons = _benchmark_reason_codes(
        task_id=task_id,
        benchmark_id=benchmark_id,
        source_url=source_url,
        metric_key=metric_key,
        visible_files=visible_files,
        outcome_files=outcome_files,
        root=root,
        observed_source_family_count=observed_source_family_count,
        planned_rounds=planned_rounds,
        public_validation_defined=public_validation_defined,
        independent_validation_defined=independent_validation_defined,
        metric_non_degenerate=metric_non_degenerate,
        metric_resolution=metric_resolution,
        validation_sample_count=validation_sample_count,
        train_validation_feature_overlap=train_validation_feature_overlap,
        estimated_round_seconds=estimated_round_seconds,
        native_headroom=native_headroom,
    )
    visible_file_sha256 = {
        path_text: (
            hashlib.sha256((root / Path(path_text)).read_bytes()).hexdigest()
            if _safe_relative(path_text) and (root / Path(path_text)).is_file()
            else None
        )
        for path_text in visible_files
    }
    return {
        "contract_version": V15_BENCHMARK_ADMISSION_CONTRACT,
        "task_id": task_id,
        "benchmark_id": benchmark_id,
        "source_url": source_url,
        "metric_key": metric_key,
        "visible_files": list(visible_files),
        "visible_file_sha256": visible_file_sha256,
        "outcome_files": list(outcome_files),
        "scope_schema_sha256": canonical_sha256(scope_schema),
        "observed_source_family_count": observed_source_family_count,
        "minimum_source_family_count": 5,
        "planned_rounds": planned_rounds,
        "public_validation_defined": public_validation_defined,
        "independent_validation_defined": independent_validation_defined,
        "metric_non_degenerate": metric_non_degenerate,
        "metric_resolution": metric_resolution,
        "minimum_validation_sample_count": 20,
        "validation_sample_count": validation_sample_count,
        "maximum_train_validation_feature_overlap": 0.95,
        "train_validation_feature_overlap": train_validation_feature_overlap,
        "maximum_round_seconds": 900,
        "estimated_round_seconds": estimated_round_seconds,
        "minimum_native_headroom": 0.01,
        "native_headroom": native_headroom,
        "outcome_blind": True,
        "status": "admitted" if not reasons else "rejected",
        "reason_codes": reasons,
    }


def _benchmark_reason_codes(
    *,
    task_id: object,
    benchmark_id: object,
    source_url: object,
    metric_key: object,
    visible_files: object,
    outcome_files: object,
    root: Path | None,
    observed_source_family_count: object,
    planned_rounds: object,
    public_validation_defined: object,
    independent_validation_defined: object,
    metric_non_degenerate: object,
    metric_resolution: object,
    validation_sample_count: object,
    train_validation_feature_overlap: object,
    estimated_round_seconds: object,
    native_headroom: object,
) -> list[str]:
    reasons: list[str] = []
    if not all(_text(value) for value in (task_id, benchmark_id, source_url, metric_key)):
        reasons.append("benchmark_identity_incomplete")
    if (
        not isinstance(visible_files, list)
        or not all(isinstance(value, str) for value in visible_files)
        or not visible_files
        or len(visible_files) != len(set(visible_files))
    ):
        reasons.append("no_public_visible_files")
    if public_validation_defined is not True:
        reasons.append("public_validation_is_undefined")
    if type(planned_rounds) is not int or planned_rounds < 3:
        reasons.append("benchmark_does_not_support_three_rounds")
    if type(observed_source_family_count) is not int or observed_source_family_count < 5:
        reasons.append("insufficient_independent_source_families")
    if independent_validation_defined is not True:
        reasons.append("independent_validation_is_undefined")
    if metric_non_degenerate is not True:
        reasons.append("metric_is_degenerate")
    if not _number(metric_resolution) or not 0.0 < float(metric_resolution) <= 1.0:
        reasons.append("metric_resolution_is_invalid")
    if type(validation_sample_count) is not int or validation_sample_count < 20:
        reasons.append("validation_sample_count_is_insufficient")
    if not _number(train_validation_feature_overlap) or not 0.0 <= float(train_validation_feature_overlap) < 0.95:
        reasons.append("train_validation_feature_overlap_is_too_high")
    if type(estimated_round_seconds) is not int or not 0 < estimated_round_seconds <= 900:
        reasons.append("round_runtime_exceeds_budget")
    if not _number(native_headroom) or float(native_headroom) < 0.01:
        reasons.append("native_headroom_is_insufficient")
    visible_set = set(visible_files) if isinstance(visible_files, list) else set()
    for path_text in visible_set:
        if not _safe_relative(path_text) or root is None or not (root / Path(path_text)).resolve().is_relative_to(root) or not (root / Path(path_text)).is_file():
            reasons.append(f"missing_visible_file:{path_text}")
        if any(term in path_text.casefold() for term in ("hidden", "test_label", "target_y")):
            reasons.append(f"outcome_like_visible_file:{path_text}")
    if not isinstance(outcome_files, list) or not all(isinstance(value, str) for value in outcome_files):
        reasons.append("outcome_file_declaration_is_invalid")
        outcome_files = []
    for path_text in outcome_files:
        if path_text in visible_set:
            reasons.append(f"visible_outcome_overlap:{path_text}")
    return sorted(set(reasons))


def validate_benchmark_admission(payload: object, *, task_root: Path) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_BENCHMARK_ADMISSION_CONTRACT:
        return ["invalid benchmark admission contract"]
    required = {
        "contract_version", "task_id", "benchmark_id", "source_url", "metric_key",
        "visible_files", "visible_file_sha256", "outcome_files", "scope_schema_sha256", "observed_source_family_count",
        "minimum_source_family_count", "planned_rounds", "public_validation_defined",
        "independent_validation_defined", "metric_non_degenerate", "metric_resolution",
        "minimum_validation_sample_count", "validation_sample_count",
        "maximum_train_validation_feature_overlap", "train_validation_feature_overlap",
        "maximum_round_seconds", "estimated_round_seconds", "minimum_native_headroom",
        "native_headroom", "outcome_blind",
        "status", "reason_codes",
    }
    errors: list[str] = []
    if set(payload) != required:
        errors.append("benchmark admission fields do not match")
    for field in ("task_id", "benchmark_id", "source_url", "metric_key"):
        if not _text(payload.get(field)):
            errors.append(f"benchmark admission {field} is invalid")
    if not _sha256(payload.get("scope_schema_sha256")):
        errors.append("benchmark admission scope schema hash is invalid")
    root = task_root.expanduser().resolve()
    visible_files = payload.get("visible_files")
    expected_hashes: dict[str, str | None] = {}
    if isinstance(visible_files, list) and all(isinstance(value, str) for value in visible_files):
        for path_text in visible_files:
            path = root / Path(path_text)
            expected_hashes[path_text] = (
                hashlib.sha256(path.read_bytes()).hexdigest()
                if _safe_relative(path_text)
                and path.resolve().is_relative_to(root)
                and path.is_file()
                else None
            )
    if payload.get("visible_file_sha256") != expected_hashes:
        errors.append("benchmark admission visible file hashes do not match the task root")
    if (
        payload.get("minimum_source_family_count") != 5
        or payload.get("minimum_validation_sample_count") != 20
        or payload.get("maximum_train_validation_feature_overlap") != 0.95
        or payload.get("maximum_round_seconds") != 900
        or payload.get("minimum_native_headroom") != 0.01
        or payload.get("outcome_blind") is not True
    ):
        errors.append("benchmark admission invariants are invalid")
    if payload.get("status") not in {"admitted", "rejected"} or not isinstance(payload.get("reason_codes"), list):
        errors.append("benchmark admission status is invalid")
        return errors
    expected_reasons = _benchmark_reason_codes(
        task_id=payload.get("task_id"),
        benchmark_id=payload.get("benchmark_id"),
        source_url=payload.get("source_url"),
        metric_key=payload.get("metric_key"),
        visible_files=payload.get("visible_files"),
        outcome_files=payload.get("outcome_files"),
        root=root,
        observed_source_family_count=payload.get("observed_source_family_count"),
        planned_rounds=payload.get("planned_rounds"),
        public_validation_defined=payload.get("public_validation_defined"),
        independent_validation_defined=payload.get("independent_validation_defined"),
        metric_non_degenerate=payload.get("metric_non_degenerate"),
        metric_resolution=payload.get("metric_resolution"),
        validation_sample_count=payload.get("validation_sample_count"),
        train_validation_feature_overlap=payload.get("train_validation_feature_overlap"),
        estimated_round_seconds=payload.get("estimated_round_seconds"),
        native_headroom=payload.get("native_headroom"),
    )
    if payload.get("reason_codes") != expected_reasons:
        errors.append("benchmark admission reason codes are not reproducible")
    if payload.get("status") != ("admitted" if not expected_reasons else "rejected"):
        errors.append("benchmark admission status is not reproducible")
    return errors
