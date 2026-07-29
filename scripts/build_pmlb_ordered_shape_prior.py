#!/usr/bin/env python3
"""Build a non-target UCR reference prior for ordered-shape PMLB tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


GAIN_THRESHOLD = 0.03
FACTOR_ID = "P001"
ZENODO_URL = "https://zenodo.org/records/{record_id}"


@dataclass(frozen=True)
class UCRSpec:
    name: str
    record_id: int


# Frozen before any reference diagnostic was evaluated on 2026-07-24.
REFERENCE_DATASETS = (
    UCRSpec("GunPoint", 11191244),
    UCRSpec("ECG200", 11186675),
    UCRSpec("ItalyPowerDemand", 11197656),
    UCRSpec("TwoLeadECG", 11198352),
    UCRSpec("SonyAIBORobotSurface1", 11198277),
    UCRSpec("BeetleFly", 11185218),
    UCRSpec("Wafer", 11198387),
    UCRSpec("MoteStrain", 11197817),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _load_ts(path: Path) -> tuple[np.ndarray, list[str], dict[str, str]]:
    metadata: dict[str, str] = {}
    rows: list[list[float]] = []
    labels: list[str] = []
    in_data = False
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not in_data:
            if line.lower() == "@data":
                in_data = True
                continue
            if line.startswith("@"):
                key, _, value = line[1:].partition(" ")
                metadata[key.lower()] = value.strip()
            continue
        values_text, separator, label = line.rpartition(":")
        if not separator or not label.strip():
            raise ValueError(f"invalid UEA row in {path.name}")
        if "?" in values_text:
            raise ValueError(f"missing values are unsupported: {path.name}")
        rows.append([float(value) for value in values_text.split(",")])
        labels.append(label.strip())
    if not in_data or not rows or len(set(map(len, rows))) != 1:
        raise ValueError(f"expected non-empty equal-length UEA data: {path.name}")
    if metadata.get("timestamps", "false").lower() != "false":
        raise ValueError(f"timestamped UEA data are unsupported: {path.name}")
    if metadata.get("univariate", "true").lower() != "true":
        raise ValueError(f"multivariate UEA data are unsupported: {path.name}")
    return np.asarray(rows, dtype=float), labels, metadata


def _load_pair(root: Path, spec: UCRSpec) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    directory = root / spec.name
    train_path = directory / f"{spec.name}_TRAIN.ts"
    test_path = directory / f"{spec.name}_TEST.ts"
    train_x, train_labels, train_meta = _load_ts(train_path)
    test_x, test_labels, test_meta = _load_ts(test_path)
    classes = sorted(set(train_labels) | set(test_labels))
    if len(classes) != 2:
        raise ValueError(f"binary reference task required: {spec.name}")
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
        "series_length": train_x.shape[1],
        "class_labels": classes,
        "train_metadata": train_meta,
        "test_metadata": test_meta,
    }
    return train_x, train_y, test_x, test_y, identity


def _ordered_features(values: np.ndarray) -> np.ndarray:
    if values.ndim != 2 or values.shape[1] < 10:
        raise ValueError("ordered feature diagnostic requires at least 10 coordinates")
    width = max(1, min(10, values.shape[1] // 10))
    edge = np.median(
        np.concatenate((values[:, :width], values[:, -width:]), axis=1), axis=1
    )
    centered = values - edge[:, None]
    first = np.diff(centered, axis=1)
    second = np.diff(centered, n=2, axis=1)
    length = float(values.shape[1] - 1)

    blocks = np.array_split(np.arange(values.shape[1]), 10)
    block_means = np.column_stack([centered[:, block].mean(axis=1) for block in blocks])
    block_stds = np.column_stack([centered[:, block].std(axis=1) for block in blocks])

    summaries = np.column_stack(
        (
            centered.max(axis=1),
            centered.min(axis=1),
            centered.max(axis=1) + centered.min(axis=1),
            centered.max(axis=1) - centered.min(axis=1),
            centered.mean(axis=1),
            centered.std(axis=1),
            np.argmax(centered, axis=1) / length,
            np.argmin(centered, axis=1) / length,
            np.maximum(centered, 0.0).mean(axis=1),
            np.minimum(centered, 0.0).mean(axis=1),
            first.mean(axis=1),
            first.std(axis=1),
            first.max(axis=1),
            first.min(axis=1),
            second.mean(axis=1),
            second.std(axis=1),
            second.max(axis=1),
            second.min(axis=1),
        )
    )
    return np.column_stack((summaries, block_means, block_stds))


def _auc(train_x: np.ndarray, train_y: np.ndarray, test_x: np.ndarray, test_y: np.ndarray) -> float:
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=5000, random_state=0, class_weight="balanced"),
    )
    model.fit(train_x, train_y)
    return float(roc_auc_score(test_y, model.predict_proba(test_x)[:, 1]))


def _diagnose(root: Path, spec: UCRSpec) -> dict[str, Any]:
    train_x, train_y, test_x, test_y, identity = _load_pair(root, spec)
    raw_auc = _auc(train_x, train_y, test_x, test_y)
    ordered_auc = _auc(
        _ordered_features(train_x), train_y, _ordered_features(test_x), test_y
    )
    gain = ordered_auc - raw_auc
    return {
        **identity,
        "protocol": "official_train_test_raw_additive_vs_level_relative_ordered_summary_v1",
        "metric": "roc_auc",
        "raw_additive_auc": round(raw_auc, 12),
        "ordered_summary_auc": round(ordered_auc, 12),
        "ordered_summary_gain": round(gain, 12),
        "material_gain_threshold": GAIN_THRESHOLD,
        "state": "true" if gain >= GAIN_THRESHOLD else "false",
    }


def _build_task_package(
    *, task_root: Path, task_id: str, diagnostics: list[dict[str, Any]]
) -> dict[str, Any]:
    package = task_root / "prior_package"
    if package.exists():
        raise FileExistsError(package)
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    for index, diagnostic in enumerate(diagnostics, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        state = str(diagnostic["state"])
        source_directory = package / "sources" / source_id
        source_directory.mkdir(parents=True)
        text = (
            f"Frozen non-target UCR reference case: {diagnostic['dataset']}\n"
            f"Zenodo record: {diagnostic['zenodo_record_id']}\n"
            f"Train file SHA256: {diagnostic['train_sha256']}\n"
            f"Test file SHA256: {diagnostic['test_sha256']}\n"
            f"Official rows: {diagnostic['train_rows']} train, {diagnostic['test_rows']} test.\n"
            f"Ordered sequence length: {diagnostic['series_length']}\n"
            f"Frozen diagnostic: {diagnostic['protocol']}\n"
            f"Raw additive ROC-AUC: {diagnostic['raw_additive_auc']:.6f}\n"
            f"Level-relative ordered-summary ROC-AUC: {diagnostic['ordered_summary_auc']:.6f}\n"
            f"Ordered-summary gain: {diagnostic['ordered_summary_gain']:+.6f}\n"
            f"Material gain threshold: {GAIN_THRESHOLD:.2f}\n"
            f"Observed binary state: {state}\n"
        )
        parsed = source_directory / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_benchmark_diagnostic",
            "title": str(diagnostic["dataset"]),
            "url": ZENODO_URL.format(record_id=diagnostic["zenodo_record_id"]),
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(record)
        atomic_write_json(source_directory / "source.json", record)
        locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(text.rstrip("\n")),
        }
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "The fixed ordered-summary diagnostic did"
                    + (" " if state == "true" else " not ")
                    + "show a material held-out gain over the raw additive probe."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Non-target fixed-length univariate binary sequence classification "
                    "case selected before diagnostic outcomes were observed."
                ),
                "route_implication": (
                    "Predicts whether ordered level-relative shape is active without "
                    "selecting an implementation."
                ),
                "limitations": [
                    "The fixed compact diagnostic is a proxy for ordered-shape utility.",
                    "Official train sizes and sequence domains vary across cases.",
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": f"RC-{index:03d}",
                "state": state,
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
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": task_id,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "anonymous low-label numeric vector classification",
            "rows": "121 labeled rows",
            "feature_count": "100 ordered numeric coordinates",
            "feature_type": "fixed-length univariate sequence",
            "target_count": 2,
        },
        "reference_class_rule": (
            "Eight non-target, public UCR binary fixed-length univariate sequence "
            "datasets frozen before diagnostics. A case is true iff one fixed "
            "level-relative ordered-summary logistic diagnostic exceeds the raw "
            "additive logistic diagnostic by at least 0.03 official-test ROC-AUC."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Does the task's coordinate order encode a level-relative global "
                    "excursion shape that carries class information?"
                ),
                "state_true": (
                    "Treat the 100 coordinates as one ordered trace: the contrast "
                    "between upward and downward excursions relative to the record's "
                    "boundary level, including relative extrema, is class-relevant."
                ),
                "state_false": (
                    "Treat the 100 coordinates as an ordinary numeric vector: adjacency "
                    "and level-relative excursion summaries are not reliably class-relevant."
                ),
                "observable_if_true": (
                    "A fixed level-relative ordered-shape diagnostic improves held-out "
                    "ROC-AUC over a raw additive diagnostic by at least 0.03."
                ),
                "observable_if_false": (
                    "The same ordered-shape diagnostic improves held-out ROC-AUC by less "
                    "than 0.03."
                ),
                "scope_conditions": [
                    "Binary classification from one fixed-length numeric sequence per row.",
                    "The visible feature order is preserved and labels are limited.",
                    "Target datasets and all target-agent outcomes are excluded from reference labels.",
                ],
                "cases": cases,
            }
        ],
    }
    errors = validate_reference_evidence_bindings(reference, evidence)
    if errors:
        raise ValueError("; ".join(errors))
    compiled = compile_reference_class_predictive_prior(reference)
    atomic_write_json(task_root / "reference_class_cases.json", reference)
    atomic_write_json(task_root / "predictive_prior_preview.json", compiled)
    return compiled


def build_prior(*, suite_root: Path, source_root: Path, output: Path) -> dict[str, Any]:
    suite = suite_root.expanduser().resolve()
    source = source_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    decision_path = suite / "NATIVE_HEADROOM_DECISION.json"
    decision = _load_json(decision_path)
    if decision.get("status") != "admitted" or decision.get(
        "treatment_generation_allowed"
    ) is not True:
        raise ValueError("ordered-shape prior is blocked by the Native headroom gate")
    if decision.get("treatment_outcomes_seen") is not False:
        raise ValueError("prior must be built before treatment outcomes")
    suite_manifest = _load_json(suite / "SUITE_MANIFEST.json")
    task_ids = [str(value) for value in suite_manifest.get("task_ids", [])]
    if len(task_ids) != 2:
        raise ValueError("ordered-shape prior requires exactly two frozen tasks")

    diagnostics = [_diagnose(source, spec) for spec in REFERENCE_DATASETS]
    compiled = [
        _build_task_package(
            task_root=suite / task_id, task_id=task_id, diagnostics=diagnostics
        )
        for task_id in task_ids
    ]
    probabilities = {
        float(prior["factors"][0]["probability_true"]) for prior in compiled
    }
    readiness = {str(prior["prior_readiness"]) for prior in compiled}
    if len(probabilities) != 1 or len(readiness) != 1:
        raise ValueError("ordered-shape task priors disagree")
    probability = next(iter(probabilities))
    status = "ready" if readiness == {"ready"} else "abstain"
    manifest = {
        "contract_version": "egab.pmlb_ordered_shape_prior_build.v1",
        "status": status,
        "source_suite_manifest_sha256": _sha256(suite / "SUITE_MANIFEST.json"),
        "source_headroom_decision_sha256": _sha256(decision_path),
        "reference_list_frozen_before_diagnostics": True,
        "target_datasets_excluded": True,
        "target_agent_outcomes_excluded": True,
        "task_ids": task_ids,
        "factor_id": FACTOR_ID,
        "gain_threshold": GAIN_THRESHOLD,
        "reference_prior_probability": probability,
        "matched_true_count": compiled[0]["factors"][0]["matched_true_count"],
        "matched_false_count": compiled[0]["factors"][0]["matched_false_count"],
        "reference_datasets": [spec.name for spec in REFERENCE_DATASETS],
        "diagnostics": diagnostics,
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
    }
    atomic_write_json(destination, manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_prior(
        suite_root=args.suite_root, source_root=args.source_root, output=args.output
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
