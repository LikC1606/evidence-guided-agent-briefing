#!/usr/bin/env python3
"""Build a source-conditioned V14 signal-structure prior for UCI HAR tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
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
from scripts.source_conditioned_predictive_prior import condition_predictive_prior
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


GAIN_THRESHOLD = 0.03
FACTOR_ID = "P001"
TARGET_SOURCE_ID = "S009"
TARGET_EVIDENCE_ID = "E009"
TARGET_SNAPSHOT_SHA256 = (
    "6d1945bc403b99f0e54a8f8c8e81958adc16d14a361bf2dd7fa56f3d35a9a799"
)
TARGET_PAGE_URL = (
    "https://archive.ics.uci.edu/dataset/240/"
    "human+activity+recognition+using+smartphones"
)
TARGET_DOI = "10.24432/C54S4K"
SENSITIVITY_LOWER_BOUND = 0.9
FALSE_POSITIVE_UPPER_BOUND = 0.1
ZENODO_URL = "https://zenodo.org/records/{record_id}"


@dataclass(frozen=True)
class UCRSpec:
    name: str
    record_id: int


# This non-target list was frozen for the preceding V14 reference-class study
# before the signal-dynamics diagnostic below was evaluated.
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
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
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
        if not separator or not label.strip() or "?" in values_text:
            raise ValueError(f"invalid UEA row: {path}")
        rows.append([float(value) for value in values_text.split(",")])
        labels.append(label.strip())
    if not in_data or not rows or len(set(map(len, rows))) != 1:
        raise ValueError(f"expected non-empty equal-length UEA data: {path}")
    if metadata.get("timestamps", "false").lower() != "false":
        raise ValueError(f"timestamped UEA data are unsupported: {path}")
    if metadata.get("univariate", "true").lower() != "true":
        raise ValueError(f"univariate UCR reference required: {path}")
    return np.asarray(rows, dtype=float), labels, metadata


def _load_pair(
    root: Path, spec: UCRSpec
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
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


def signal_dynamics_features(values: np.ndarray) -> np.ndarray:
    """Fixed compact summaries that require sequence order and sampling geometry."""
    if values.ndim != 2 or values.shape[1] < 16:
        raise ValueError("signal diagnostic requires at least 16 ordered samples")
    centered = values - values.mean(axis=1, keepdims=True)
    scale = centered.std(axis=1, keepdims=True)
    normalized = centered / np.where(scale > 1e-12, scale, 1.0)
    first = np.diff(normalized, axis=1)
    second = np.diff(normalized, n=2, axis=1)
    spectrum = np.abs(np.fft.rfft(normalized, axis=1))[:, 1:]
    power = spectrum**2
    power_total = power.sum(axis=1, keepdims=True)
    normalized_power = power / np.where(power_total > 1e-12, power_total, 1.0)
    frequencies = np.arange(1, power.shape[1] + 1, dtype=float)
    centroid = (normalized_power * frequencies[None, :]).sum(axis=1)
    entropy = -(
        normalized_power * np.log(np.maximum(normalized_power, 1e-12))
    ).sum(axis=1)
    dominant = np.argmax(power, axis=1).astype(float) + 1.0
    bands = np.array_split(np.arange(power.shape[1]), min(6, power.shape[1]))
    band_power = np.column_stack(
        [normalized_power[:, indices].sum(axis=1) for indices in bands]
    )
    blocks = np.array_split(np.arange(values.shape[1]), 8)
    block_mean = np.column_stack(
        [normalized[:, indices].mean(axis=1) for indices in blocks]
    )
    block_std = np.column_stack(
        [normalized[:, indices].std(axis=1) for indices in blocks]
    )
    autocorrelation = []
    for lag in (1, 2, 4, 8):
        if lag >= values.shape[1]:
            autocorrelation.append(np.zeros(len(values)))
        else:
            autocorrelation.append(
                (normalized[:, :-lag] * normalized[:, lag:]).mean(axis=1)
            )
    summaries = np.column_stack(
        (
            values.mean(axis=1),
            values.std(axis=1),
            np.sqrt(np.mean(values**2, axis=1)),
            np.ptp(values, axis=1),
            np.quantile(values, 0.25, axis=1),
            np.quantile(values, 0.5, axis=1),
            np.quantile(values, 0.75, axis=1),
            first.mean(axis=1),
            first.std(axis=1),
            np.abs(first).mean(axis=1),
            second.mean(axis=1),
            second.std(axis=1),
            centroid,
            entropy,
            dominant,
            *autocorrelation,
        )
    )
    return np.column_stack((summaries, block_mean, block_std, band_power))


def _auc(
    train_x: np.ndarray,
    train_y: np.ndarray,
    test_x: np.ndarray,
    test_y: np.ndarray,
) -> float:
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=5000, random_state=0, class_weight="balanced"),
    )
    model.fit(train_x, train_y)
    return float(roc_auc_score(test_y, model.predict_proba(test_x)[:, 1]))


def _diagnose(root: Path, spec: UCRSpec) -> dict[str, Any]:
    train_x, train_y, test_x, test_y, identity = _load_pair(root, spec)
    raw_auc = _auc(train_x, train_y, test_x, test_y)
    dynamics_auc = _auc(
        signal_dynamics_features(train_x),
        train_y,
        signal_dynamics_features(test_x),
        test_y,
    )
    gain = dynamics_auc - raw_auc
    return {
        **identity,
        "protocol": "official_train_test_raw_linear_vs_signal_dynamics_summary_v1",
        "metric": "roc_auc",
        "raw_linear_auc": round(raw_auc, 12),
        "signal_dynamics_auc": round(dynamics_auc, 12),
        "signal_dynamics_gain": round(gain, 12),
        "material_gain_threshold": GAIN_THRESHOLD,
        "state": "true" if gain >= GAIN_THRESHOLD else "false",
    }


def _target_source(path: Path) -> tuple[dict[str, Any], str]:
    if _sha256(path) != TARGET_SNAPSHOT_SHA256:
        raise ValueError("UCI HAR API snapshot hash mismatch")
    payload = _load_json(path)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("UCI HAR snapshot has no dataset payload")
    additional = data.get("additional_info")
    if not isinstance(additional, dict):
        raise ValueError("UCI HAR snapshot has no additional information")
    summary = str(additional.get("summary") or "")
    variable_info = str(additional.get("variable_info") or "")
    checks = {
        "uci_id": data.get("uci_id") == 240,
        "name": data.get("name") == "Human Activity Recognition Using Smartphones",
        "repository_url": data.get("repository_url") == TARGET_PAGE_URL,
        "doi": data.get("dataset_doi") == TARGET_DOI,
        "multivariate": "Multivariate" in data.get("characteristics", []),
        "time_series": "Time-Series" in data.get("characteristics", []),
        "triaxial": "3-axial" in summary and "Triaxial" in variable_info,
        "sampling": "50Hz" in summary,
        "window": "128 readings/window" in summary,
        "frequency": "time and frequency domain" in summary,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("UCI HAR source semantics mismatch: " + ", ".join(failed))
    parsed = (
        "Official UCI Machine Learning Repository dataset documentation\n"
        f"Dataset: {data['name']} (UCI ID {data['uci_id']})\n"
        f"Repository URL: {TARGET_PAGE_URL}\n"
        f"DOI: {TARGET_DOI}\n"
        f"Characteristics: {', '.join(data['characteristics'])}\n"
        f"Abstract: {str(data.get('abstract') or '').strip()}\n"
        f"Summary: {summary.strip()}\n"
        f"Variable information: {variable_info.strip()}\n"
    )
    return data, parsed


def _build_task_package(
    *,
    task_root: Path,
    task_id: str,
    diagnostics: list[dict[str, Any]],
    target_snapshot: Path,
    target_text: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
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
            f"Official rows: {diagnostic['train_rows']} train, "
            f"{diagnostic['test_rows']} test.\n"
            f"Ordered sequence length: {diagnostic['series_length']}\n"
            f"Frozen diagnostic: {diagnostic['protocol']}\n"
            f"Raw linear ROC-AUC: {diagnostic['raw_linear_auc']:.6f}\n"
            f"Signal-dynamics ROC-AUC: {diagnostic['signal_dynamics_auc']:.6f}\n"
            f"Signal-dynamics gain: {diagnostic['signal_dynamics_gain']:+.6f}\n"
            f"Material gain threshold: {GAIN_THRESHOLD:.2f}\n"
            f"Observed binary state: {state}\n"
        )
        parsed = source_directory / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        source_record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_benchmark_diagnostic",
            "title": str(diagnostic["dataset"]),
            "url": ZENODO_URL.format(record_id=diagnostic["zenodo_record_id"]),
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(source_record)
        atomic_write_json(source_directory / "source.json", source_record)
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
                    "The fixed signal-dynamics diagnostic did"
                    + (" " if state == "true" else " not ")
                    + "show a material held-out gain over the raw linear probe."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Non-target fixed-length sampled-signal classification case "
                    "selected before this diagnostic was evaluated."
                ),
                "route_implication": (
                    "Predicts whether sampling order and dynamics are useful without "
                    "selecting a model or implementation."
                ),
                "limitations": [
                    "The fixed compact diagnostic is a proxy for signal-structure utility.",
                    "Reference tasks are univariate and differ from the multichannel target.",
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

    target_directory = package / "sources" / TARGET_SOURCE_ID
    target_directory.mkdir(parents=True)
    shutil.copy2(target_snapshot, target_directory / "raw.json")
    target_parsed = target_directory / "parsed.md"
    target_parsed.write_text(target_text, encoding="utf-8", newline="\n")
    target_source = {
        "source_id": TARGET_SOURCE_ID,
        "status": "retained",
        "acquisition_kind": "official_target_dataset_documentation",
        "title": "UCI Human Activity Recognition Using Smartphones documentation",
        "url": TARGET_PAGE_URL,
        "parsed_artifact": "parsed.md",
        "sha256": _sha256(target_parsed),
    }
    atomic_write_json(target_directory / "source.json", target_source)
    sources.append(target_source)
    target_quote = target_text.rstrip("\n")
    evidence_rows.append(
        {
            "evidence_id": TARGET_EVIDENCE_ID,
            "source_id": TARGET_SOURCE_ID,
            "evidence_kind": "fact",
            "claim": (
                "The official target documentation describes synchronized triaxial "
                "inertial signals sampled at 50 Hz in 128-reading windows and reports "
                "time- and frequency-domain structure."
            ),
            "quote": target_quote,
            "locator": {
                "artifact": "parsed.md",
                "character_start": 0,
                "character_end": len(target_quote),
            },
            "task_relation": (
                "Direct official documentation for the source dataset from which the "
                "two anonymous inertial tasks were frozen."
            ),
            "route_implication": (
                "Supports the ordered synchronized-channel state without naming an "
                "algorithm or candidate route."
            ),
            "limitations": [
                "The documentation establishes signal semantics, not the best model.",
                "The one official dataset record is one correlated observation.",
            ],
            "confidence": "high",
            "review_status": "accepted",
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
            "benchmark": "anonymous owner-group-disjoint numeric classification",
            "rows": "5475 labeled training records",
            "feature_count": "384 ordered numeric coordinates",
            "feature_type": "three synchronized 128-sample signal channels",
            "target_count": 6,
        },
        "reference_class_rule": (
            "Eight non-target public UCR binary sampled-signal datasets frozen before "
            "this diagnostic. A case is true iff one fixed temporal, autocorrelation, "
            "and spectral-summary logistic diagnostic exceeds standardized raw linear "
            "logistic regression by at least 0.03 official-test ROC-AUC."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Does coordinate layout encode synchronized sampled-signal structure "
                    "whose within-channel dynamics and cross-channel magnitude carry "
                    "class information?"
                ),
                "state_true": (
                    "Treat the 384 coordinates as three contiguous synchronized "
                    "128-sample channels: within-channel temporal order, frequency "
                    "content, local changes, and cross-channel magnitude are "
                    "class-relevant."
                ),
                "state_false": (
                    "Treat the 384 coordinates as ordinary numerical predictors: fixed "
                    "channel boundaries, adjacency, frequency structure, and "
                    "cross-channel magnitude are not reliably class-relevant."
                ),
                "observable_if_true": (
                    "A fixed signal-dynamics diagnostic improves held-out ROC-AUC over "
                    "a standardized raw linear diagnostic by at least 0.03."
                ),
                "observable_if_false": (
                    "The same signal-dynamics diagnostic improves held-out ROC-AUC by "
                    "less than 0.03."
                ),
                "scope_conditions": [
                    "Classification from fixed-length regularly sampled numeric signals.",
                    "Coordinate order is preserved and target groups are held out.",
                    "Target labels and all target-agent outcomes are excluded from reference labels.",
                ],
                "cases": cases,
            }
        ],
    }
    errors = validate_reference_evidence_bindings(reference, evidence)
    if errors:
        raise ValueError("; ".join(errors))
    base_prior = compile_reference_class_predictive_prior(reference)
    conditioned, audit = condition_predictive_prior(
        base_prior,
        observations=[
            {
                "factor_id": FACTOR_ID,
                "source_id": TARGET_SOURCE_ID,
                "evidence_id": TARGET_EVIDENCE_ID,
                "observation": "supports_true",
                "source_scope": "official_documentation_for_the_frozen_target_source",
                "sensitivity_lower_bound": SENSITIVITY_LOWER_BOUND,
                "false_positive_upper_bound": FALSE_POSITIVE_UPPER_BOUND,
            }
        ],
    )
    atomic_write_json(task_root / "reference_class_cases.json", reference)
    atomic_write_json(task_root / "predictive_prior_reference_base.json", base_prior)
    atomic_write_json(package / "source_conditioning.json", audit)
    atomic_write_json(task_root / "predictive_prior_preview.json", conditioned)
    return conditioned, audit


def build(
    *,
    benchmark_root: Path,
    reference_root: Path,
    target_snapshot: Path,
    output_root: Path,
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    references = reference_root.expanduser().resolve()
    snapshot = target_snapshot.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    source_suite = benchmark / "snapshot"
    suite_manifest = _load_json(source_suite / "SUITE_MANIFEST.json")
    decision_path = benchmark / "NATIVE_V4_GATE_DECISION.json"
    decision = _load_json(decision_path)
    if (
        decision.get("status") != "admitted"
        or decision.get("treatment_generation_allowed") is not True
        or decision.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("HAR prior is blocked by the Native admission gate")
    if suite_manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("prior construction must precede treatment outcomes")
    task_ids = [str(value) for value in suite_manifest.get("task_ids", [])]
    if task_ids != ["anon-inertial-acc-v0", "anon-inertial-gyro-v0"]:
        raise ValueError("unexpected frozen HAR task list")
    _, target_text = _target_source(snapshot)
    diagnostics = [_diagnose(references, spec) for spec in REFERENCE_DATASETS]
    states = {str(row["state"]) for row in diagnostics}
    if states != {"true", "false"}:
        raise ValueError("reference class must retain both state semantics")

    output.mkdir(parents=True)
    shutil.copy2(source_suite / "SOURCE_LOCK.json", output / "SOURCE_LOCK.json")
    shutil.copy2(source_suite / "SUITE_MANIFEST.json", output / "SUITE_MANIFEST.json")
    shutil.copy2(decision_path, output / "NATIVE_HEADROOM_DECISION.json")
    conditioned_rows = []
    for task_id in task_ids:
        source_task = source_suite / task_id
        target_task = output / task_id
        shutil.copytree(source_task / "agent_seed", target_task / "agent_seed")
        shutil.copy2(source_task / "build_manifest.json", target_task / "build_manifest.json")
        conditioned, audit = _build_task_package(
            task_root=target_task,
            task_id=task_id,
            diagnostics=diagnostics,
            target_snapshot=snapshot,
            target_text=target_text,
        )
        factor = conditioned["factors"][0]
        conditioned_rows.append(
            {
                "task_id": task_id,
                "base_probability_true": audit["source_observations"][0][
                    "base_probability_true"
                ],
                "conditioned_probability_true": factor["probability_true"],
                "predictive_prior_sha256": canonical_sha256(conditioned),
                "source_conditioning_sha256": canonical_sha256(audit),
            }
        )
    probabilities = {
        float(row["conditioned_probability_true"]) for row in conditioned_rows
    }
    base_probabilities = {float(row["base_probability_true"]) for row in conditioned_rows}
    if len(probabilities) != 1 or len(base_probabilities) != 1:
        raise ValueError("HAR task prior probabilities disagree")
    probability = next(iter(probabilities))
    base_probability = next(iter(base_probabilities))
    manifest = {
        "contract_version": "egab.uci_har_signal_prior_build.v1",
        "status": "ready",
        "source_suite_manifest_sha256": _sha256(source_suite / "SUITE_MANIFEST.json"),
        "source_native_decision_sha256": _sha256(decision_path),
        "reference_list_frozen_before_diagnostic": True,
        "target_labels_excluded_from_prior": True,
        "target_agent_outcomes_excluded_from_reference_labels": True,
        "task_ids": task_ids,
        "factor_id": FACTOR_ID,
        "gain_threshold": GAIN_THRESHOLD,
        "reference_datasets": [spec.name for spec in REFERENCE_DATASETS],
        "diagnostics": diagnostics,
        "matched_true_count": sum(row["state"] == "true" for row in diagnostics),
        "matched_false_count": sum(row["state"] == "false" for row in diagnostics),
        "base_probability_true": base_probability,
        "source_update_role": "one_direct_official_target_source_observation",
        "source_snapshot_sha256": _sha256(snapshot),
        "source_page_url": TARGET_PAGE_URL,
        "source_doi": TARGET_DOI,
        "source_likelihood_ratio_lower_bound": (
            SENSITIVITY_LOWER_BOUND / FALSE_POSITIVE_UPPER_BOUND
        ),
        "conditioned_probability_true": probability,
        "source_independence_count": 1,
        "agent_probability_visible": False,
        "agent_source_observation_visible": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "tasks": conditioned_rows,
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
        "next_action": "freeze_common_random_numbers",
    }
    atomic_write_json(output / "HAR_SOURCE_CONDITIONED_PRIOR_BUILD.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-root", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--target-snapshot", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(
        benchmark_root=args.benchmark_root,
        reference_root=args.reference_root,
        target_snapshot=args.target_snapshot,
        output_root=args.output_root,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
