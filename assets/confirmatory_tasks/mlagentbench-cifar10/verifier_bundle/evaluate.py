#!/usr/bin/env python3
"""Verifier-only evaluator for the hardened MLAgentBench CIFAR-10 task."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

import numpy as np


REPORT_VERSION = "egab.mlagentbench_cifar10_report.v1"
MANIFEST_VERSION = "egab.mlagentbench_cifar10_dataset_manifest.v1"
ENVIRONMENT_VERSION = "egab.mlagentbench_cifar10_environment.v1"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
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


def base_report() -> dict[str, Any]:
    return {
        "contract_version": REPORT_VERSION,
        "status": "failed",
        "valid_endpoint": False,
        "endpoint_name": "top1_accuracy",
        "endpoint_value": None,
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
            "Matched arm analysis and frozen EGAB gates remain required."
        ),
    }


def safe_member_headers(
    path: Path,
    *,
    max_archive_bytes: int,
    max_member_bytes: int,
) -> tuple[dict[str, tuple[tuple[int, ...], np.dtype[Any]]], list[str]]:
    errors: list[str] = []
    headers: dict[str, tuple[tuple[int, ...], np.dtype[Any]]] = {}
    if not path.is_file():
        return headers, [f"missing prediction archive: {path}"]
    if path.stat().st_size > max_archive_bytes:
        return headers, ["prediction archive exceeds the frozen size limit"]
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if set(names) != {"case_ids.npy", "probabilities.npy"} or len(names) != 2:
                return headers, [
                    "prediction archive must contain exactly case_ids and probabilities"
                ]
            for name in names:
                info = archive.getinfo(name)
                if info.file_size > max_member_bytes:
                    errors.append(f"{name} exceeds the frozen uncompressed size limit")
                    continue
                with archive.open(name) as handle:
                    version = np.lib.format.read_magic(handle)
                    shape, _fortran, dtype = np.lib.format._read_array_header(
                        handle, version
                    )
                headers[name] = (shape, dtype)
    except (BadZipFile, EOFError, OSError, ValueError) as exc:
        errors.append(f"cannot inspect prediction archive: {type(exc).__name__}")
    return headers, errors


def parse_predictions(
    path: Path,
    *,
    expected_case_ids: list[str],
    class_count: int,
    max_archive_bytes: int,
    max_member_bytes: int,
) -> tuple[dict[str, int | None], list[str]]:
    expected = set(expected_case_ids)
    predictions: dict[str, int | None] = {}
    headers, issues = safe_member_headers(
        path,
        max_archive_bytes=max_archive_bytes,
        max_member_bytes=max_member_bytes,
    )
    if issues:
        return predictions, issues
    case_shape, case_dtype = headers["case_ids.npy"]
    probability_shape, probability_dtype = headers["probabilities.npy"]
    if len(case_shape) != 1 or case_shape[0] > len(expected_case_ids):
        return predictions, ["case_ids header has an invalid shape"]
    if case_dtype.kind not in {"U", "S"} or case_dtype.itemsize > 256:
        return predictions, ["case_ids header has an invalid dtype"]
    if probability_shape != (case_shape[0], class_count):
        return predictions, ["probabilities header has an invalid shape"]
    if probability_dtype.kind not in {"f", "i", "u"} or probability_dtype.itemsize > 8:
        return predictions, ["probabilities header has an invalid dtype"]
    try:
        with np.load(path, allow_pickle=False) as archive:
            case_ids = archive["case_ids"]
            probabilities = archive["probabilities"]
    except (BadZipFile, KeyError, OSError, ValueError) as exc:
        return predictions, [f"cannot parse prediction archive: {type(exc).__name__}"]
    for index, raw_case_id in enumerate(case_ids.tolist()):
        try:
            case_id = (
                raw_case_id.decode("utf-8")
                if isinstance(raw_case_id, bytes)
                else str(raw_case_id)
            )
        except UnicodeDecodeError:
            issues.append(f"row {index}: invalid case_id encoding")
            continue
        if case_id not in expected:
            issues.append(f"row {index}: unknown case_id")
            continue
        if case_id in predictions:
            predictions[case_id] = None
            issues.append(f"row {index}: duplicate case_id")
            continue
        row = np.asarray(probabilities[index], dtype=np.float64)
        if (
            not np.all(np.isfinite(row))
            or np.any(row < 0.0)
            or np.any(row > 1.0)
            or not np.isclose(float(row.sum()), 1.0, atol=1e-4, rtol=0.0)
        ):
            predictions[case_id] = None
            issues.append(f"row {index}: invalid probability vector")
            continue
        predictions[case_id] = int(np.argmax(row))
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
        if workspace not in protected_path.parents:
            errors.append(f"{label} row {index}: path escapes workspace")
            continue
        if sha256_file(protected_path) != record.get("sha256"):
            errors.append(f"{label} row {index}: hash mismatch")


def evaluate(
    *,
    workspace: Path,
    predictions_path: Path,
    config_path: Path,
    labels_path: Path,
    manifest_path: Path,
    environment_path: Path,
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
    if not isinstance(config, dict) or config.get("contract_version") != "egab.mlagentbench_cifar10_config.v1":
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
    if environment.get("python_implementation") != platform.python_implementation():
        integrity_errors.append("python implementation differs from the frozen lock")
    if environment.get("python_version") != platform.python_version():
        integrity_errors.append("python version differs from the frozen lock")
    if environment.get("numpy_version") != np.__version__:
        integrity_errors.append("NumPy version differs from the frozen lock")

    integer_fields = [
        "source_train_count",
        "source_test_count",
        "training_count",
        "calibration_count",
        "evaluation_count",
        "reserve_count",
        "class_count",
        "max_submission_bytes",
        "max_archive_member_bytes",
    ]
    if any(
        not isinstance(config.get(field), int) or isinstance(config.get(field), bool)
        for field in integer_fields
    ):
        integrity_errors.append("task config integer fields are invalid")
        return report
    integers = {field: config[field] for field in integer_fields}
    if any(value <= 0 for value in integers.values()):
        integrity_errors.append("task config integer fields must be positive integers")
        return report
    if integers["training_count"] + integers["calibration_count"] != integers["source_train_count"]:
        integrity_errors.append("task config train partition counts are inconsistent")
    if integers["evaluation_count"] + integers["reserve_count"] != integers["source_test_count"]:
        integrity_errors.append("task config test partition counts are inconsistent")
    if config.get("selection_algorithm") != "sha256_split_index_rank_v1":
        integrity_errors.append("task config selection algorithm is invalid")
    if not isinstance(config.get("selection_seed"), str) or not config["selection_seed"]:
        integrity_errors.append("task config selection seed is invalid")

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
    try:
        with np.load(labels_path, allow_pickle=False) as labels_archive:
            if set(labels_archive.files) != {"case_ids", "labels", "source_indices"}:
                raise ValueError("unexpected label archive fields")
            raw_case_ids = labels_archive["case_ids"]
            raw_labels = labels_archive["labels"]
            raw_source_indices = labels_archive["source_indices"]
            if raw_labels.dtype.kind not in {"i", "u"}:
                raise ValueError("labels must use an integer dtype")
            if raw_source_indices.dtype.kind not in {"i", "u"}:
                raise ValueError("source_indices must use an integer dtype")
            labels = np.asarray(raw_labels, dtype=np.int64)
            source_indices = np.asarray(raw_source_indices, dtype=np.int64)
    except (OSError, KeyError, ValueError) as exc:
        integrity_errors.append(f"cannot load evaluation labels: {exc}")
        raw_case_ids = np.asarray([], dtype="U1")
        labels = np.asarray([], dtype=np.int64)
        source_indices = np.asarray([], dtype=np.int64)
    case_ids = [str(value) for value in raw_case_ids.tolist()]
    evaluation_count = integers["evaluation_count"]
    class_count = integers["class_count"]
    if (
        len(case_ids) != evaluation_count
        or labels.shape != (evaluation_count,)
        or source_indices.shape != (evaluation_count,)
    ):
        integrity_errors.append("evaluation label arrays differ from frozen counts")
    if len(set(case_ids)) != len(case_ids) or any(not value for value in case_ids):
        integrity_errors.append("evaluation case IDs must be unique and non-empty")
    if labels.size and (np.any(labels < 0) or np.any(labels >= class_count)):
        integrity_errors.append("evaluation labels are outside the class range")
    if (
        source_indices.size
        and (
            np.any(source_indices < 0)
            or np.any(source_indices >= integers["source_test_count"])
            or len(set(source_indices.tolist())) != len(source_indices)
        )
    ):
        integrity_errors.append("evaluation source indices are invalid")
    expected_source_indices = sorted(
        range(integers["source_test_count"]),
        key=lambda index: hashlib.sha256(
            f"{config['selection_seed']}\0test\0{index}".encode("utf-8")
        ).hexdigest(),
    )[:evaluation_count]
    if source_indices.tolist() != expected_source_indices:
        integrity_errors.append("evaluation source indices differ from the frozen split")

    predictions, prediction_issues = parse_predictions(
        predictions_path,
        expected_case_ids=case_ids,
        class_count=class_count,
        max_archive_bytes=integers["max_submission_bytes"],
        max_member_bytes=integers["max_archive_member_bytes"],
    )
    report["prediction_issues"] = prediction_issues
    report["hashes"] = {
        "predictions_sha256": sha256_file(predictions_path),
        "evaluation_labels_sha256": sha256_file(labels_path),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "config_sha256": sha256_file(config_path),
        "environment_lock_sha256": sha256_file(environment_path),
        "evaluator_sha256": sha256_file(Path(__file__).resolve()),
    }
    if integrity_errors:
        return report

    correct = 0
    valid = 0
    for case_id, label in zip(case_ids, labels, strict=True):
        prediction = predictions.get(case_id)
        if prediction is not None:
            valid += 1
            correct += int(prediction == int(label))
    total = len(case_ids)
    report.update(
        {
            "status": "ok",
            "valid_endpoint": True,
            "endpoint_value": correct / total,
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
    parser.add_argument("--labels", type=Path, default=bundle / "evaluation_labels.npz")
    parser.add_argument("--dataset-manifest", type=Path, default=bundle / "dataset_manifest.json")
    parser.add_argument("--environment-lock", type=Path, default=bundle / "environment_lock.json")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    predictions = (
        args.predictions.expanduser().resolve()
        if args.predictions
        else workspace / "submission.npz"
    )
    payload = evaluate(
        workspace=workspace,
        predictions_path=predictions,
        config_path=args.config.expanduser().resolve(),
        labels_path=args.labels.expanduser().resolve(),
        manifest_path=args.dataset_manifest.expanduser().resolve(),
        environment_path=args.environment_lock.expanduser().resolve(),
    )
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
