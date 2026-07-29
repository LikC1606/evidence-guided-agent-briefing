#!/usr/bin/env python3
"""Freeze the target-disjoint UCR reference prior and signal calibration for V15."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_ordered_shape_prior import _load_ts, _ordered_features
from scripts.egab_v15 import (
    V15_LIKELIHOOD_CALIBRATION_CONTRACT,
    compile_v15_reference_prior,
    validate_likelihood_calibration,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    validate_reference_class_cases,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_CONTRACTS = {
    "egab.ucr_predictive_v15_protocol.v1",
    "egab.ucr_predictive_v15_protocol.v2",
    "egab.ucr_predictive_v15_protocol.v3",
    "egab.ucr_predictive_v15_protocol.v4",
    "egab.ucr_predictive_v15_protocol.v5",
    "egab.ucr_predictive_v15_protocol.v6",
}
BUILD_CONTRACT = "egab.ucr_predictive_v15_reference_build.v1"
REFERENCE_TASK_ID = "egab-v15-ucr-reference-template"
BASE_FACTORS = ("P001", "P002")
CONTEXT = {
    "modality": "univariate_sequence",
    "target_kind": "binary_classification",
    "sequence_layout": "equal_length_ordered",
}
SCOPE_SCHEMA = {
    "contract_version": "egab.structured_task_scope.v1",
    "fields": {
        key: {
            "kind": "string",
            "match": "exact",
            "tolerance": None,
            "minimum_jaccard": None,
        }
        for key in CONTEXT
    },
}


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    record_id: int


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _load_protocol(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if payload.get("contract_version") == "egab.ucr_predictive_v15_protocol.v1":
        return payload
    base_name = payload.get("base_protocol_path")
    base_hash = payload.get("base_protocol_sha256")
    if not isinstance(base_name, str) or not isinstance(base_hash, str):
        raise ValueError("UCR V15 protocol v2 base binding is invalid")
    base_path = path.parent / base_name
    if not base_path.is_file() or _sha256(base_path) != base_hash:
        raise ValueError("UCR V15 protocol v2 base hash mismatch")
    base = _load_protocol(base_path)
    effective = {**base, **payload}
    effective["base_protocol_effective_sha256"] = canonical_sha256(base)
    return effective


def _specs(rows: object, *, field: str) -> tuple[DatasetSpec, ...]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"protocol {field} must be a non-empty list")
    specs: list[DatasetSpec] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"dataset", "zenodo_record_id"}:
            raise ValueError(f"protocol {field} row is invalid")
        name = row.get("dataset")
        record_id = row.get("zenodo_record_id")
        if not isinstance(name, str) or not name or type(record_id) is not int:
            raise ValueError(f"protocol {field} identity is invalid")
        specs.append(DatasetSpec(name, record_id))
    if len({row.name for row in specs}) != len(specs):
        raise ValueError(f"protocol {field} repeats a dataset")
    return tuple(specs)


def validate_protocol(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in PROTOCOL_CONTRACTS:
        return ["invalid UCR V15 protocol contract"]
    errors: list[str] = []
    if payload.get("status") != "frozen_before_target_profile_or_target_agent_call":
        errors.append("UCR V15 protocol was not frozen before target access")
    experiment = payload.get("experiment")
    if not isinstance(experiment, dict) or any(
        experiment.get(field) is not False
        for field in ("target_profile_seen", "target_outcomes_seen", "treatment_outcomes_seen")
    ):
        errors.append("UCR V15 protocol contains target information")
    try:
        references = _specs(payload.get("reference_datasets"), field="reference_datasets")
        calibration = _specs(payload.get("calibration_datasets"), field="calibration_datasets")
        if {row.name for row in references} & {row.name for row in calibration}:
            errors.append("reference and calibration datasets overlap")
    except ValueError as exc:
        errors.append(str(exc))
    factors = payload.get("factors")
    factor_ids = (
        tuple(str(row.get("factor_id")) for row in factors if isinstance(row, dict))
        if isinstance(factors, list)
        else ()
    )
    expected = BASE_FACTORS + (
        ("P003",)
        if payload.get("contract_version") in {
            "egab.ucr_predictive_v15_protocol.v2",
            "egab.ucr_predictive_v15_protocol.v3",
            "egab.ucr_predictive_v15_protocol.v4",
            "egab.ucr_predictive_v15_protocol.v5",
            "egab.ucr_predictive_v15_protocol.v6",
        }
        else ()
    )
    if factor_ids != expected:
        errors.append(f"UCR V15 protocol factor order must be {','.join(expected)}")
    elif any(float(row.get("material_gain_threshold", -1.0)) != 0.03 for row in factors):
        errors.append("UCR V15 factor thresholds must remain 0.03")
    selection = payload.get("target_selection")
    exclusions = selection.get("exclusions") if isinstance(selection, dict) else None
    if not isinstance(exclusions, list) or len(exclusions) != len(set(exclusions)):
        errors.append("UCR V15 target exclusions are invalid")
    else:
        source_names = {
            str(row.get("dataset"))
            for field in ("reference_datasets", "calibration_datasets")
            for row in payload.get(field, [])
            if isinstance(row, dict)
        }
        if not source_names.issubset(set(exclusions)):
            errors.append("UCR V15 target exclusions omit a source dataset")
    return errors


def _find_pair(roots: Iterable[Path], spec: DatasetSpec) -> tuple[Path, Path]:
    for root in roots:
        directory = root.expanduser().resolve() / spec.name
        train = directory / f"{spec.name}_TRAIN.ts"
        test = directory / f"{spec.name}_TEST.ts"
        if train.is_file() and test.is_file():
            return train, test
    raise FileNotFoundError(f"UCR source pair not found: {spec.name}")


def _load_pair(
    roots: Iterable[Path], spec: DatasetSpec
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    train_path, test_path = _find_pair(roots, spec)
    train_x, train_labels, train_meta = _load_ts(train_path)
    test_x, test_labels, test_meta = _load_ts(test_path)
    classes = sorted(set(train_labels) | set(test_labels))
    if len(classes) != 2 or set(train_labels) != set(test_labels):
        raise ValueError(f"binary matched-class UCR source required: {spec.name}")
    if train_x.shape[1] != test_x.shape[1]:
        raise ValueError(f"train/test sequence length mismatch: {spec.name}")
    mapping = {label: index for index, label in enumerate(classes)}
    train_y = np.asarray([mapping[label] for label in train_labels], dtype=int)
    test_y = np.asarray([mapping[label] for label in test_labels], dtype=int)
    identity = {
        "dataset": spec.name,
        "zenodo_record_id": spec.record_id,
        "train_sha256": _sha256(train_path),
        "test_sha256": _sha256(test_path),
        "train_rows": len(train_x),
        "test_rows": len(test_x),
        "series_length": int(train_x.shape[1]),
        "class_labels": classes,
        "train_metadata": train_meta,
        "test_metadata": test_meta,
    }
    return train_x, train_y, test_x, test_y, identity


def _logistic() -> Any:
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=5000, random_state=0, class_weight="balanced"),
    )


def _l2_logistic(c_value: float) -> Any:
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=c_value,
            max_iter=5000,
            random_state=0,
            class_weight="balanced",
        ),
    )


def _rbf_svc() -> Any:
    return make_pipeline(
        StandardScaler(),
        SVC(C=1.0, gamma="scale", class_weight="balanced"),
    )


def _score(model: Any, train_x: np.ndarray, train_y: np.ndarray, test_x: np.ndarray) -> np.ndarray:
    fitted = clone(model).fit(train_x, train_y)
    if hasattr(fitted, "predict_proba"):
        return np.asarray(fitted.predict_proba(test_x)[:, 1], dtype=float)
    return np.asarray(fitted.decision_function(test_x), dtype=float)


def _test_auc(
    model: Any,
    train_x: np.ndarray,
    train_y: np.ndarray,
    test_x: np.ndarray,
    test_y: np.ndarray,
) -> float:
    return float(roc_auc_score(test_y, _score(model, train_x, train_y, test_x)))


def _cv_auc(model: Any, values: np.ndarray, target: np.ndarray, *, seed: int, maximum_splits: int) -> float:
    counts = np.bincount(target, minlength=2)
    split_count = min(maximum_splits, int(counts.min()))
    if split_count < 2:
        raise ValueError("stratified calibration requires at least two rows per class")
    predictions = np.empty(len(target), dtype=float)
    splitter = StratifiedKFold(n_splits=split_count, shuffle=True, random_state=seed)
    for train, validation in splitter.split(values, target):
        predictions[validation] = _score(model, values[train], target[train], values[validation])
    return float(roc_auc_score(target, predictions))


def diagnose_arrays(
    train_x: np.ndarray,
    train_y: np.ndarray,
    test_x: np.ndarray,
    test_y: np.ndarray,
    *,
    cv_seed: int = 1515,
    maximum_splits: int = 5,
) -> dict[str, dict[str, object]]:
    raw_test = _test_auc(_logistic(), train_x, train_y, test_x, test_y)
    ordered_test = _test_auc(
        _logistic(), _ordered_features(train_x), train_y, _ordered_features(test_x), test_y
    )
    rbf_test = _test_auc(_rbf_svc(), train_x, train_y, test_x, test_y)
    weak_l2_test = _test_auc(_l2_logistic(1_000_000.0), train_x, train_y, test_x, test_y)
    strong_l2_test = _test_auc(_l2_logistic(0.1), train_x, train_y, test_x, test_y)
    raw_cv = _cv_auc(_logistic(), train_x, train_y, seed=cv_seed, maximum_splits=maximum_splits)
    ordered_cv = _cv_auc(
        _logistic(), _ordered_features(train_x), train_y, seed=cv_seed, maximum_splits=maximum_splits
    )
    rbf_cv = _cv_auc(_rbf_svc(), train_x, train_y, seed=cv_seed, maximum_splits=maximum_splits)
    rows: dict[str, dict[str, object]] = {}
    for factor_id, state_score, signal_score, state_protocol, signal_protocol in (
        (
            "P001", ordered_test, ordered_cv,
            "official_train_test_raw_additive_vs_level_relative_ordered_summary_v1",
            "official_train_stratified_cv_raw_additive_vs_level_relative_ordered_summary_v1",
        ),
        (
            "P002", rbf_test, rbf_cv,
            "official_train_test_logistic_vs_rbf_svc_v1",
            "official_train_stratified_cv_logistic_vs_rbf_svc_v1",
        ),
    ):
        state_gain = state_score - raw_test
        signal_gain = signal_score - raw_cv
        rows[factor_id] = {
            "state_protocol": state_protocol,
            "signal_protocol": signal_protocol,
            "metric": "roc_auc",
            "baseline_test_auc": round(raw_test, 12),
            "factor_test_auc": round(state_score, 12),
            "state_gain": round(state_gain, 12),
            "state": "true" if state_gain >= 0.03 else "false",
            "baseline_cv_auc": round(raw_cv, 12),
            "factor_cv_auc": round(signal_score, 12),
            "signal_gain": round(signal_gain, 12),
            "signal_present": bool(signal_gain >= 0.03),
            "material_gain_threshold": 0.03,
        }
    regularization_gain = strong_l2_test - weak_l2_test
    sample_ratio = float(len(train_x) / train_x.shape[1])
    rows["P003"] = {
        "state_protocol": "official_train_test_weak_vs_strong_l2_logistic_v1",
        "signal_protocol": "official_train_sample_to_coordinate_ratio_below_2_v1",
        "metric": "roc_auc",
        "baseline_test_auc": round(weak_l2_test, 12),
        "factor_test_auc": round(strong_l2_test, 12),
        "state_gain": round(regularization_gain, 12),
        "state": "true" if regularization_gain >= 0.03 else "false",
        "sample_to_coordinate_ratio": round(sample_ratio, 12),
        "signal_present": bool(sample_ratio < 2.0),
        "material_gain_threshold": 0.03,
    }
    return rows


def _diagnose(
    roots: Iterable[Path],
    spec: DatasetSpec,
    *,
    with_signal: bool,
    factor_ids: tuple[str, ...],
) -> dict[str, Any]:
    train_x, train_y, test_x, test_y, identity = _load_pair(roots, spec)
    diagnostics = {
        factor_id: row
        for factor_id, row in diagnose_arrays(train_x, train_y, test_x, test_y).items()
        if factor_id in factor_ids
    }
    if not with_signal:
        diagnostics = {
            factor_id: {
                key: value
                for key, value in row.items()
                if key not in {
                    "baseline_cv_auc", "factor_cv_auc", "signal_gain",
                    "signal_present", "signal_protocol", "sample_to_coordinate_ratio",
                }
            }
            for factor_id, row in diagnostics.items()
        }
    return {**identity, "factors": diagnostics}


def _factor_contract(factor_id: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    if factor_id == "P001":
        return {
            "factor_id": factor_id,
            "factor_type": "mechanism",
            "question": "Do level-relative ordered summaries expose class signal beyond an additive model on raw coordinates?",
            "state_true": "Level-relative ordered summaries have material predictive utility.",
            "state_false": "Raw coordinates are competitive with level-relative ordered summaries.",
            "observable_if_true": "A fixed ordered-summary diagnostic gains at least 0.03 ROC-AUC over raw additive scoring.",
            "observable_if_false": "The same diagnostic gains less than 0.03 ROC-AUC.",
            "scope_conditions": ["Binary equal-length univariate sequence classification.", "Feature order is preserved."],
            "cases": cases,
        }
    if factor_id == "P002":
        return {
            "factor_id": factor_id,
            "factor_type": "mechanism",
            "question": "Does nonlinear raw-coordinate geometry expose class signal beyond an additive linear boundary?",
            "state_true": "A nonlinear raw-coordinate boundary has material predictive utility.",
            "state_false": "An additive linear boundary is competitive on raw coordinates.",
            "observable_if_true": "A fixed RBF diagnostic gains at least 0.03 ROC-AUC over logistic scoring.",
            "observable_if_false": "The same diagnostic gains less than 0.03 ROC-AUC.",
            "scope_conditions": ["Binary equal-length univariate sequence classification.", "Raw coordinates are available."],
            "cases": cases,
        }
    return {
        "factor_id": factor_id,
        "factor_type": "assumption",
        "question": "Is variance control materially useful in the low-label raw-coordinate regime?",
        "state_true": "Strong L2 variance control has material predictive utility.",
        "state_false": "Near-unregularized raw-coordinate fitting is competitive.",
        "observable_if_true": "Strong L2 logistic gains at least 0.03 ROC-AUC over weak L2 logistic.",
        "observable_if_false": "The same strong-regularization diagnostic gains less than 0.03 ROC-AUC.",
        "scope_conditions": ["Binary equal-length univariate sequence classification.", "Training labels and raw coordinates are limited."],
        "cases": cases,
    }


def _build_evidence(
    output: Path,
    diagnostics: list[dict[str, Any]],
    *,
    factor_ids: tuple[str, ...],
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    package = output / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    factor_cases = {factor_id: [] for factor_id in factor_ids}
    for index, diagnostic in enumerate(diagnostics, start=1):
        source_id = f"S{index:03d}"
        source_root = package / "sources" / source_id
        source_root.mkdir(parents=True)
        lines = [
            f"Frozen non-target UCR reference case: {diagnostic['dataset']}",
            f"Zenodo record: {diagnostic['zenodo_record_id']}",
            f"Train file SHA256: {diagnostic['train_sha256']}",
            f"Test file SHA256: {diagnostic['test_sha256']}",
            f"Official rows: {diagnostic['train_rows']} train, {diagnostic['test_rows']} test.",
            f"Ordered sequence length: {diagnostic['series_length']}",
        ]
        for factor_id in factor_ids:
            row = diagnostic["factors"][factor_id]
            lines.extend(
                [
                    f"{factor_id} diagnostic: {row['state_protocol']}",
                    f"{factor_id} baseline ROC-AUC: {row['baseline_test_auc']:.6f}",
                    f"{factor_id} factor ROC-AUC: {row['factor_test_auc']:.6f}",
                    f"{factor_id} gain: {row['state_gain']:+.6f}",
                    f"{factor_id} observed state: {row['state']}",
                ]
            )
        text = "\n".join(lines) + "\n"
        parsed = source_root / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        sources.append(
            {
                "source_id": source_id,
                "status": "retained",
                "title": str(diagnostic["dataset"]),
                "url": f"https://zenodo.org/records/{diagnostic['zenodo_record_id']}",
                "acquisition_kind": "independent_benchmark_diagnostic",
                "parsed_artifact": "parsed.md",
                "sha256": _sha256(parsed),
            }
        )
        locator = {"artifact": "parsed.md", "character_start": 0, "character_end": len(text)}
        for factor_id in factor_ids:
            row = diagnostic["factors"][factor_id]
            evidence_id = f"E{index:03d}-{factor_id}"
            evidence_rows.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "evidence_kind": "fact",
                    "claim": f"The frozen {factor_id} diagnostic produced state {row['state']}.",
                    "quote": text.rstrip(),
                    "locator": locator,
                    "confidence": "high",
                    "review_status": "accepted",
                    "task_relation": "Target-disjoint UCR reference case frozen before target access.",
                    "route_implication": "Describes a task property without selecting a candidate method.",
                    "limitations": ["The fixed diagnostic is a finite-sample proxy.", "Sequence domains and sample sizes vary."],
                }
            )
            factor_cases[factor_id].append(
                {
                    "case_id": f"{factor_id}-R{index:02d}",
                    "state": row["state"],
                    "source_id": source_id,
                    "evidence_id": evidence_id,
                    "context_match": True,
                    "explicit_support": True,
                    "locator": locator,
                }
            )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(package / "evidence_store.json", build_local_evidence_store(package, evidence))
    return evidence, factor_cases


def build_reference(
    *, protocol_path: Path, source_roots: Iterable[Path], output: Path
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    protocol_file = protocol_path.expanduser().resolve()
    protocol = _load_protocol(protocol_file)
    protocol_errors = validate_protocol(protocol)
    if protocol_errors:
        raise ValueError("; ".join(protocol_errors))
    roots = tuple(Path(root) for root in source_roots)
    references = _specs(protocol["reference_datasets"], field="reference_datasets")
    calibration_specs = _specs(protocol["calibration_datasets"], field="calibration_datasets")
    factor_ids = tuple(str(row["factor_id"]) for row in protocol["factors"])
    destination.mkdir(parents=True)
    reference_diagnostics = [
        _diagnose(roots, spec, with_signal=False, factor_ids=factor_ids)
        for spec in references
    ]
    calibration_diagnostics = [
        _diagnose(roots, spec, with_signal=True, factor_ids=factor_ids)
        for spec in calibration_specs
    ]
    evidence, cases = _build_evidence(
        destination, reference_diagnostics, factor_ids=factor_ids
    )
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": REFERENCE_TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": dict(CONTEXT),
        "reference_class_rule": "Eight target-disjoint UCR datasets evaluated by two diagnostics frozen before target access.",
        "factors": [_factor_contract(factor_id, cases[factor_id]) for factor_id in factor_ids],
    }
    reference_errors = validate_reference_class_cases(reference)
    reference_errors.extend(validate_reference_evidence_bindings(reference, evidence))
    if reference_errors:
        raise ValueError("; ".join(reference_errors))
    case_contexts = {
        case["case_id"]: dict(CONTEXT)
        for factor in reference["factors"]
        for case in factor["cases"]
    }
    source_families = {
        case["case_id"]: str(reference_diagnostics[index]["dataset"])
        for factor in reference["factors"]
        for index, case in enumerate(factor["cases"])
    }
    matched, prior, scope_audit = compile_v15_reference_prior(
        reference,
        target_context=dict(CONTEXT),
        case_contexts=case_contexts,
        case_source_families=source_families,
        scope_schema=SCOPE_SCHEMA,
    )
    admitted_factor_ids = tuple(scope_audit["factor_admission"]["admitted_factor_ids"])
    calibration = {
        "contract_version": V15_LIKELIHOOD_CALIBRATION_CONTRACT,
        "calibration_id": "ucr-visible-signal-v1",
        "frozen_before_target_profile": True,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "entries": [
            {
                "calibration_entry_id": f"CAL-{factor_id}",
                "factor_id": factor_id,
                "likelihood_model": "beta_binomial_binary_signal",
                "signal_definition": {
                    "profile_field": f"factor_signals.{factor_id}.signal_present",
                    "operator": "equals",
                    "reference_value": True,
                },
                "cases": [
                    {
                        "case_id": f"{factor_id}-C{index:02d}",
                        "source_family": str(row["dataset"]),
                        "state": row["factors"][factor_id]["state"],
                        "signal_present": row["factors"][factor_id]["signal_present"],
                    }
                    for index, row in enumerate(calibration_diagnostics, start=1)
                ],
            }
            for factor_id in admitted_factor_ids
        ],
    }
    calibration_errors = validate_likelihood_calibration(calibration)
    factor_admission = scope_audit["factor_admission"]
    ready = prior["informative_factor_count"] >= 2 and not calibration_errors
    audit = {
        "contract_version": BUILD_CONTRACT,
        "status": "ready" if ready else "rejected",
        "protocol_path": str(protocol_file),
        "protocol_sha256": _sha256(protocol_file),
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "reference_dataset_count": len(reference_diagnostics),
        "calibration_dataset_count": len(calibration_diagnostics),
        "informative_factor_count": prior["informative_factor_count"],
        "factor_admission": factor_admission,
        "calibration_errors": calibration_errors,
        "reference_diagnostics": reference_diagnostics,
        "calibration_diagnostics": calibration_diagnostics,
    }
    atomic_write_json(destination / "reference_class_cases.json", matched)
    atomic_write_json(destination / "predictive_prior.json", prior)
    atomic_write_json(destination / "scope_audit.json", scope_audit)
    atomic_write_json(destination / "scope_schema.json", SCOPE_SCHEMA)
    atomic_write_json(destination / "case_contexts.json", case_contexts)
    atomic_write_json(destination / "case_source_families.json", source_families)
    atomic_write_json(destination / "likelihood_calibration.json", calibration)
    atomic_write_json(destination / "REFERENCE_BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    audit = build_reference(
        protocol_path=args.protocol,
        source_roots=args.source_root,
        output=args.output,
    )
    print(json.dumps(audit, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if audit["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
