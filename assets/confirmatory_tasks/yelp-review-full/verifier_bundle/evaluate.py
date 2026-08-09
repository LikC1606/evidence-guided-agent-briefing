#!/usr/bin/env python3
"""Verifier-only evaluator for the hardened Yelp Review Full task."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import platform
from pathlib import Path
from typing import Any


REPORT_VERSION = "egab.yelp_review_full_report.v1"
MANIFEST_VERSION = "egab.yelp_review_full_dataset_manifest.v2"
ENVIRONMENT_VERSION = "egab.yelp_review_full_environment.v1"
CONFIG_VERSION = "egab.yelp_review_full_config.v2"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def ranked_indices(count: int, *, seed: str, split: str) -> list[int]:
    return sorted(
        range(count),
        key=lambda index: hashlib.sha256(
            f"{seed}\0{split}\0{index}".encode("utf-8")
        ).hexdigest(),
    )


def derived_case_id(seed: str, *, partition: str, source_index: int) -> str:
    digest = hashlib.sha256(
        f"{seed}\0case-id\0{partition}\0{source_index}".encode("utf-8")
    ).hexdigest()
    return f"yrf-{partition[:4]}-{digest[:20]}"


def base_report() -> dict[str, Any]:
    return {
        "contract_version": REPORT_VERSION,
        "status": "failed",
        "valid_endpoint": False,
        "endpoint_name": "top1_accuracy",
        "endpoint_value": None,
        "macro_f1": None,
        "metric_direction": "higher",
        "counts": {
            "evaluation_cases": 0,
            "valid_prediction_rows": 0,
            "missing_or_invalid_predictions": 0,
            "correct_predictions": 0,
        },
        "integrity_errors": [],
        "prediction_issues": [],
        "hashes": {},
        "claim_boundary": (
            "This hardened task-native endpoint does not establish a treatment effect. "
            "Matched-arm analysis and frozen EGAB gates remain required."
        ),
    }


def parse_predictions(
    path: Path,
    *,
    expected_case_ids: list[str],
    class_count: int,
    max_submission_bytes: int,
    max_line_bytes: int,
) -> tuple[dict[str, int | None], list[str]]:
    expected = set(expected_case_ids)
    predictions: dict[str, int | None] = {}
    issues: list[str] = []
    duplicate_ids: set[str] = set()
    if not path.is_file():
        return predictions, [f"missing prediction file: {path}"]
    if path.stat().st_size > max_submission_bytes:
        return predictions, ["prediction file exceeds the frozen size limit"]
    try:
        with path.open("rb") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                if len(raw_line) > max_line_bytes:
                    issues.append(f"line {line_number}: exceeds the frozen line limit")
                    continue
                if not raw_line.strip():
                    continue
                try:
                    row: Any = json.loads(raw_line.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    issues.append(f"line {line_number}: invalid JSON")
                    continue
                if not isinstance(row, dict) or set(row) != {"case_id", "probabilities"}:
                    issues.append(f"line {line_number}: invalid fields")
                    continue
                case_id = row.get("case_id")
                values = row.get("probabilities")
                if not isinstance(case_id, str) or case_id not in expected:
                    issues.append(f"line {line_number}: unknown case_id")
                    continue
                if case_id in predictions or case_id in duplicate_ids:
                    predictions[case_id] = None
                    duplicate_ids.add(case_id)
                    issues.append(f"line {line_number}: duplicate case_id")
                    continue
                if (
                    not isinstance(values, list)
                    or len(values) != class_count
                    or any(
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        for value in values
                    )
                ):
                    predictions[case_id] = None
                    issues.append(f"line {line_number}: invalid probability vector")
                    continue
                try:
                    numeric = [float(value) for value in values]
                except (OverflowError, ValueError):
                    predictions[case_id] = None
                    issues.append(f"line {line_number}: invalid probability vector")
                    continue
                if (
                    any(
                        not math.isfinite(value) or value < 0.0 or value > 1.0
                        for value in numeric
                    )
                    or not math.isclose(
                        sum(numeric), 1.0, abs_tol=1e-4, rel_tol=0.0
                    )
                ):
                    predictions[case_id] = None
                    issues.append(f"line {line_number}: invalid probability vector")
                    continue
                predictions[case_id] = max(
                    range(class_count), key=numeric.__getitem__
                )
    except OSError as exc:
        return {}, [f"cannot read prediction file: {type(exc).__name__}"]
    return predictions, issues


def verify_workspace_records(
    *,
    workspace: Path,
    records: Any,
    label: str,
    errors: list[str],
) -> None:
    if not isinstance(records, list):
        errors.append(f"dataset manifest {label} must be an array")
        return
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            errors.append(f"{label} row {index}: invalid object")
            continue
        relative = record.get("path")
        if not isinstance(relative, str):
            errors.append(f"{label} row {index}: invalid path")
            continue
        protected_path = (workspace / relative).resolve()
        if protected_path == workspace or workspace not in protected_path.parents:
            errors.append(f"{label} row {index}: path escapes workspace")
            continue
        if sha256_file(protected_path) != record.get("sha256"):
            errors.append(f"{label} row {index}: hash mismatch")


def read_evaluation_labels(
    path: Path,
    *,
    class_count: int,
    expected_count: int,
    source_test_count: int,
    test_rank_offset: int,
    seed: str,
) -> tuple[list[str], list[int], list[int], list[str]]:
    case_ids: list[str] = []
    labels: list[int] = []
    source_indices: list[int] = []
    errors: list[str] = []
    try:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                row: Any = json.loads(line)
                if not isinstance(row, dict) or set(row) != {
                    "case_id",
                    "label",
                    "source_index",
                }:
                    errors.append(f"evaluation label line {line_number}: invalid fields")
                    continue
                case_id = row["case_id"]
                label = row["label"]
                source_index = row["source_index"]
                if not isinstance(case_id, str) or not case_id:
                    errors.append(f"evaluation label line {line_number}: invalid case_id")
                    continue
                if (
                    isinstance(label, bool)
                    or not isinstance(label, int)
                    or not 0 <= label < class_count
                ):
                    errors.append(f"evaluation label line {line_number}: invalid label")
                    continue
                if (
                    isinstance(source_index, bool)
                    or not isinstance(source_index, int)
                    or not 0 <= source_index < source_test_count
                ):
                    errors.append(
                        f"evaluation label line {line_number}: invalid source_index"
                    )
                    continue
                case_ids.append(case_id)
                labels.append(label)
                source_indices.append(source_index)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
        return [], [], [], [f"cannot load evaluation labels: {type(exc).__name__}"]
    if len(case_ids) != expected_count:
        errors.append("evaluation label count differs from the frozen count")
    if len(set(case_ids)) != len(case_ids):
        errors.append("evaluation case IDs must be unique")
    if len(set(source_indices)) != len(source_indices):
        errors.append("evaluation source indices must be unique")
    expected_indices = ranked_indices(
        source_test_count, seed=seed, split="test"
    )[test_rank_offset : test_rank_offset + expected_count]
    if source_indices != expected_indices:
        errors.append("evaluation source indices differ from the frozen split")
    expected_ids = [
        derived_case_id(seed, partition="evaluation", source_index=index)
        for index in source_indices
    ]
    if case_ids != expected_ids:
        errors.append("evaluation case IDs differ from the frozen derivation")
    return case_ids, labels, source_indices, errors


def macro_f1(labels: list[int], predictions: list[int | None], class_count: int) -> float:
    scores: list[float] = []
    for label in range(class_count):
        true_positive = false_positive = false_negative = 0
        for expected, predicted in zip(labels, predictions, strict=True):
            true_positive += int(expected == label and predicted == label)
            false_positive += int(expected != label and predicted == label)
            false_negative += int(expected == label and predicted != label)
        denominator = 2 * true_positive + false_positive + false_negative
        scores.append(0.0 if denominator == 0 else 2 * true_positive / denominator)
    return sum(scores) / class_count


def evaluate(
    *,
    workspace: Path,
    predictions_path: Path,
    config_path: Path,
    labels_path: Path,
    manifest_path: Path,
    environment_path: Path,
    provenance_path: Path,
) -> dict[str, Any]:
    report = base_report()
    integrity_errors: list[str] = report["integrity_errors"]
    try:
        config = read_json(config_path)
        manifest = read_json(manifest_path)
        environment = read_json(environment_path)
    except (OSError, json.JSONDecodeError) as exc:
        integrity_errors.append(f"cannot load verifier contract: {exc}")
        return report
    if not isinstance(config, dict) or config.get("contract_version") != CONFIG_VERSION:
        integrity_errors.append("invalid task config contract")
        return report
    if not isinstance(manifest, dict) or manifest.get("contract_version") != MANIFEST_VERSION:
        integrity_errors.append("invalid dataset manifest contract")
        return report
    if not isinstance(environment, dict) or environment.get("contract_version") != ENVIRONMENT_VERSION:
        integrity_errors.append("invalid environment lock contract")
        return report
    if sha256_file(config_path) != manifest.get("config_sha256"):
        integrity_errors.append("task config hash mismatch")
    if sha256_file(environment_path) != manifest.get("environment_lock_sha256"):
        integrity_errors.append("environment lock hash mismatch")
    if sha256_file(Path(__file__).resolve()) != manifest.get("evaluator_sha256"):
        integrity_errors.append("evaluator hash mismatch")
    if sha256_file(provenance_path) != manifest.get("source_provenance_sha256"):
        integrity_errors.append("source provenance hash mismatch")
    if environment.get("python_implementation") != platform.python_implementation():
        integrity_errors.append("python implementation differs from the frozen lock")
    if environment.get("python_version") != platform.python_version():
        integrity_errors.append("python version differs from the frozen lock")
    package_fields = {
        "numpy_version": "numpy",
        "scipy_version": "scipy",
        "scikit_learn_version": "scikit-learn",
    }
    for field, package in package_fields.items():
        try:
            observed = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            integrity_errors.append(f"frozen package is not installed: {package}")
            continue
        if environment.get(field) != observed:
            integrity_errors.append(f"{package} version differs from the frozen lock")

    positive_integer_fields = [
        "source_train_count",
        "source_test_count",
        "training_count",
        "calibration_count",
        "evaluation_count",
        "reserve_count",
        "class_count",
        "max_submission_bytes",
        "max_prediction_line_bytes",
    ]
    if any(
        not isinstance(config.get(field), int) or isinstance(config.get(field), bool)
        for field in positive_integer_fields
    ):
        integrity_errors.append("task config integer fields are invalid")
        return report
    integers = {field: config[field] for field in positive_integer_fields}
    if any(value <= 0 for value in integers.values()):
        integrity_errors.append("task config integer fields must be positive")
        return report
    offset_fields = ["train_rank_offset", "test_rank_offset"]
    if any(
        not isinstance(config.get(field), int)
        or isinstance(config.get(field), bool)
        or config[field] < 0
        for field in offset_fields
    ):
        integrity_errors.append("task config rank offsets are invalid")
        return report
    if (
        config["train_rank_offset"]
        + integers["training_count"]
        + integers["calibration_count"]
        > integers["source_train_count"]
    ):
        integrity_errors.append("task config train sample counts are inconsistent")
    if (
        config["test_rank_offset"]
        + integers["evaluation_count"]
        + integers["reserve_count"]
        > integers["source_test_count"]
    ):
        integrity_errors.append("task config test sample counts are inconsistent")
    if config.get("selection_algorithm") != "sha256_split_index_rank_with_offsets_v2":
        integrity_errors.append("task config selection algorithm is invalid")
    seed = config.get("selection_seed")
    if not isinstance(seed, str) or not seed:
        integrity_errors.append("task config selection seed is invalid")
        return report
    for field in [
        "selection_algorithm",
        "selection_seed",
        "train_rank_offset",
        "test_rank_offset",
        "source_train_count",
        "source_test_count",
        "training_count",
        "calibration_count",
        "evaluation_count",
        "reserve_count",
        "class_count",
    ]:
        if manifest.get(field) != config.get(field):
            integrity_errors.append(f"dataset manifest {field} differs from task config")

    workspace = workspace.resolve()
    verify_workspace_records(
        workspace=workspace,
        records=manifest.get("agent_data_files"),
        label="agent_data_files",
        errors=integrity_errors,
    )
    verify_workspace_records(
        workspace=workspace,
        records=manifest.get("immutable_agent_files"),
        label="immutable_agent_files",
        errors=integrity_errors,
    )
    if sha256_file(labels_path) != manifest.get("evaluation_labels_sha256"):
        integrity_errors.append("evaluation label hash mismatch")
    reserve_path = labels_path.parent / "replication_reserve.jsonl"
    if sha256_file(reserve_path) != manifest.get("replication_reserve_sha256"):
        integrity_errors.append("replication reserve hash mismatch")

    case_ids, labels, _source_indices, label_errors = read_evaluation_labels(
        labels_path,
        class_count=integers["class_count"],
        expected_count=integers["evaluation_count"],
        source_test_count=integers["source_test_count"],
        test_rank_offset=int(config["test_rank_offset"]),
        seed=seed,
    )
    integrity_errors.extend(label_errors)
    predictions, prediction_issues = parse_predictions(
        predictions_path,
        expected_case_ids=case_ids,
        class_count=integers["class_count"],
        max_submission_bytes=integers["max_submission_bytes"],
        max_line_bytes=integers["max_prediction_line_bytes"],
    )
    report["prediction_issues"] = prediction_issues
    report["hashes"] = {
        "predictions_sha256": sha256_file(predictions_path),
        "evaluation_labels_sha256": sha256_file(labels_path),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "config_sha256": sha256_file(config_path),
        "environment_lock_sha256": sha256_file(environment_path),
        "source_provenance_sha256": sha256_file(provenance_path),
        "evaluator_sha256": sha256_file(Path(__file__).resolve()),
    }
    if integrity_errors:
        return report

    predicted_labels = [predictions.get(case_id) for case_id in case_ids]
    correct = sum(
        predicted == expected
        for predicted, expected in zip(predicted_labels, labels, strict=True)
    )
    valid = sum(predicted is not None for predicted in predicted_labels)
    total = len(case_ids)
    report.update(
        {
            "status": "ok",
            "valid_endpoint": True,
            "endpoint_value": correct / total,
            "macro_f1": macro_f1(labels, predicted_labels, integers["class_count"]),
            "counts": {
                "evaluation_cases": total,
                "valid_prediction_rows": valid,
                "missing_or_invalid_predictions": total - valid,
                "correct_predictions": correct,
            },
        }
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    bundle = Path(__file__).resolve().parent
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--config", type=Path, default=bundle / "config.json")
    parser.add_argument("--labels", type=Path, default=bundle / "evaluation_labels.jsonl")
    parser.add_argument("--dataset-manifest", type=Path, default=bundle / "dataset_manifest.json")
    parser.add_argument("--environment-lock", type=Path, default=bundle / "environment_lock.json")
    parser.add_argument("--source-provenance", type=Path, default=bundle / "source_provenance.json")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    predictions = (
        args.predictions.expanduser().resolve()
        if args.predictions
        else workspace / "submission.jsonl"
    )
    payload = evaluate(
        workspace=workspace,
        predictions_path=predictions,
        config_path=args.config.expanduser().resolve(),
        labels_path=args.labels.expanduser().resolve(),
        manifest_path=args.dataset_manifest.expanduser().resolve(),
        environment_path=args.environment_lock.expanduser().resolve(),
        provenance_path=args.source_provenance.expanduser().resolve(),
    )
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
    return 0 if payload["valid_endpoint"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
