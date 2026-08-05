#!/usr/bin/env python3
"""Small, paper-facing EGAB contracts for task-start scientific priors."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.latent_scientific_prior import contains_route_directive
from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.local_evidence_store import (
    EVIDENCE_QUERY_CONTRACT,
    EVIDENCE_RESULTS_CONTRACT,
    query_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.literature_calibrated_prior import (
    build_prior_admission,
    project_grounded_property,
    validate_literature_passage_files,
)
from scripts.source_bundle_binding import freeze_source_bundle
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


LITE_PRIOR_CARD_CONTRACT = "egab.predictive_prior_card.lite.v2"
LITE_ARM_CONTRACT = "egab.predictive_prior_arm.lite.v1"
LITE_CALIBRATION_REPORT_CONTRACT = "egab.prior_calibration_report.v1"
LITE_DIRECT_PROMPT_PROFILE = "egab_lite_open_property_prior"
LITE_STATE_PROMPT_PROFILE = "egab_lite_prior_predictive_state"
LITE_PRIOR_DELIVERY_MODES = {"direct_probability", "sampled_state"}
LITE_ARMS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
)
LITE_MAIN_ARMS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "LITERATURE_PRIOR",
)
LITE_PRIOR_MODES = {
    "UNIFORM_PRIOR": "uniform",
    "LITERATURE_PRIOR": "literature",
}
LITE_PROBABILITY_MODES = {"uniform", "literature"}
LITE_INITIAL_EVIDENCE_SOURCE_LIMIT = 5
LITE_CARD_FIELDS = {
    "contract_version",
    "task_id",
    "prior_timing",
    "proposal_space",
    "factor_semantics",
    "property_count",
    "property_text_sha256",
    "properties",
}
LITE_PROPERTY_FIELDS = {
    "property_id",
    "property",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
    "source_refs",
    "probability_true",
    "probability_false",
}
ALGORITHM_ROUTE = re.compile(
    r"\b(?:extra\s*trees|extratrees|logistic\s+regression|linear\s+regression|"
    r"ridge|lasso|elastic\s*net|random\s+forest|decision\s+tree|"
    r"gradient\s+boost(?:ing)?|xgboost|lightgbm|catboost|support\s+vector|"
    r"svm|k[- ]?nearest|knn|gaussian\s+process|neural\s+network|"
    r"transformer|resnet|cnn|rnn|lstm|optimizer|architecture)\b",
    re.IGNORECASE,
)
LITE_ARM_FIELDS = {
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
    "property_text_sha256",
    "compiled_prior_sha256",
    "reference_cases_sha256",
    "calibration_report_sha256",
    "controller_reference_case_count",
    "controller_source_cluster_count",
    "evidence_store_sha256",
    "evidence_store_file_count",
    "evidence_store_bytes",
    "full_evidence_store",
    "control_role",
    "intervention_components",
    "agent_evidence_bytes",
    "agent_prior_bytes",
    "independent_model_calls",
    "paired_model_seeds",
    "common_random_numbers",
    "files",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _probability(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= float(value) <= 1.0
    )


def _non_negative_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) >= 0.0
    )


def _property_text_projection(properties: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            key: copy.deepcopy(value)
            for key, value in row.items()
            if key not in {"probability_true", "probability_false"}
        }
        for row in properties
    ]


def _cluster_outcomes_by_factor(
    reference_cases: dict[str, Any],
) -> dict[str, dict[str, int]]:
    outcomes: dict[str, dict[str, int]] = {}
    for factor in reference_cases["factors"]:
        factor_outcomes: dict[str, int] = {}
        for case in factor["cases"]:
            if not (
                case["context_match"]
                and case["explicit_support"]
                and case["state"] in {"true", "false"}
            ):
                continue
            cluster_id = case.get("source_cluster_id")
            if not _text(cluster_id):
                raise ValueError(
                    "EGAB-Lite requires source_cluster_id on every counted reference case"
                )
            outcome = int(case["state"] == "true")
            previous = factor_outcomes.get(str(cluster_id))
            if previous is not None and previous != outcome:
                raise ValueError("one source cluster cannot support conflicting states")
            factor_outcomes[str(cluster_id)] = outcome
        outcomes[str(factor["factor_id"])] = factor_outcomes
    return outcomes


def build_lite_predictive_prior_card(
    compiled_prior: dict[str, Any],
    reference_cases: dict[str, Any],
    *,
    probability_mode: str,
    literature_grounding: dict[str, Any] | None = None,
    prior_admission: dict[str, Any] | None = None,
) -> dict[str, object]:
    """Project a controller prior into a property-only agent-visible card."""
    errors = [
        *validate_reference_class_predictive_prior(compiled_prior),
        *validate_reference_class_cases(reference_cases),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if probability_mode not in LITE_PROBABILITY_MODES:
        raise ValueError(f"unsupported EGAB-Lite probability mode: {probability_mode}")
    if compiled_prior["reference_cases_sha256"] != canonical_sha256(reference_cases):
        raise ValueError("EGAB-Lite compiled prior does not bind the reference cases")
    properties: list[dict[str, object]] = []
    if literature_grounding is not None:
        if prior_admission is None:
            raise ValueError("separated literature grounding requires prior admission")
        if (
            probability_mode == "literature"
            and prior_admission.get("status") != "admitted"
        ):
            raise ValueError("literature-calibrated prior abstained")
        calibration_factor_id = str(literature_grounding["calibration_factor_id"])
        matching = [
            factor
            for factor in compiled_prior["factors"]
            if str(factor["factor_id"]) == calibration_factor_id
        ]
        if len(matching) != 1:
            raise ValueError("literature grounding must identify one calibration factor")
        factor_rows = [matching[0]]
    else:
        factor_rows = compiled_prior["factors"]
    for factor in factor_rows:
        if not factor["informative"]:
            continue
        if factor["factor_type"] != "property":
            raise ValueError("EGAB-Lite admits scientific properties only")
        projected = (
            project_grounded_property(literature_grounding, factor)
            if literature_grounding is not None
            else {
                "property_id": factor["factor_id"],
                "property": factor["question"],
                "state_true": factor["state_true"],
                "state_false": factor["state_false"],
                "observable_if_true": factor["observable_if_true"],
                "observable_if_false": factor["observable_if_false"],
                "scope_conditions": copy.deepcopy(factor["scope_conditions"]),
                "source_refs": [
                    {
                        "source_id": source_ref["source_id"],
                        "evidence_id": source_ref["evidence_id"],
                        "locator": copy.deepcopy(source_ref["locator"]),
                    }
                    for source_ref in factor["source_refs"]
                ],
                "probability_true": factor["probability_true"],
                "probability_false": factor["probability_false"],
            }
        )
        visible_text = [
            projected["property"],
            projected["state_true"],
            projected["state_false"],
            projected["observable_if_true"],
            projected["observable_if_false"],
            *projected["scope_conditions"],
        ]
        if any(contains_route_directive(str(value)) for value in visible_text):
            raise ValueError(
                f"EGAB-Lite property {factor['factor_id']} contains route-directive language"
            )
        if any(ALGORITHM_ROUTE.search(str(value)) for value in visible_text):
            raise ValueError(
                f"EGAB-Lite property {factor['factor_id']} is algorithm-specific"
            )
        if probability_mode == "uniform":
            probability_true = 0.5
            probability_false = 0.5
        else:
            probability_true = projected["probability_true"]
            probability_false = projected["probability_false"]
        projected["probability_true"] = probability_true
        projected["probability_false"] = probability_false
        properties.append(projected)
    if not properties:
        raise ValueError("EGAB-Lite has no informative scientific properties")
    if len(properties) != 1:
        raise ValueError(
            "EGAB-Lite requires exactly one binary scientific property"
        )
    card: dict[str, object] = {
        "contract_version": LITE_PRIOR_CARD_CONTRACT,
        "task_id": (
            literature_grounding["task_id"]
            if literature_grounding is not None
            else compiled_prior["task_id"]
        ),
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "scientific_property_state",
        "property_count": len(properties),
        "property_text_sha256": canonical_sha256(
            _property_text_projection(properties)
        ),
        "properties": properties,
    }
    card_errors = validate_lite_predictive_prior_card(card)
    if card_errors:
        raise ValueError("; ".join(card_errors))
    return card


def validate_lite_predictive_prior_card(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != LITE_PRIOR_CARD_CONTRACT
    ):
        return ["invalid EGAB-Lite predictive prior card contract"]
    errors: list[str] = []
    if set(payload) != LITE_CARD_FIELDS:
        errors.append("EGAB-Lite prior card fields do not match the contract")
    if not _text(payload.get("task_id")):
        errors.append("EGAB-Lite prior card task ID must be non-empty")
    if payload.get("prior_timing") != "task_start_frozen":
        errors.append("EGAB-Lite prior timing is invalid")
    if payload.get("proposal_space") != "open":
        errors.append("EGAB-Lite proposal space must remain open")
    if payload.get("factor_semantics") != "scientific_property_state":
        errors.append("EGAB-Lite factor semantics are invalid")
    properties = payload.get("properties")
    if not isinstance(properties, list) or len(properties) != 1:
        errors.append("EGAB-Lite requires exactly one binary property")
        properties = []
    if payload.get("property_count") != len(properties):
        errors.append("EGAB-Lite property count mismatch")
    property_ids: list[str] = []
    for row in properties:
        if not isinstance(row, dict) or set(row) != LITE_PROPERTY_FIELDS:
            errors.append("EGAB-Lite property fields do not match the contract")
            continue
        if not _text(row.get("property_id")):
            errors.append("EGAB-Lite property ID must be non-empty")
        else:
            property_ids.append(str(row["property_id"]))
        for field in (
            "property",
            "state_true",
            "state_false",
            "observable_if_true",
            "observable_if_false",
        ):
            if not _text(row.get(field)):
                errors.append(f"EGAB-Lite {field} must be non-empty")
        if _text(row.get("state_true")) and row.get("state_true") == row.get(
            "state_false"
        ):
            errors.append("EGAB-Lite property states must be distinguishable")
        if _text(row.get("observable_if_true")) and row.get(
            "observable_if_true"
        ) == row.get("observable_if_false"):
            errors.append("EGAB-Lite property observables must be distinguishable")
        for field in ("scope_conditions",):
            values = row.get(field)
            if (
                not isinstance(values, list)
                or not values
                or not all(_text(value) for value in values)
                or len(values) != len(set(values))
            ):
                errors.append(f"EGAB-Lite {field} must be non-empty unique strings")
        source_refs = row.get("source_refs")
        if not isinstance(source_refs, list) or not source_refs:
            errors.append("EGAB-Lite source_refs must be a non-empty list")
            source_refs = []
        source_keys: list[tuple[str, str]] = []
        for source_ref in source_refs:
            if not isinstance(source_ref, dict) or set(source_ref) != {
                "source_id",
                "evidence_id",
                "locator",
            }:
                errors.append("EGAB-Lite source ref fields do not match the contract")
                continue
            if not _text(source_ref.get("source_id")) or not _text(
                source_ref.get("evidence_id")
            ):
                errors.append("EGAB-Lite source ref identifiers must be non-empty")
            else:
                source_keys.append(
                    (str(source_ref["source_id"]), str(source_ref["evidence_id"]))
                )
            if not isinstance(source_ref.get("locator"), dict) or not source_ref[
                "locator"
            ]:
                errors.append("EGAB-Lite source ref locator must be non-empty")
        if len(source_keys) != len(set(source_keys)):
            errors.append("EGAB-Lite source refs must be unique")
        scope_conditions = row.get("scope_conditions")
        visible_text = [
            row.get("property"),
            row.get("state_true"),
            row.get("state_false"),
            row.get("observable_if_true"),
            row.get("observable_if_false"),
            *(scope_conditions if isinstance(scope_conditions, list) else []),
        ]
        if any(
            _text(value) and contains_route_directive(str(value))
            for value in visible_text
        ):
            errors.append("EGAB-Lite property contains route-directive language")
        if any(
            _text(value) and ALGORITHM_ROUTE.search(str(value))
            for value in visible_text
        ):
            errors.append("EGAB-Lite property must not prescribe an algorithm")
        if not _probability(row.get("probability_true")) or not _probability(
            row.get("probability_false")
        ):
            errors.append("EGAB-Lite probabilities are invalid")
        elif not math.isclose(
            float(row["probability_true"]) + float(row["probability_false"]),
            1.0,
            abs_tol=1e-10,
        ):
            errors.append("EGAB-Lite probabilities must sum to one")
    if len(property_ids) != len(set(property_ids)):
        errors.append("EGAB-Lite property IDs must be unique")
    if properties and payload.get("property_text_sha256") != canonical_sha256(
        _property_text_projection(properties)
    ):
        errors.append("EGAB-Lite property text hash mismatch")
    return errors


def build_lite_calibration_report(
    reference_cases: dict[str, Any],
    *,
    factor_ids: set[str] | None = None,
) -> dict[str, object]:
    """Score reference probabilities out of sample at the source-cluster level."""
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        raise ValueError("; ".join(errors))
    outcomes_by_factor = _cluster_outcomes_by_factor(reference_cases)
    properties: list[dict[str, object]] = []
    all_predictions: list[float] = []
    all_outcomes: list[int] = []
    available_factor_ids = {
        str(factor["factor_id"]) for factor in reference_cases["factors"]
    }
    selected_factor_ids = available_factor_ids if factor_ids is None else set(factor_ids)
    unknown_factor_ids = selected_factor_ids - available_factor_ids
    if unknown_factor_ids:
        raise ValueError(
            "EGAB-Lite calibration requested unknown factors: "
            + ",".join(sorted(unknown_factor_ids))
        )
    if not selected_factor_ids:
        raise ValueError("EGAB-Lite calibration requires at least one admitted property")
    for factor in reference_cases["factors"]:
        factor_id = str(factor["factor_id"])
        if factor_id not in selected_factor_ids:
            continue
        outcomes = list(outcomes_by_factor[factor_id].values())
        if len(outcomes) < 2:
            raise ValueError(
                "EGAB-Lite calibration requires at least two independent source clusters"
            )
        true_count = sum(outcomes)
        false_count = len(outcomes) - true_count
        predictions = [
            (1.0 + true_count - outcome) / (2.0 + len(outcomes) - 1.0)
            for outcome in outcomes
        ]
        brier = sum(
            (prediction - outcome) ** 2
            for prediction, outcome in zip(predictions, outcomes, strict=True)
        ) / len(outcomes)
        log_loss = -sum(
            outcome * math.log(prediction)
            + (1 - outcome) * math.log(1.0 - prediction)
            for prediction, outcome in zip(predictions, outcomes, strict=True)
        ) / len(outcomes)
        properties.append(
            {
                "property_id": factor_id,
                "source_cluster_count": len(outcomes),
                "true_count": true_count,
                "false_count": false_count,
                "full_probability_true": (1.0 + true_count) / (2.0 + len(outcomes)),
                "leave_one_cluster_out_probability_range": {
                    "minimum": min(predictions),
                    "maximum": max(predictions),
                },
                "brier_score": brier,
                "log_loss": log_loss,
                "uniform_brier_score": 0.25,
                "uniform_log_loss": math.log(2.0),
            }
        )
        all_predictions.extend(predictions)
        all_outcomes.extend(outcomes)
    aggregate_brier = sum(
        (prediction - outcome) ** 2
        for prediction, outcome in zip(all_predictions, all_outcomes, strict=True)
    ) / len(all_outcomes)
    aggregate_log_loss = -sum(
        outcome * math.log(prediction)
        + (1 - outcome) * math.log(1.0 - prediction)
        for prediction, outcome in zip(all_predictions, all_outcomes, strict=True)
    ) / len(all_outcomes)
    report: dict[str, object] = {
        "contract_version": LITE_CALIBRATION_REPORT_CONTRACT,
        "task_id": reference_cases["task_id"],
        "reference_cases_sha256": canonical_sha256(reference_cases),
        "estimator": "leave_one_source_cluster_out_beta_binomial",
        "baseline_probability": 0.5,
        "property_count": len(properties),
        "properties": properties,
        "aggregate": {
            "observation_count": len(all_outcomes),
            "brier_score": aggregate_brier,
            "log_loss": aggregate_log_loss,
            "uniform_brier_score": 0.25,
            "uniform_log_loss": math.log(2.0),
        },
    }
    report_errors = validate_lite_calibration_report(report)
    if report_errors:
        raise ValueError("; ".join(report_errors))
    return report


def validate_lite_calibration_report(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != LITE_CALIBRATION_REPORT_CONTRACT
    ):
        return ["invalid EGAB-Lite calibration report contract"]
    errors: list[str] = []
    if set(payload) != {
        "contract_version",
        "task_id",
        "reference_cases_sha256",
        "estimator",
        "baseline_probability",
        "property_count",
        "properties",
        "aggregate",
    }:
        errors.append("EGAB-Lite calibration report fields do not match")
    if not _text(payload.get("task_id")):
        errors.append("EGAB-Lite calibration task ID must be non-empty")
    if not isinstance(payload.get("reference_cases_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", str(payload.get("reference_cases_sha256") or "")
    ):
        errors.append("EGAB-Lite calibration reference hash is invalid")
    if payload.get("estimator") != "leave_one_source_cluster_out_beta_binomial":
        errors.append("EGAB-Lite calibration estimator is invalid")
    if payload.get("baseline_probability") != 0.5:
        errors.append("EGAB-Lite calibration baseline must be 0.5")
    properties = payload.get("properties")
    if not isinstance(properties, list) or not properties:
        errors.append("EGAB-Lite calibration properties must be non-empty")
        properties = []
    property_count = payload.get("property_count")
    if type(property_count) is not int or property_count != len(properties):
        errors.append("EGAB-Lite calibration property count mismatch")
    metric_fields = {
        "property_id",
        "source_cluster_count",
        "true_count",
        "false_count",
        "full_probability_true",
        "leave_one_cluster_out_probability_range",
        "brier_score",
        "log_loss",
        "uniform_brier_score",
        "uniform_log_loss",
    }
    total_observations = 0
    counts_are_valid = True
    for row in properties:
        if not isinstance(row, dict) or set(row) != metric_fields:
            errors.append("EGAB-Lite calibration property fields do not match")
            continue
        if not _text(row.get("property_id")):
            errors.append("EGAB-Lite calibration property ID must be non-empty")
        count = row.get("source_cluster_count")
        if type(count) is not int or count < 2:
            errors.append("EGAB-Lite calibration requires at least two clusters")
            counts_are_valid = False
        else:
            total_observations += count
        true_count = row.get("true_count")
        false_count = row.get("false_count")
        outcome_counts_valid = all(
            type(value) is int and value >= 0
            for value in (true_count, false_count)
        )
        if not outcome_counts_valid:
            errors.append(
                "EGAB-Lite calibration outcome counts must be non-negative integers"
            )
            counts_are_valid = False
        elif type(count) is int and true_count + false_count != count:
            errors.append("EGAB-Lite calibration outcome counts do not sum")
            counts_are_valid = False
        probability_range = row.get("leave_one_cluster_out_probability_range")
        if (
            not isinstance(probability_range, dict)
            or set(probability_range) != {"minimum", "maximum"}
            or not _probability(probability_range.get("minimum"))
            or not _probability(probability_range.get("maximum"))
            or probability_range["minimum"] > probability_range["maximum"]
        ):
            errors.append("EGAB-Lite calibration probability range is invalid")
        if not _probability(row.get("full_probability_true")):
            errors.append(
                "EGAB-Lite calibration full_probability_true is invalid"
            )
        for field in (
            "brier_score",
            "log_loss",
            "uniform_brier_score",
            "uniform_log_loss",
        ):
            value = row.get(field)
            if not _non_negative_number(value):
                errors.append(f"EGAB-Lite calibration {field} is invalid")
    aggregate = payload.get("aggregate")
    aggregate_fields = {
        "observation_count",
        "brier_score",
        "log_loss",
        "uniform_brier_score",
        "uniform_log_loss",
    }
    if not isinstance(aggregate, dict) or set(aggregate) != aggregate_fields:
        errors.append("EGAB-Lite calibration aggregate fields do not match")
    else:
        observation_count = aggregate.get("observation_count")
        if type(observation_count) is not int or observation_count < 1:
            errors.append(
                "EGAB-Lite calibration aggregate observation count is invalid"
            )
        elif counts_are_valid and observation_count != total_observations:
            errors.append(
                "EGAB-Lite calibration aggregate observation count mismatch"
            )
        for field in aggregate_fields - {"observation_count"}:
            if not _non_negative_number(aggregate.get(field)):
                errors.append(f"EGAB-Lite calibration aggregate {field} is invalid")
    return errors


def _load_json(path: Path) -> dict[str, Any]:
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


def _copy_full_evidence_store(
    package_root: Path,
    arm_root: Path,
    *,
    agent_visible_source_ids: set[str] | None = None,
) -> tuple[dict[str, Any], int, int]:
    source_store = _load_json(package_root / "evidence_store.json")
    errors = validate_local_evidence_store(source_store, root=package_root)
    if errors:
        raise ValueError("; ".join(errors))
    available_source_ids = {
        str(row["source_id"]) for row in source_store["sources"]
    }
    visible_source_ids = (
        available_source_ids
        if agent_visible_source_ids is None
        else set(agent_visible_source_ids)
    )
    unknown_source_ids = visible_source_ids - available_source_ids
    if unknown_source_ids:
        raise ValueError(
            "EGAB-Lite agent-visible source IDs are absent from the frozen store: "
            + ", ".join(sorted(unknown_source_ids))
        )
    if not visible_source_ids:
        raise ValueError("EGAB-Lite agent-visible evidence store is empty")
    retained_sources = [
        copy.deepcopy(row)
        for row in source_store["sources"]
        if str(row["source_id"]) in visible_source_ids
    ]
    retained_source_ids = {str(row["source_id"]) for row in retained_sources}
    retained_documents = [
        copy.deepcopy(row)
        for row in source_store["documents"]
        if str(row.get("source_id")) in retained_source_ids
    ]
    if not retained_documents:
        raise ValueError("EGAB-Lite agent evidence store is empty")
    destination = arm_root / "evidence_store"
    destination.mkdir()
    for source_id in sorted(retained_source_ids):
        source_root = package_root / "sources" / source_id
        if not source_root.is_dir():
            raise ValueError(f"evidence source directory is missing: {source_id}")
        shutil.copytree(
            source_root,
            destination / "sources" / source_id,
            dirs_exist_ok=False,
        )
    total_bytes = 0
    for row in retained_documents:
        original_path = str(row["path"])
        row["path"] = f"evidence_store/{original_path}"
        total_bytes += int(row["bytes"])
    filtered: dict[str, Any] = {
        "contract_version": source_store["contract_version"],
        "evidence_snapshot_sha256": source_store["evidence_snapshot_sha256"],
        "source_count": len(retained_sources),
        "document_count": len(retained_documents),
        "sources": retained_sources,
        "documents": retained_documents,
    }
    filtered_errors = validate_local_evidence_store(filtered, root=arm_root)
    if filtered_errors:
        raise ValueError("; ".join(filtered_errors))
    atomic_write_json(arm_root / "evidence_store.json", filtered)
    return filtered, len(retained_documents), total_bytes


def _initial_raw_evidence_packet(
    arm_root: Path,
    store: dict[str, Any],
    *,
    task_id: str,
    target_context: dict[str, Any],
) -> dict[str, object]:
    public_context = " ".join(
        f"{key} {json.dumps(target_context[key], ensure_ascii=True, sort_keys=True)}"
        for key in sorted(target_context)
    )
    query_rows = [
        {
            "query_id": "RAW001",
            "query": public_context,
            "purpose": (
                "Retrieve task-relevant raw scientific evidence before open "
                "hypothesis generation."
            ),
        }
    ]
    queries: dict[str, object] = {
        "contract_version": EVIDENCE_QUERY_CONTRACT,
        "task_id": task_id,
        "round": 0,
        "store_available": True,
        "queries": query_rows,
    }
    ranked = query_local_evidence_store(
        arm_root,
        store,
        queries,
        task_id=task_id,
        round_index=0,
        top_k=10,
    )
    selected_sources: set[str] = set()
    results: list[dict[str, object]] = []
    for result in ranked["results"]:
        selected_hits: list[dict[str, object]] = []
        for hit in result["hits"]:
            source_id = str(hit["source_id"])
            if source_id in selected_sources:
                continue
            selected_sources.add(source_id)
            selected_hit = copy.deepcopy(hit)
            selected_hit["rank"] = len(selected_hits) + 1
            selected_hits.append(selected_hit)
            if len(selected_sources) == LITE_INITIAL_EVIDENCE_SOURCE_LIMIT:
                break
        if selected_hits:
            results.append(
                {
                    "query_id": result["query_id"],
                    "query": result["query"],
                    "purpose": result["purpose"],
                    "hits": selected_hits,
                }
            )
        if len(selected_sources) == LITE_INITIAL_EVIDENCE_SOURCE_LIMIT:
            break

    fallback_hits: list[dict[str, object]] = []
    for document in store["documents"]:
        source_id = str(document["source_id"])
        if source_id in selected_sources:
            continue
        relative = PurePosixPath(str(document["path"]))
        path = arm_root.joinpath(*relative.parts)
        content = path.read_text(encoding="utf-8", errors="replace")[:2_400].strip()
        if not content:
            continue
        selected_sources.add(source_id)
        fallback_hits.append(
            {
                "rank": len(fallback_hits) + 1,
                "score": 0.0,
                "document_id": document["document_id"],
                "source_id": document["source_id"],
                "path": document["path"],
                "locator": "full_document",
                "excerpt_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "content": content,
            }
        )
        if len(selected_sources) == LITE_INITIAL_EVIDENCE_SOURCE_LIMIT:
            break
    if fallback_hits:
        results.append(
            {
                "query_id": "RAW-FALLBACK",
                "query": "Public task context",
                "purpose": (
                    "Provide deterministic source coverage when lexical retrieval "
                    "returns fewer than three independent sources."
                ),
                "hits": fallback_hits,
            }
        )
    if not results:
        raise ValueError("EGAB-Lite requires at least one readable raw evidence document")
    return {
        "contract_version": EVIDENCE_RESULTS_CONTRACT,
        "task_id": task_id,
        "round": 0,
        "store_sha256": canonical_sha256(store),
        "top_k": LITE_INITIAL_EVIDENCE_SOURCE_LIMIT,
        "results": results,
    }


def _control_role(arm: str) -> tuple[str, dict[str, bool]]:
    return {
        "NATIVE": (
            "native_agent_reference",
            {"raw_evidence": False, "property_semantics": False, "probability": False},
        ),
        "EVIDENCE_ONLY": (
            "raw_evidence_control",
            {"raw_evidence": True, "property_semantics": False, "probability": False},
        ),
        "UNIFORM_PRIOR": (
            "neutral_property_prior_control",
            {"raw_evidence": True, "property_semantics": True, "probability": False},
        ),
        "LITERATURE_PRIOR": (
            "reference_class_probability_treatment",
            {"raw_evidence": True, "property_semantics": True, "probability": True},
        ),
    }[arm]


def validate_egab_lite_arm_manifest(payload: object) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != LITE_ARM_CONTRACT
    ):
        return ["invalid EGAB-Lite arm contract"]
    errors: list[str] = []
    if set(payload) != LITE_ARM_FIELDS:
        errors.append("EGAB-Lite arm fields do not match the contract")
    if not _text(payload.get("task_id")):
        errors.append("EGAB-Lite arm task ID must be non-empty")
    arm = payload.get("arm")
    if arm not in LITE_ARMS:
        errors.append("EGAB-Lite arm name is invalid")
        arm = "NATIVE"
    expected_role, expected_components = _control_role(str(arm))
    evidence_enabled = arm != "NATIVE"
    prior_enabled = arm in LITE_PRIOR_MODES
    if payload.get("evidence_enabled") is not evidence_enabled:
        errors.append("EGAB-Lite evidence flag is inconsistent")
    if payload.get("prior_enabled") is not prior_enabled:
        errors.append("EGAB-Lite prior flag is inconsistent")
    if payload.get("probability_mode") != LITE_PRIOR_MODES.get(str(arm), "none"):
        errors.append("EGAB-Lite probability mode is inconsistent")
    if payload.get("prior_timing") != (
        "task_start_frozen" if prior_enabled else "none"
    ):
        errors.append("EGAB-Lite prior timing is inconsistent")
    if payload.get("proposal_space") != "open" or payload.get(
        "online_prior_update"
    ) is not False:
        errors.append("EGAB-Lite open-space or frozen-prior invariant failed")
    if payload.get("model_calls_per_round") != 2:
        errors.append("EGAB-Lite requires two model calls per round")
    prompt_profile = payload.get("prompt_profile")
    if prompt_profile not in {
        LITE_DIRECT_PROMPT_PROFILE,
        LITE_STATE_PROMPT_PROFILE,
    }:
        errors.append("EGAB-Lite prompt profile is invalid")
    if payload.get("scientific_hypothesis_contract") != "egab.scientific_hypothesis.v2":
        errors.append("EGAB-Lite scientific hypothesis contract is invalid")
    for field in (
        "compiled_prior_sha256",
        "reference_cases_sha256",
        "calibration_report_sha256",
        "evidence_store_sha256",
    ):
        value = payload.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            errors.append(f"EGAB-Lite {field} must be sha256")
    for field, expected in (
        ("evidence_packet_sha256", evidence_enabled),
        ("property_text_sha256", prior_enabled),
    ):
        value = payload.get(field)
        if expected and (
            not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
        ):
            errors.append(f"EGAB-Lite {field} must be sha256 when enabled")
        if not expected and value is not None:
            errors.append(f"EGAB-Lite {field} must be null when disabled")
    if payload.get("full_evidence_store") is not evidence_enabled:
        errors.append("EGAB-Lite full-store flag is inconsistent")
    for field in (
        "controller_reference_case_count",
        "controller_source_cluster_count",
        "evidence_store_file_count",
        "evidence_store_bytes",
        "agent_evidence_bytes",
        "agent_prior_bytes",
    ):
        if type(payload.get(field)) is not int or int(payload[field]) < 0:
            errors.append(f"EGAB-Lite {field} must be a non-negative integer")
    expected_common_random_numbers = (
        prior_enabled and prompt_profile == LITE_STATE_PROMPT_PROFILE
    )
    if (
        payload.get("independent_model_calls") is not True
        or payload.get("paired_model_seeds") is not False
        or payload.get("common_random_numbers")
        is not expected_common_random_numbers
    ):
        errors.append("EGAB-Lite model-call independence declaration is invalid")
    if payload.get("control_role") != expected_role:
        errors.append("EGAB-Lite control role is inconsistent")
    if payload.get("intervention_components") != expected_components:
        errors.append("EGAB-Lite intervention components are inconsistent")
    evidence_bytes = payload.get("agent_evidence_bytes")
    if type(evidence_bytes) is int and ((evidence_bytes > 0) is not evidence_enabled):
        errors.append("EGAB-Lite agent evidence byte count is inconsistent")
    prior_bytes = payload.get("agent_prior_bytes")
    if type(prior_bytes) is int and ((prior_bytes > 0) is not prior_enabled):
        errors.append("EGAB-Lite agent prior byte count is inconsistent")
    files = payload.get("files")
    if not isinstance(files, list):
        errors.append("EGAB-Lite files must be a list")
    else:
        file_paths: list[str] = []
        for row in files:
            if not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}:
                errors.append("EGAB-Lite file manifest row fields do not match")
                continue
            path = row.get("path")
            if not _text(path):
                errors.append("EGAB-Lite file manifest path must be non-empty")
            else:
                relative = PurePosixPath(str(path))
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or "\\" in str(path)
                    or relative.as_posix() != path
                ):
                    errors.append("EGAB-Lite file manifest path must be relative POSIX")
                file_paths.append(str(path))
            if type(row.get("bytes")) is not int or row.get("bytes", -1) < 0:
                errors.append("EGAB-Lite file manifest bytes must be non-negative")
            sha256 = row.get("sha256")
            if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
                errors.append("EGAB-Lite file manifest hash must be sha256")
        if len(file_paths) != len(set(file_paths)):
            errors.append("EGAB-Lite file manifest paths must be unique")
        path_set = set(file_paths)
        required_paths = (
            {
                "evidence_store.json",
                "evidence_packet.json",
                "source_bundle_binding.json",
            }
            if evidence_enabled
            else set()
        )
        if not required_paths <= path_set:
            errors.append("EGAB-Lite evidence files are missing from the manifest")
        if ("task_start_prior.json" in path_set) is not prior_enabled:
            errors.append("EGAB-Lite prior file presence is inconsistent")
        if not evidence_enabled and path_set:
            errors.append("EGAB-Lite Native file manifest must be empty")
    return errors


def generate_egab_lite_arms(
    *,
    package_root: Path,
    reference_cases: dict[str, Any],
    compiled_prior: dict[str, Any],
    output_root: Path,
    prior_delivery_mode: str = "direct_probability",
    agent_visible_source_ids: set[str] | None = None,
    arms: tuple[str, ...] = LITE_ARMS,
    literature_grounding: dict[str, Any] | None = None,
    empirical_calibration_scope: dict[str, Any] | None = None,
) -> dict[str, dict[str, object]]:
    """Generate isolated evidence arms with a frozen startup prior."""
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"EGAB-Lite arm output already exists: {output}")
    if prior_delivery_mode not in LITE_PRIOR_DELIVERY_MODES:
        raise ValueError(
            f"unsupported EGAB-Lite prior delivery mode: {prior_delivery_mode}"
        )
    if (
        not arms
        or len(arms) != len(set(arms))
        or any(arm not in LITE_ARMS for arm in arms)
    ):
        raise ValueError("EGAB-Lite arms must be unique supported arm names")
    sampled_state = prior_delivery_mode == "sampled_state"
    errors = [
        *validate_reference_class_cases(reference_cases),
        *validate_reference_class_predictive_prior(compiled_prior),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if compiled_prior["reference_cases_sha256"] != canonical_sha256(reference_cases):
        raise ValueError("EGAB-Lite compiled prior does not bind the reference cases")
    source_store = _load_json(package / "evidence_store.json")
    literature_evidence = _load_json(package / "evidence.json")
    store_errors = validate_local_evidence_store(source_store, root=package)
    if store_errors:
        raise ValueError("; ".join(store_errors))
    separated = literature_grounding is not None or empirical_calibration_scope is not None
    if separated and (
        literature_grounding is None or empirical_calibration_scope is None
    ):
        raise ValueError(
            "separated EGAB-Lite requires literature grounding and empirical calibration scope"
        )
    prior_admission = None
    if separated:
        assert literature_grounding is not None
        assert empirical_calibration_scope is not None
        prior_admission = build_prior_admission(
            literature_grounding=literature_grounding,
            literature_evidence=literature_evidence,
            reference_cases=reference_cases,
            compiled_prior=compiled_prior,
            calibration_scope=empirical_calibration_scope,
        )
        passage_errors = validate_literature_passage_files(
            package, literature_grounding, literature_evidence
        )
        if passage_errors:
            raise ValueError("; ".join(passage_errors))
        if "LITERATURE_PRIOR" in arms and prior_admission["status"] != "admitted":
            raise ValueError(
                "literature-calibrated prior abstained: "
                + ",".join(prior_admission["reasons"])
            )
        expected_evidence_sha = literature_grounding["evidence_snapshot_sha256"]
        visible_source_ids = {
            str(row["source_id"]) for row in literature_grounding["source_refs"]
        }
        if (
            agent_visible_source_ids is not None
            and not visible_source_ids <= agent_visible_source_ids
        ):
            raise ValueError("agent-visible source filter excludes literature grounding")
        task_id = str(literature_grounding["task_id"])
    else:
        expected_evidence_sha = reference_cases["evidence_snapshot_sha256"]
        task_id = str(compiled_prior["task_id"])
    if source_store["evidence_snapshot_sha256"] != expected_evidence_sha:
        raise ValueError("EGAB-Lite evidence store does not match its literature grounding")
    cards = {
        mode: build_lite_predictive_prior_card(
            compiled_prior,
            reference_cases,
            probability_mode=mode,
            literature_grounding=literature_grounding,
            prior_admission=prior_admission,
        )
        for mode in sorted(LITE_PROBABILITY_MODES)
    }
    informative_factor_ids = {
        str(factor["factor_id"])
        for factor in compiled_prior["factors"]
        if factor["informative"]
    }
    calibration_report = build_lite_calibration_report(
        reference_cases,
        factor_ids=informative_factor_ids,
    )
    counted_cases = [
        case
        for factor in reference_cases["factors"]
        for case in factor["cases"]
        if case["context_match"]
        and case["explicit_support"]
        and case["state"] in {"true", "false"}
    ]
    source_clusters = {str(case["source_cluster_id"]) for case in counted_cases}
    output.mkdir(parents=True)
    controller = output / "_controller"
    controller.mkdir()
    atomic_write_json(controller / "reference_class_cases.json", reference_cases)
    atomic_write_json(controller / "compiled_prior.json", compiled_prior)
    atomic_write_json(controller / "prior_calibration_report.json", calibration_report)
    if separated:
        assert literature_grounding is not None
        assert empirical_calibration_scope is not None
        assert prior_admission is not None
        atomic_write_json(controller / "literature_grounding.json", literature_grounding)
        atomic_write_json(
            controller / "empirical_calibration_scope.json",
            empirical_calibration_scope,
        )
        atomic_write_json(controller / "prior_admission.json", prior_admission)
    manifests: dict[str, dict[str, object]] = {}
    for arm in arms:
        arm_root = output / arm
        arm_root.mkdir()
        store = None
        packet = None
        store_file_count = 0
        store_bytes = 0
        if arm != "NATIVE":
            store, store_file_count, store_bytes = _copy_full_evidence_store(
                package,
                arm_root,
                agent_visible_source_ids=agent_visible_source_ids,
            )
            packet = _initial_raw_evidence_packet(
                arm_root,
                store,
                task_id=task_id,
                target_context=reference_cases["target_context"],
            )
            atomic_write_json(arm_root / "evidence_packet.json", packet)
            source_binding, _ = freeze_source_bundle(
                source_root=arm_root / "evidence_store" / "sources",
                bundle_store_root=output.parent / "source_bundles",
                evidence_snapshot_sha256=str(store["evidence_snapshot_sha256"]),
                evidence_store_sha256=canonical_sha256(store),
            )
            atomic_write_json(
                arm_root / "source_bundle_binding.json", source_binding
            )
        card = cards.get(LITE_PRIOR_MODES.get(arm, ""))
        if card is not None:
            atomic_write_json(arm_root / "task_start_prior.json", card)
        role, components = _control_role(arm)
        agent_evidence_bytes = (
            store_bytes + len(canonical_json_bytes(packet))
            if packet is not None
            else 0
        )
        manifest: dict[str, object] = {
            "contract_version": LITE_ARM_CONTRACT,
            "arm": arm,
            "task_id": task_id,
            "proposal_space": "open",
            "prior_timing": "task_start_frozen" if card is not None else "none",
            "online_prior_update": False,
            "evidence_enabled": arm != "NATIVE",
            "prior_enabled": card is not None,
            "probability_mode": LITE_PRIOR_MODES.get(arm, "none"),
            "model_calls_per_round": 2,
            "prompt_profile": (
                LITE_STATE_PROMPT_PROFILE
                if sampled_state
                else LITE_DIRECT_PROMPT_PROFILE
            ),
            "scientific_hypothesis_contract": "egab.scientific_hypothesis.v2",
            "evidence_packet_sha256": (
                canonical_sha256(packet) if packet is not None else None
            ),
            "property_text_sha256": (
                card["property_text_sha256"] if card is not None else None
            ),
            "compiled_prior_sha256": canonical_sha256(compiled_prior),
            "reference_cases_sha256": canonical_sha256(reference_cases),
            "calibration_report_sha256": canonical_sha256(calibration_report),
            "controller_reference_case_count": len(counted_cases),
            "controller_source_cluster_count": len(source_clusters),
            "evidence_store_sha256": canonical_sha256(store or source_store),
            "evidence_store_file_count": store_file_count,
            "evidence_store_bytes": store_bytes,
            "full_evidence_store": arm != "NATIVE",
            "control_role": role,
            "intervention_components": components,
            "agent_evidence_bytes": agent_evidence_bytes,
            "agent_prior_bytes": (
                len(canonical_json_bytes(card)) if card is not None else 0
            ),
            "independent_model_calls": True,
            "paired_model_seeds": False,
            "common_random_numbers": sampled_state and card is not None,
            "files": [],
        }
        manifest["files"] = _manifest_files(arm_root)
        manifest_errors = validate_egab_lite_arm_manifest(manifest)
        if manifest_errors:
            raise ValueError("; ".join(manifest_errors))
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests
