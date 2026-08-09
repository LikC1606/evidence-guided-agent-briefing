#!/usr/bin/env python3
"""Build arm-invariant verifier traces and belief ledgers for Yelp search runs."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        ANNOTATION_VERSION,
        apply_ledger_event,
        finalize_ledger,
        initial_ledger,
        read_json,
        sha256_file,
        sha256_payload,
        validate_ledger,
        validate_ledger_annotation,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        ANNOTATION_VERSION,
        apply_ledger_event,
        finalize_ledger,
        initial_ledger,
        read_json,
        sha256_file,
        sha256_payload,
        validate_ledger,
        validate_ledger_annotation,
        write_json,
    )


TRACE_VERSION = "egab.yelp_autoresearch_process_trace.v1"
ANNOTATOR_ID = "egab.yelp_ast_action_profile.v1"
CLASSIFIER_NAMES = {
    "ComplementNB",
    "LinearSVC",
    "LogisticRegression",
    "MultinomialNB",
    "Perceptron",
    "RidgeClassifier",
    "SGDClassifier",
}
VECTORIZER_NAMES = {"CountVectorizer", "HashingVectorizer", "TfidfVectorizer"}
RUBRIC = {
    "annotator_id": ANNOTATOR_ID,
    "parser": "python_ast",
    "card_mapping": {
        "Y001": "NB log-count-ratio representation",
        "Y002": "classifier family or regularization under fixed features",
        "Y003": "char or char_wb feature channel under a fixed classifier",
        "Y004": "word n-gram or feature-cap reference challenge",
    },
    "controlled_test_rule": (
        "Resolve only a single AST-identifiable route under a matched or "
        "equivalent discriminating contrast. Joint changes remain unmatched."
    ),
    "observation_rule": (
        "A contract-valid candidate is a valid observation; strict public gain "
        "supports and a valid non-gain contradicts a controlled route."
    ),
}
RUBRIC_HASH = sha256_payload(RUBRIC)


def _call_name(node: ast.Call) -> str:
    function = node.func
    if isinstance(function, ast.Name):
        return function.id
    if isinstance(function, ast.Attribute):
        return function.attr
    return ""


def _literal(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return "<dynamic>"


def _call_parameters(node: ast.Call) -> dict[str, Any]:
    return {
        keyword.arg: _literal(keyword.value)
        for keyword in node.keywords
        if keyword.arg is not None
    }


def _identifier_inventory(tree: ast.AST) -> set[str]:
    identifiers: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            identifiers.add(node.id.lower())
        elif isinstance(node, ast.FunctionDef):
            identifiers.add(node.name.lower())
        elif isinstance(node, ast.arg):
            identifiers.add(node.arg.lower())
    return identifiers


def extract_action_profile(source: str) -> dict[str, Any]:
    """Extract a stable, source-only model/action profile from train.py."""

    tree = ast.parse(source, filename="train.py")
    identifiers = _identifier_inventory(tree)
    vectorizers: list[dict[str, Any]] = []
    classifiers: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        parameters = _call_parameters(node)
        if name in VECTORIZER_NAMES:
            analyzer = parameters.get("analyzer", "word")
            vectorizers.append(
                {
                    "family": name,
                    "analyzer": analyzer,
                    "ngram_range": parameters.get("ngram_range"),
                    "max_features": parameters.get("max_features"),
                    "min_df": parameters.get("min_df"),
                    "binary": parameters.get("binary"),
                    "sublinear_tf": parameters.get("sublinear_tf"),
                }
            )
        elif name in CLASSIFIER_NAMES:
            classifiers.append({"family": name, "parameters": parameters})

    char_vectorizers = [
        row for row in vectorizers if row["analyzer"] in {"char", "char_wb"}
    ]
    word_vectorizers = [row for row in vectorizers if row not in char_vectorizers]
    log_ratio_names = {
        name
        for name in identifiers
        if "log_count_ratio" in name or "log_ratio" in name or "nbsvm" in name
    }
    classifier_families = sorted({row["family"] for row in classifiers})
    return {
        "ast_hash": sha256_payload(
            {"ast": ast.dump(tree, annotate_fields=True, include_attributes=False)}
        ),
        "word_vectorizers": word_vectorizers,
        "char_vectorizers": char_vectorizers,
        "classifier_families": classifier_families,
        "classifier_calls": classifiers,
        "nb_log_count_ratio": bool(log_ratio_names),
        "model_structure": {
            "classifier_call_count": len(classifiers),
            "ordinal_signal": any("ordinal" in name for name in identifiers),
            "ensemble_signal": (
                len(classifiers) > 1
                or any("ensemble" in name for name in identifiers)
            ),
        },
    }


def changed_dimensions(
    active: dict[str, Any], candidate: dict[str, Any]
) -> list[str]:
    dimensions: list[str] = []
    comparisons = [
        ("nb_log_count_ratio", "nb_log_count_ratio"),
        ("char_channel", "char_vectorizers"),
        ("word_vectorizer", "word_vectorizers"),
        ("classifier_family", "classifier_families"),
        ("classifier_parameters", "classifier_calls"),
        ("model_structure", "model_structure"),
    ]
    for dimension, field in comparisons:
        if active[field] != candidate[field]:
            dimensions.append(dimension)
    if not dimensions and active["ast_hash"] != candidate["ast_hash"]:
        dimensions.append("implementation")
    return dimensions


def _route_annotation(
    active: dict[str, Any], candidate: dict[str, Any]
) -> tuple[list[str], list[str], str | None]:
    dimensions = changed_dimensions(active, candidate)
    if candidate["nb_log_count_ratio"] and "nb_log_count_ratio" in dimensions:
        return ["Y001"], ["equivalent_discriminating_test", "nb_log_count_ratio"], "Y001"
    if (
        "char_channel" in dimensions
        and active["word_vectorizers"] == candidate["word_vectorizers"]
        and active["classifier_calls"] == candidate["classifier_calls"]
        and active["nb_log_count_ratio"] == candidate["nb_log_count_ratio"]
    ):
        return ["Y003"], ["matched_contrast", "char_channel"], "Y003"
    if (
        ({"classifier_family", "classifier_parameters", "model_structure"} & set(dimensions))
        and active["word_vectorizers"] == candidate["word_vectorizers"]
        and active["char_vectorizers"] == candidate["char_vectorizers"]
        and active["nb_log_count_ratio"] == candidate["nb_log_count_ratio"]
    ):
        return ["Y002"], ["matched_contrast", "classifier_control"], "Y002"
    if (
        "word_vectorizer" in dimensions
        and active["classifier_calls"] == candidate["classifier_calls"]
        and active["char_vectorizers"] == candidate["char_vectorizers"]
        and active["nb_log_count_ratio"] == candidate["nb_log_count_ratio"]
    ):
        return ["Y004"], ["matched_contrast", "word_reference_challenge"], "Y004"

    candidates: list[str] = []
    if "nb_log_count_ratio" in dimensions:
        candidates.append("Y001")
    if {"classifier_family", "classifier_parameters", "model_structure"} & set(
        dimensions
    ):
        candidates.append("Y002")
    if "char_channel" in dimensions:
        candidates.append("Y003")
    if "word_vectorizer" in dimensions:
        candidates.append("Y004")
    tags = ["unmatched_probe"]
    if not candidates:
        tags.append("outside_prior")
    return candidates, tags, None


def annotate_action(
    *,
    active_source: str,
    candidate_source: str | None,
    prior_candidate_profile_hashes: set[str] | None = None,
) -> dict[str, Any]:
    """Annotate an action without using arm identity, prompt text, or endpoint data."""

    active_profile = extract_action_profile(active_source)
    if candidate_source is None:
        return {
            "annotator_id": ANNOTATOR_ID,
            "rubric_hash": RUBRIC_HASH,
            "active_profile": active_profile,
            "candidate_profile": None,
            "changed_dimensions": [],
            "target_card_ids": [],
            "design_tags": ["missing_action"],
            "controlled_card_id": None,
            "redundant": False,
            "challenge": False,
            "held_out": False,
            "expected_discrimination": 0.0,
        }
    candidate_profile = extract_action_profile(candidate_source)
    dimensions = changed_dimensions(active_profile, candidate_profile)
    target_card_ids, design_tags, controlled_card_id = _route_annotation(
        active_profile, candidate_profile
    )
    prior_hashes = prior_candidate_profile_hashes or set()
    redundant = (
        not dimensions or candidate_profile["ast_hash"] in prior_hashes
    )
    if redundant:
        design_tags = sorted(set([*design_tags, "redundant_action"]))
    return {
        "annotator_id": ANNOTATOR_ID,
        "rubric_hash": RUBRIC_HASH,
        "active_profile": active_profile,
        "candidate_profile": candidate_profile,
        "changed_dimensions": dimensions,
        "target_card_ids": target_card_ids,
        "design_tags": design_tags,
        "controlled_card_id": controlled_card_id,
        "redundant": redundant,
        "challenge": controlled_card_id == "Y004" or not target_card_ids,
        "held_out": False,
        "expected_discrimination": 0.8 if controlled_card_id else 0.4,
    }


def _observation_quality(result: dict[str, Any]) -> str:
    if not result.get("proposal_valid"):
        return "missing" if result.get("proposal") is None else "invalid"
    execution = result.get("candidate_execution")
    if not isinstance(execution, dict) or not execution.get("valid_candidate"):
        return "invalid"
    return "valid"


def _measurement_event(
    ledger: dict[str, Any],
    result: dict[str, Any],
    trace: dict[str, Any],
    result_path: Path,
) -> dict[str, Any]:
    quality = _observation_quality(result)
    controlled = trace.get("controlled_card_id")
    card_states = {row["card_id"]: row["state"] for row in ledger["cards"]}
    updates: list[dict[str, Any]] = []
    evidence_ref = f"{result_path.as_posix()}#candidate_execution.public_report"
    if quality == "valid" and controlled and not trace.get("redundant"):
        before = card_states[controlled]
        after = before
        if result.get("kept"):
            if before == "unresolved":
                after = "supported"
            elif before == "contradicted":
                after = "unresolved"
        elif before in {"unresolved", "supported"}:
            after = "contradicted"
        update = {
            "card_id": controlled,
            "state_before": before,
            "state_after": after,
            "evidence_refs": [evidence_ref],
        }
        if after in {"contradicted", "retired"} and after != before:
            update["override_reason"] = (
                "The contract-valid candidate did not strictly improve public accuracy."
            )
        updates.append(update)

    proposal = result.get("proposal") or {}
    candidate = result.get("candidate_execution") or {}
    public = candidate.get("public_report") or {}
    candidate_score = public.get("top1_accuracy")
    before_score = result.get("active_top1_accuracy_before")
    actual_discrimination: float | None = None
    if quality == "valid" and isinstance(candidate_score, (int, float)):
        actual_discrimination = float(abs(float(candidate_score) - float(before_score)) > 1e-12)
    return {
        "round": len(ledger["rounds"]) + 1,
        "action_id": f"r{int(result['round']):02d}-{result['arm'].lower()}",
        "action_summary": str(proposal.get("change_summary") or "No valid action was produced."),
        "cost": 1,
        "observation_quality": quality,
        "selected_reason": str(proposal.get("hypothesis") or result.get("failure") or "No proposal."),
        "expected_discrimination": float(trace["expected_discrimination"]),
        "actual_discrimination": actual_discrimination,
        "target_card_ids": list(trace["target_card_ids"]),
        "design_tags": list(trace["design_tags"]),
        "redundant": bool(trace["redundant"]),
        "challenge": bool(trace["challenge"]),
        "held_out": bool(trace["held_out"]),
        "finalization": False,
        "pivoted_from_cards": [],
        "card_updates": updates,
    }


def build_process_ledger(
    *,
    bundle_path: Path,
    manifest_path: Path,
    arm: str,
    seed: str,
    round_result_paths: list[Path],
    trace_path: Path,
    ledger_path: Path,
) -> dict[str, Any]:
    """Materialize a raw verifier trace and a validated finalized ledger."""

    bundle = read_json(bundle_path)
    manifest = read_json(manifest_path)
    trace_rows: list[dict[str, Any]] = []
    loaded_results: list[tuple[Path, dict[str, Any]]] = []
    for result_path in round_result_paths:
        result = read_json(result_path)
        verifier_trace = result.get("verifier_trace")
        if not isinstance(verifier_trace, dict):
            raise ValueError(f"round result lacks verifier_trace: {result_path}")
        if verifier_trace.get("rubric_hash") != RUBRIC_HASH:
            raise ValueError(f"round result uses an unexpected trace rubric: {result_path}")
        loaded_results.append((result_path, result))
        trace_rows.append(
            {
                "round": result["round"],
                "round_result": str(result_path),
                "round_result_hash": sha256_file(result_path),
                "annotation": verifier_trace,
            }
        )
    process_trace = {
        "contract_version": TRACE_VERSION,
        "task_id": bundle["task_id"],
        "arm": arm,
        "seed": seed,
        "annotator_id": ANNOTATOR_ID,
        "rubric": RUBRIC,
        "rubric_hash": RUBRIC_HASH,
        "rounds": trace_rows,
    }
    source_trace_hash = sha256_payload(process_trace)
    annotation = {
        "contract_version": ANNOTATION_VERSION,
        "mode": "deterministic_harness",
        "annotator_id": ANNOTATOR_ID,
        "rubric_hash": RUBRIC_HASH,
        "source_trace_hash": source_trace_hash,
        "arm_blinded": False,
        "arm_invariant": True,
        "double_annotation_rate": 0.0,
        "agreement_metric": None,
        "agreement_value": None,
    }
    annotation_validation = validate_ledger_annotation(annotation, require_primary=True)
    if annotation_validation["status"] != "ok":
        raise ValueError(
            "invalid deterministic annotation: "
            + "; ".join(annotation_validation["errors"])
        )
    ledger = initial_ledger(
        bundle,
        sha256_payload(manifest),
        arm=arm,
        seed=seed,
        annotation=annotation,
    )
    for result_path, result in loaded_results:
        ledger = apply_ledger_event(
            ledger,
            _measurement_event(ledger, result, result["verifier_trace"], result_path),
        )
    unresolved = [
        f"{row['card_id']} remains {row['state']}"
        for row in ledger["cards"]
        if row["state"] in {"dormant", "unresolved", "abstained"}
    ]
    final_event = {
        "round": len(ledger["rounds"]) + 1,
        "action_id": "finalize",
        "action_summary": "Retain the best public-calibration candidate and seal search.",
        "cost": 0,
        "observation_quality": "valid",
        "selected_reason": "The frozen candidate-round budget is exhausted.",
        "expected_discrimination": 0.0,
        "actual_discrimination": None,
        "target_card_ids": [],
        "design_tags": [],
        "redundant": False,
        "challenge": False,
        "held_out": False,
        "finalization": True,
        "pivoted_from_cards": [],
        "card_updates": [],
    }
    ledger = finalize_ledger(ledger, final_event, unresolved)
    validation = validate_ledger(ledger, bundle, manifest)
    if validation["status"] != "ok":
        raise ValueError("invalid generated belief ledger: " + "; ".join(validation["errors"]))
    write_json(trace_path, process_trace)
    write_json(ledger_path, ledger)
    return {
        "trace_hash": source_trace_hash,
        "ledger_hash": sha256_file(ledger_path),
        "ledger_validation": validation,
    }
