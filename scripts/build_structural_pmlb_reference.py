#!/usr/bin/env python3
"""Build a two-factor structural prior from the frozen PMLB reference class."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder, PolynomialFeatures

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_budget_matched_pmlb_reference import (
    CONTEXT,
    CONTEXT_FIELDS,
    DIAGNOSTIC_SEEDS,
    EXPECTED_DATASETS,
    PMLB_COMMIT,
    PMLB_URL,
    TEST_ROWS,
    TRAIN_ROWS,
    source_group,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.priorbench_v5_bayes import STRUCTURE_PROPERTY_TEXT
from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import compile_task_conditioned_prior
from scripts.task_prior_contracts import atomic_write_json


HIGHER_ORDER_GAIN_THRESHOLD = 0.01
REFERENCE_TASK_ID = "pmlb-discrete-n96-structural-reference-v2"
BUILD_CONTRACT = "egab.structural_pmlb_reference.v2"
DIAGNOSTIC_CONTRACT = "fixed_n96_degree2_vs_degree3_sparse_v1"
SPARSE_C = 0.3

HIGHER_ORDER_PROPERTY_TEXT = {
    "factor_id": "P002",
    "factor_type": "property",
    "question": (
        "At the available label budget, is stable predictive structure recoverable "
        "above pairwise interaction resolution?"
    ),
    "state_true": (
        "Predictive structure above pairwise resolution is recoverable from the "
        "available data."
    ),
    "state_false": (
        "Pairwise-or-lower structure is sufficient, or higher-order structure is "
        "not recoverable at the available label budget."
    ),
    "observable_if_true": (
        "A fixed degree-three sparse structural probe gains at least 0.01 mean "
        "held-out ROC-AUC over the matched degree-two probe."
    ),
    "observable_if_false": (
        "The same degree-three probe gains less than 0.01 mean held-out ROC-AUC "
        "over the matched degree-two probe."
    ),
}


def higher_order_state(*, pairwise_auc: float, degree3_auc: float) -> str:
    """Classify recoverable structure above degree two at the frozen threshold."""
    gain = float(degree3_auc) - float(pairwise_auc)
    return "true" if gain >= HIGHER_ORDER_GAIN_THRESHOLD else "false"


def augment_reference_cases(
    base_reference: dict[str, Any],
    *,
    evidence_snapshot_sha256: str,
    diagnostics: list[dict[str, Any]],
) -> dict[str, object]:
    """Add a source-bound higher-order property without adding action guidance."""
    if [row.get("factor_id") for row in base_reference.get("factors", [])] != ["P001"]:
        raise ValueError("structural reference requires exactly base factor P001")
    base_cases = base_reference["factors"][0].get("cases", [])
    base_case_ids = {str(row.get("case_id")) for row in base_cases}
    diagnostic_ids = {str(row.get("base_case_id")) for row in diagnostics}
    if diagnostic_ids != base_case_ids or len(diagnostic_ids) != len(diagnostics):
        raise ValueError("higher-order diagnostics must cover base cases exactly once")

    reference = copy.deepcopy(base_reference)
    reference["task_id"] = REFERENCE_TASK_ID
    reference["evidence_snapshot_sha256"] = evidence_snapshot_sha256
    reference["reference_class_rule"] = (
        str(base_reference["reference_class_rule"])
        + " A second frozen diagnostic measures recoverable structure above "
        "pairwise resolution under the same n=96 protocol."
    )
    reference["factors"][0].update(STRUCTURE_PROPERTY_TEXT)
    higher_order_cases = [
        {
            "case_id": f"HO-{row['base_case_id']}",
            "state": row["state"],
            "source_id": row["source_id"],
            "evidence_id": row["evidence_id"],
            "context_match": True,
            "explicit_support": True,
            "locator": copy.deepcopy(row["locator"]),
        }
        for row in sorted(diagnostics, key=lambda value: str(value["base_case_id"]))
    ]
    reference["factors"].append(
        {
            **HIGHER_ORDER_PROPERTY_TEXT,
            "scope_conditions": copy.deepcopy(
                reference["factors"][0]["scope_conditions"]
            ),
            "cases": higher_order_cases,
        }
    )
    errors = validate_reference_class_cases(reference)
    if errors:
        raise ValueError("; ".join(errors))
    return reference


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _verify_pmlb(source: Path) -> None:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    if completed.stdout.strip() != PMLB_COMMIT:
        raise ValueError("PMLB source commit differs from the frozen commit")


def _interaction_prediction(
    train: pd.DataFrame,
    target: np.ndarray,
    test: pd.DataFrame,
    *,
    degree: int,
) -> np.ndarray:
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    encoded_train = encoder.fit_transform(train)
    encoded_test = encoder.transform(test)
    expansion = PolynomialFeatures(
        degree=degree, interaction_only=True, include_bias=False
    )
    expanded_train = expansion.fit_transform(encoded_train)
    expanded_test = expansion.transform(encoded_test)
    model = LogisticRegression(
        C=SPARSE_C,
        solver="liblinear",
        l1_ratio=1,
        max_iter=5000,
        random_state=0,
    )
    model.fit(expanded_train, target)
    return model.predict_proba(expanded_test)[:, 1]


def diagnose_higher_order(path: Path) -> dict[str, object]:
    """Measure recoverable structure above degree two on frozen subsamples."""
    frame = pd.read_csv(path, sep="\t")
    features = frame.drop(columns=["target"])
    target = frame["target"].to_numpy(dtype=int)
    pairwise_values: list[float] = []
    degree3_values: list[float] = []
    gains: list[float] = []
    for seed in DIAGNOSTIC_SEEDS:
        train_index, test_index = train_test_split(
            np.arange(len(frame)),
            train_size=TRAIN_ROWS,
            test_size=min(TEST_ROWS, len(frame) - TRAIN_ROWS),
            stratify=target,
            random_state=seed,
        )
        pairwise_auc = float(
            roc_auc_score(
                target[test_index],
                _interaction_prediction(
                    features.iloc[train_index],
                    target[train_index],
                    features.iloc[test_index],
                    degree=2,
                ),
            )
        )
        degree3_auc = float(
            roc_auc_score(
                target[test_index],
                _interaction_prediction(
                    features.iloc[train_index],
                    target[train_index],
                    features.iloc[test_index],
                    degree=3,
                ),
            )
        )
        pairwise_values.append(pairwise_auc)
        degree3_values.append(degree3_auc)
        gains.append(degree3_auc - pairwise_auc)
    pairwise_mean = float(np.mean(pairwise_values))
    degree3_mean = float(np.mean(degree3_values))
    return {
        "diagnostic_contract": DIAGNOSTIC_CONTRACT,
        "train_rows": TRAIN_ROWS,
        "replicate_seeds": list(DIAGNOSTIC_SEEDS),
        "pairwise_auc_mean": round(pairwise_mean, 12),
        "degree3_auc_mean": round(degree3_mean, 12),
        "gain_mean": round(float(np.mean(gains)), 12),
        "gain_standard_deviation": round(float(np.std(gains, ddof=1)), 12),
        "gain_threshold": HIGHER_ORDER_GAIN_THRESHOLD,
        "state": higher_order_state(
            pairwise_auc=pairwise_mean, degree3_auc=degree3_mean
        ),
    }


def _evidence_text(dataset: str, diagnostic: dict[str, object]) -> str:
    return (
        f"Frozen PMLB structural-resolution case: {dataset}\n"
        f"PMLB source commit: {PMLB_COMMIT}\n"
        "Protocol: five fixed 96-row stratified training subsamples under the "
        "same discrete-classification scope.\n"
        "Structural diagnostic: matched sparse interaction probes with identical "
        f"regularization C={SPARSE_C}; degree two versus degree three.\n"
        f"Degree-two mean ROC-AUC: {diagnostic['pairwise_auc_mean']:.6f}.\n"
        f"Degree-three mean ROC-AUC: {diagnostic['degree3_auc_mean']:.6f}.\n"
        f"Mean higher-order gain: {diagnostic['gain_mean']:+.6f}.\n"
        f"Material gain threshold: {HIGHER_ORDER_GAIN_THRESHOLD:.2f}.\n"
        f"Observed higher-order state: {diagnostic['state']}."
    )


def build_reference(
    *, source_root: Path, base_reference_root: Path, output: Path
) -> dict[str, object]:
    source = source_root.expanduser().resolve()
    base = base_reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    _verify_pmlb(source)

    base_report = _load_json(base / "BUDGET_MATCHED_REFERENCE_BUILD.json")
    base_reference = _load_json(base / "reference_class_cases.json")
    base_prior = _load_json(base / "predictive_prior.json")
    if base_report.get("source_commit") != PMLB_COMMIT:
        raise ValueError("base reference does not use the frozen PMLB commit")
    if [row.get("factor_id") for row in base_reference.get("factors", [])] != ["P001"]:
        raise ValueError("base reference must contain exactly P001")
    prior_errors = validate_reference_class_predictive_prior(base_prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))

    destination.mkdir(parents=True)
    package = destination / "prior_package"
    shutil.copytree(base / "prior_package", package)
    evidence = _load_json(package / "evidence.json")
    evidence_sources = {
        str(row["source_id"]): row for row in evidence.get("sources", [])
    }
    cases_by_id = {
        str(row["case_id"]): row for row in base_reference["factors"][0]["cases"]
    }
    base_diagnostics = {
        str(row["case_id"]): row for row in base_report.get("diagnostics", [])
    }
    if set(base_diagnostics) != set(cases_by_id):
        raise ValueError("base build diagnostics do not match reference cases")

    diagnostics: list[dict[str, object]] = []
    evidence_rows = list(evidence.get("evidence", []))
    expected_seen: set[str] = set()
    for index, case_id in enumerate(sorted(cases_by_id), start=1):
        base_row = base_diagnostics[case_id]
        dataset = str(base_row["dataset"])
        expected_seen.add(dataset)
        dataset_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        if _sha256(dataset_path) != base_row["dataset_sha256"]:
            raise ValueError(f"PMLB dataset hash mismatch: {dataset}")
        diagnostic = diagnose_higher_order(dataset_path)
        source_id = str(cases_by_id[case_id]["source_id"])
        evidence_id = f"E{100 + index:03d}"
        parsed_path = package / "sources" / source_id / "parsed.md"
        existing = parsed_path.read_text(encoding="utf-8")
        text = _evidence_text(dataset, diagnostic)
        separator = "\n" if existing.endswith("\n") else "\n\n"
        character_start = len(existing + separator)
        parsed_path.write_text(
            existing + separator + text + "\n", encoding="utf-8", newline="\n"
        )
        locator = {
            "artifact": "parsed.md",
            "character_start": character_start,
            "character_end": character_start + len(text),
        }
        source_record_path = package / "sources" / source_id / "source.json"
        source_record = _load_json(source_record_path)
        source_record["sha256"] = _sha256(parsed_path)
        atomic_write_json(source_record_path, source_record)
        evidence_sources[source_id]["sha256"] = source_record["sha256"]
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "A prospectively fixed structural-resolution diagnostic "
                    f"produced higher-order state {diagnostic['state']}."
                ),
                "quote": text,
                "locator": locator,
                "task_relation": (
                    "Same frozen public n/p and discrete-classification regime."
                ),
                "route_implication": (
                    "Predicts structural resolution without prescribing a target "
                    "algorithm or feature subset."
                ),
                "limitations": [
                    "The diagnostic state does not identify a target algorithm or "
                    "feature subset."
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        diagnostics.append(
            {
                "base_case_id": case_id,
                "case_id": f"HO-{case_id}",
                "dataset": dataset,
                "dataset_sha256": base_row["dataset_sha256"],
                "source_id": source_id,
                "evidence_id": evidence_id,
                "source_group": source_group(dataset),
                "locator": locator,
                **diagnostic,
            }
        )
    if expected_seen != set(EXPECTED_DATASETS):
        raise ValueError("structural reference dataset set changed")

    evidence["sources"] = [evidence_sources[key] for key in sorted(evidence_sources)]
    evidence["evidence"] = evidence_rows
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )

    reference = augment_reference_cases(
        base_reference,
        evidence_snapshot_sha256=canonical_sha256(evidence),
        diagnostics=diagnostics,
    )
    case_contexts: dict[str, dict[str, object]] = {}
    case_groups: dict[str, str] = {}
    base_groups = base_report["case_source_groups"]
    for case_id in sorted(cases_by_id):
        case_contexts[case_id] = dict(CONTEXT)
        case_groups[case_id] = str(base_groups[case_id])
        case_contexts[f"HO-{case_id}"] = dict(CONTEXT)
        case_groups[f"HO-{case_id}"] = str(base_groups[case_id])
    matched, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts=case_contexts,
        required_context_fields=list(CONTEXT_FIELDS),
        factor_scope_context_fields={
            "P001": list(CONTEXT_FIELDS),
            "P002": list(CONTEXT_FIELDS),
        },
        case_source_groups=case_groups,
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    if audit["status"] != "admitted" or audit["admitted_factor_count"] != 2:
        raise ValueError("both structural factors must pass frozen admission")
    atomic_write_json(destination / "reference_class_cases.json", matched)
    atomic_write_json(destination / "predictive_prior.json", prior)
    atomic_write_json(destination / "task_conditioning_audit.json", audit)

    probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    report: dict[str, object] = {
        "contract_version": BUILD_CONTRACT,
        "status": "frozen_structural_reference_ready_before_new_target_tasks",
        "source_commit": PMLB_COMMIT,
        "source_url": PMLB_URL,
        "base_reference_sha256": _sha256(base / "reference_class_cases.json"),
        "base_predictive_prior_sha256": _sha256(base / "predictive_prior.json"),
        "diagnostic_contract": DIAGNOSTIC_CONTRACT,
        "higher_order_gain_threshold": HIGHER_ORDER_GAIN_THRESHOLD,
        "sparse_regularization_c": SPARSE_C,
        "factor_ids": ["P001", "P002"],
        "probability_true": probabilities,
        "factor_admission": audit["factor_admission"],
        "diagnostics": diagnostics,
        "reference_class_cases_sha256": canonical_sha256(matched),
        "predictive_prior_sha256": canonical_sha256(prior),
        "task_conditioning_audit_sha256": canonical_sha256(audit),
        "target_agent_calls_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(destination / "STRUCTURAL_REFERENCE_BUILD.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--base-reference-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_reference(
        source_root=args.source_root,
        base_reference_root=args.base_reference_root,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
