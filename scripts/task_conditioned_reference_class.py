#!/usr/bin/env python3
"""Apply frozen exact C0 matching and V13 admission to a reference-class prior."""

from __future__ import annotations

import copy
from typing import Any

from scripts.reference_class_predictive_prior import (
    ALPHA_PRIOR,
    BETA_PRIOR,
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


CONTRACT = "egab.task_conditioned_reference_class.v1"
MATCHING_METHOD = "exact_equality_on_all_frozen_c0_fields"
UNIFORM_BINARY_BRIER = 0.25

AUDIT_FIELDS = {
    "contract_version",
    "task_id",
    "status",
    "prior_timing",
    "proposal_space",
    "matching_method",
    "required_context_fields",
    "target_context",
    "target_context_sha256",
    "input_reference_cases_sha256",
    "matched_reference_cases_sha256",
    "admitted_predictive_prior_sha256",
    "case_count",
    "matched_case_count",
    "case_matches",
    "factor_count",
    "admitted_factor_count",
    "factor_admission",
    "target_context_public_only",
    "matching_rule_frozen_before_target_outcomes",
    "target_outcomes_seen",
    "treatment_outcomes_seen",
}
CASE_MATCH_FIELDS = {
    "case_id",
    "source_id",
    "evidence_id",
    "context",
    "mismatch_fields",
    "context_match",
}
FACTOR_ADMISSION_FIELDS = {
    "factor_id",
    "matched_labeled_case_count",
    "leave_one_source_out_brier",
    "uniform_brier",
    "calibration_beats_uniform",
    "predictive_separation",
    "compiler_informative",
    "status",
    "abstain_reasons",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


def _context_value(value: object) -> bool:
    return (
        not isinstance(value, (dict, list, tuple, set))
        and value is not None
        and not (isinstance(value, str) and not value.strip())
    )


def _unique_cases(reference_cases: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cases: dict[str, dict[str, Any]] = {}
    for factor in reference_cases["factors"]:
        for case in factor["cases"]:
            case_id = str(case["case_id"])
            identity = {
                "case_id": case_id,
                "source_id": str(case["source_id"]),
                "evidence_id": str(case["evidence_id"]),
            }
            if case_id in cases and cases[case_id] != identity:
                raise ValueError(f"reference case identity conflict: {case_id}")
            cases[case_id] = identity
    return cases


def _loo_brier(
    cases: list[dict[str, Any]],
    case_source_groups: dict[str, str] | None = None,
) -> float:
    if not cases:
        return UNIFORM_BINARY_BRIER
    errors: list[float] = []
    group_for = {
        str(case["case_id"]): (
            case_source_groups[str(case["case_id"])]
            if case_source_groups is not None
            else str(case.get("source_cluster_id") or case["source_id"])
        )
        for case in cases
    }
    outcomes_by_group: dict[str, str] = {}
    for case in cases:
        source_group = group_for[str(case["case_id"])]
        state = str(case["state"])
        previous = outcomes_by_group.get(source_group)
        if previous is not None and previous != state:
            raise ValueError(
                "one source group cannot support conflicting reference states"
            )
        outcomes_by_group[source_group] = state
    for source_group in sorted(outcomes_by_group):
        retained = [
            state
            for group, state in outcomes_by_group.items()
            if group != source_group
        ]
        retained_true = sum(state == "true" for state in retained)
        retained_false = sum(state == "false" for state in retained)
        probability = (ALPHA_PRIOR + retained_true) / (
            ALPHA_PRIOR + BETA_PRIOR + retained_true + retained_false
        )
        truth = 1.0 if outcomes_by_group[source_group] == "true" else 0.0
        errors.append((probability - truth) ** 2)
    return sum(errors) / len(errors)


def validate_task_conditioning_audit(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != CONTRACT:
        return ["invalid task-conditioned reference-class contract"]
    errors: list[str] = []
    if set(payload) != AUDIT_FIELDS:
        errors.append("task-conditioned reference-class fields do not match")
    if not _text(payload.get("task_id")):
        errors.append("task-conditioned task ID must be non-empty")
    if payload.get("status") not in {"admitted", "abstain"}:
        errors.append("task-conditioned status is invalid")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("task-conditioned prior timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("task-conditioned proposal space must remain open")
    if payload.get("matching_method") != MATCHING_METHOD:
        errors.append("task-conditioned matching method mismatch")
    fields = payload.get("required_context_fields")
    if (
        not isinstance(fields, list)
        or not fields
        or not all(_text(field) for field in fields)
        or len(fields) != len(set(fields))
    ):
        errors.append("task-conditioned required context fields are invalid")
    context = payload.get("target_context")
    if not isinstance(context, dict) or not context:
        errors.append("task-conditioned target context must be non-empty")
    for field in (
        "target_context_sha256",
        "input_reference_cases_sha256",
        "matched_reference_cases_sha256",
        "admitted_predictive_prior_sha256",
    ):
        if not _sha256(payload.get(field)):
            errors.append(f"task-conditioned {field} must be sha256")
    case_matches = payload.get("case_matches")
    if not isinstance(case_matches, list):
        errors.append("task-conditioned case matches must be a list")
        case_matches = []
    if payload.get("case_count") != len(case_matches):
        errors.append("task-conditioned case count mismatch")
    matched_count = 0
    for row in case_matches:
        if not isinstance(row, dict) or set(row) != CASE_MATCH_FIELDS:
            errors.append("task-conditioned case match fields mismatch")
            continue
        if not isinstance(row.get("context_match"), bool):
            errors.append("task-conditioned case match flag must be boolean")
        else:
            matched_count += int(row["context_match"])
        if not isinstance(row.get("mismatch_fields"), list):
            errors.append("task-conditioned mismatch fields must be a list")
    if payload.get("matched_case_count") != matched_count:
        errors.append("task-conditioned matched case count mismatch")
    factors = payload.get("factor_admission")
    if not isinstance(factors, list) or not factors:
        errors.append("task-conditioned factor admission must be non-empty")
        factors = []
    if payload.get("factor_count") != len(factors):
        errors.append("task-conditioned factor count mismatch")
    admitted_count = 0
    for row in factors:
        if not isinstance(row, dict) or set(row) != FACTOR_ADMISSION_FIELDS:
            errors.append("task-conditioned factor admission fields mismatch")
            continue
        if row.get("status") not in {"admitted", "abstain"}:
            errors.append("task-conditioned factor status is invalid")
        else:
            admitted_count += int(row["status"] == "admitted")
        if not isinstance(row.get("calibration_beats_uniform"), bool):
            errors.append("task-conditioned calibration flag must be boolean")
        if not isinstance(row.get("predictive_separation"), bool):
            errors.append("task-conditioned predictive-separation flag must be boolean")
        if not isinstance(row.get("abstain_reasons"), list):
            errors.append("task-conditioned abstain reasons must be a list")
    if payload.get("admitted_factor_count") != admitted_count:
        errors.append("task-conditioned admitted factor count mismatch")
    expected_status = "admitted" if admitted_count else "abstain"
    if payload.get("status") != expected_status:
        errors.append("task-conditioned overall status mismatch")
    if payload.get("target_context_public_only") is not True:
        errors.append("task-conditioned context must be public-only")
    if payload.get("matching_rule_frozen_before_target_outcomes") is not True:
        errors.append("task-conditioned matching rule must be prospectively frozen")
    if payload.get("target_outcomes_seen") is not False:
        errors.append("task-conditioned matching must precede target outcomes")
    if payload.get("treatment_outcomes_seen") is not False:
        errors.append("task-conditioned matching must precede treatment outcomes")
    return errors


def compile_task_conditioned_prior(
    reference_cases: dict[str, Any],
    *,
    case_contexts: dict[str, dict[str, object]],
    required_context_fields: list[str],
    factor_scope_context_fields: dict[str, list[str]] | None = None,
    case_source_groups: dict[str, str] | None = None,
    target_context_public_only: bool,
    matching_rule_frozen_before_target_outcomes: bool,
    target_outcomes_seen: bool,
    treatment_outcomes_seen: bool,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Return matched cases, admitted prior, and a treatment-blind audit."""
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        raise ValueError("; ".join(errors))
    if target_context_public_only is not True:
        raise ValueError("target context must be public-only")
    if matching_rule_frozen_before_target_outcomes is not True:
        raise ValueError("matching rule must be frozen before target outcomes")
    if target_outcomes_seen is not False or treatment_outcomes_seen is not False:
        raise ValueError("task conditioning must precede all target outcomes")
    if (
        not required_context_fields
        or len(required_context_fields) != len(set(required_context_fields))
        or not all(_text(field) for field in required_context_fields)
    ):
        raise ValueError("required context fields must be unique non-empty strings")

    target_context = reference_cases["target_context"]
    for field in required_context_fields:
        if field not in target_context or not _context_value(target_context[field]):
            raise ValueError(f"target context field is missing or invalid: {field}")
    unique_cases = _unique_cases(reference_cases)
    if set(case_contexts) != set(unique_cases):
        raise ValueError("case contexts must cover each reference case exactly once")
    if case_source_groups is not None:
        if set(case_source_groups) != set(unique_cases) or not all(
            _text(group) for group in case_source_groups.values()
        ):
            raise ValueError(
                "case source groups must cover each reference case exactly once"
            )

    factor_ids = {str(row["factor_id"]) for row in reference_cases["factors"]}
    if factor_scope_context_fields is not None:
        if set(factor_scope_context_fields) != factor_ids:
            raise ValueError("factor scope fields must cover each factor exactly once")
        for factor_id, fields in factor_scope_context_fields.items():
            if (
                not isinstance(fields, list)
                or not fields
                or len(fields) != len(set(fields))
                or not all(_text(field) for field in fields)
            ):
                raise ValueError(
                    f"factor scope fields must be unique non-empty strings: {factor_id}"
                )
            for field in fields:
                if field not in target_context or not _context_value(
                    target_context[field]
                ):
                    raise ValueError(
                        f"target factor scope field is missing or invalid: {factor_id}/{field}"
                    )
                for case_id, context in case_contexts.items():
                    if field not in context or not _context_value(context[field]):
                        raise ValueError(
                            "case factor scope field is missing or invalid: "
                            f"{factor_id}/{case_id}/{field}"
                        )

    case_matches: list[dict[str, object]] = []
    matches: dict[str, bool] = {}
    for case_id in sorted(unique_cases):
        context = case_contexts[case_id]
        if not isinstance(context, dict):
            raise ValueError(f"case context must be an object: {case_id}")
        for field in required_context_fields:
            if field not in context or not _context_value(context[field]):
                raise ValueError(f"case context field is missing or invalid: {case_id}/{field}")
        mismatches = [
            field
            for field in required_context_fields
            if context[field] != target_context[field]
        ]
        matches[case_id] = not mismatches
        case_matches.append(
            {
                **unique_cases[case_id],
                "context": copy.deepcopy(context),
                "mismatch_fields": mismatches,
                "context_match": not mismatches,
            }
        )

    matched_reference = copy.deepcopy(reference_cases)
    for factor in matched_reference["factors"]:
        for case in factor["cases"]:
            case["context_match"] = matches[str(case["case_id"])]
    matched_errors = validate_reference_class_cases(matched_reference)
    if matched_errors:
        raise ValueError("; ".join(matched_errors))

    compiled = compile_reference_class_predictive_prior(matched_reference)
    admitted = copy.deepcopy(compiled)
    factor_rows: list[dict[str, object]] = []
    for reference_factor, compiled_factor, admitted_factor in zip(
        matched_reference["factors"],
        compiled["factors"],
        admitted["factors"],
        strict=True,
    ):
        labeled = [
            case
            for case in reference_factor["cases"]
            if case["context_match"]
            and case["explicit_support"]
            and case["state"] in {"true", "false"}
        ]
        loo_brier = _loo_brier(labeled, case_source_groups)
        calibration_beats_uniform = bool(labeled) and (
            loo_brier < UNIFORM_BINARY_BRIER
        )
        predictive_separation = (
            str(reference_factor["observable_if_true"]).strip().casefold()
            != str(reference_factor["observable_if_false"]).strip().casefold()
        )
        reasons = list(compiled_factor["abstain_reasons"])
        if factor_scope_context_fields is not None:
            uncovered_scope = sorted(
                set(factor_scope_context_fields[str(reference_factor["factor_id"])])
                - set(required_context_fields)
            )
            if uncovered_scope:
                reasons.append(
                    "factor_scope_not_covered_by_c0:"
                    + ",".join(uncovered_scope)
                )
        if not calibration_beats_uniform:
            reasons.append("reference_only_loo_brier_does_not_beat_uniform")
        if not predictive_separation:
            reasons.append("true_false_predictions_are_not_separated")
        reasons = list(dict.fromkeys(reasons))
        status = "admitted" if not reasons else "abstain"
        admitted_factor["informative"] = status == "admitted"
        admitted_factor["abstain_reasons"] = reasons
        factor_rows.append(
            {
                "factor_id": str(reference_factor["factor_id"]),
                "matched_labeled_case_count": len(labeled),
                "leave_one_source_out_brier": round(loo_brier, 12),
                "uniform_brier": UNIFORM_BINARY_BRIER,
                "calibration_beats_uniform": calibration_beats_uniform,
                "predictive_separation": predictive_separation,
                "compiler_informative": bool(compiled_factor["informative"]),
                "status": status,
                "abstain_reasons": reasons,
            }
        )
    admitted_count = sum(row["status"] == "admitted" for row in factor_rows)
    admitted["informative_factor_count"] = admitted_count
    admitted["prior_readiness"] = "ready" if admitted_count else "abstain"
    admitted_errors = validate_reference_class_predictive_prior(admitted)
    if admitted_errors:
        raise ValueError("; ".join(admitted_errors))

    audit: dict[str, object] = {
        "contract_version": CONTRACT,
        "task_id": str(reference_cases["task_id"]),
        "status": "admitted" if admitted_count else "abstain",
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "matching_method": MATCHING_METHOD,
        "required_context_fields": list(required_context_fields),
        "target_context": copy.deepcopy(target_context),
        "target_context_sha256": canonical_sha256(target_context),
        "input_reference_cases_sha256": canonical_sha256(reference_cases),
        "matched_reference_cases_sha256": canonical_sha256(matched_reference),
        "admitted_predictive_prior_sha256": canonical_sha256(admitted),
        "case_count": len(case_matches),
        "matched_case_count": sum(row["context_match"] for row in case_matches),
        "case_matches": case_matches,
        "factor_count": len(factor_rows),
        "admitted_factor_count": admitted_count,
        "factor_admission": factor_rows,
        "target_context_public_only": True,
        "matching_rule_frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }
    audit_errors = validate_task_conditioning_audit(audit)
    if audit_errors:
        raise ValueError("; ".join(audit_errors))
    return matched_reference, admitted, audit
