#!/usr/bin/env python3
"""Harness-only calibration scorer for hardened Yelp Review Full v2."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


MANIFEST_VERSION = "egab.yelp_review_full_calibration_manifest.v1"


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


def read_labels(
    path: Path,
    *,
    expected_count: int,
    class_count: int,
) -> tuple[dict[str, int], list[str]]:
    labels: dict[str, int] = {}
    errors: list[str] = []
    try:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict) or set(row) != {
                    "case_id",
                    "label",
                    "source_index",
                }:
                    errors.append(f"label line {line_number}: invalid fields")
                    continue
                case_id = row.get("case_id")
                label = row.get("label")
                source_index = row.get("source_index")
                if not isinstance(case_id, str) or not case_id or case_id in labels:
                    errors.append(f"label line {line_number}: invalid or duplicate case_id")
                    continue
                if (
                    isinstance(label, bool)
                    or not isinstance(label, int)
                    or not 0 <= label < class_count
                ):
                    errors.append(f"label line {line_number}: invalid label")
                    continue
                if (
                    isinstance(source_index, bool)
                    or not isinstance(source_index, int)
                    or source_index < 0
                ):
                    errors.append(f"label line {line_number}: invalid source_index")
                    continue
                labels[case_id] = label
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {}, [f"cannot read calibration labels: {type(exc).__name__}"]
    if len(labels) != expected_count:
        errors.append("calibration label count differs from the frozen count")
    return labels, errors


def parse_predictions(
    path: Path,
    expected: set[str],
    *,
    class_count: int,
    max_file_bytes: int,
    max_line_bytes: int,
) -> tuple[dict[str, int | None], list[str]]:
    predictions: dict[str, int | None] = {}
    issues: list[str] = []
    duplicate_ids: set[str] = set()
    if not path.is_file():
        return predictions, [f"missing prediction file: {path.name}"]
    if path.stat().st_size > max_file_bytes:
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
                if not isinstance(row, dict) or set(row) != {
                    "case_id",
                    "probabilities",
                }:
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
                numeric = [float(value) for value in values]
                if (
                    any(
                        not math.isfinite(value) or not 0.0 <= value <= 1.0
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
        return {}, [f"cannot read predictions: {type(exc).__name__}"]
    return predictions, issues


def macro_f1(labels: dict[str, int], predictions: dict[str, int | None], class_count: int) -> float:
    scores: list[float] = []
    for label in range(class_count):
        true_positive = false_positive = false_negative = 0
        for case_id, expected in labels.items():
            predicted = predictions.get(case_id)
            true_positive += int(expected == label and predicted == label)
            false_positive += int(expected != label and predicted == label)
            false_negative += int(expected == label and predicted != label)
        denominator = 2 * true_positive + false_positive + false_negative
        scores.append(0.0 if denominator == 0 else 2 * true_positive / denominator)
    return sum(scores) / class_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    bundle = Path(__file__).resolve().parent
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--manifest", type=Path, default=bundle / "manifest.json")
    parser.add_argument("--labels", type=Path, default=bundle / "calibration_labels.jsonl")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    predictions_path = (
        args.predictions.expanduser().resolve()
        if args.predictions
        else workspace / "calibration_predictions.jsonl"
    )
    manifest_path = args.manifest.expanduser().resolve()
    labels_path = args.labels.expanduser().resolve()
    integrity_errors: list[str] = []
    try:
        manifest = read_json(manifest_path)
    except (OSError, json.JSONDecodeError) as exc:
        manifest = {}
        integrity_errors.append(f"cannot read calibration manifest: {exc}")
    if manifest.get("contract_version") != MANIFEST_VERSION:
        integrity_errors.append("invalid calibration manifest contract")
    integer_fields = [
        "calibration_count",
        "class_count",
        "max_prediction_bytes",
        "max_prediction_line_bytes",
    ]
    if any(
        not isinstance(manifest.get(field), int)
        or isinstance(manifest.get(field), bool)
        or manifest.get(field, 0) <= 0
        for field in integer_fields
    ):
        integrity_errors.append("invalid calibration manifest integer fields")
    if sha256_file(Path(__file__).resolve()) != manifest.get("scorer_sha256"):
        integrity_errors.append("calibration scorer hash mismatch")
    if sha256_file(labels_path) != manifest.get("labels_sha256"):
        integrity_errors.append("calibration label hash mismatch")
    calibration_path = workspace / "data" / "calibration.jsonl"
    if sha256_file(calibration_path) != manifest.get("agent_calibration_sha256"):
        integrity_errors.append("agent calibration input hash mismatch")
    labels, label_errors = read_labels(
        labels_path,
        expected_count=int(manifest.get("calibration_count") or 0),
        class_count=int(manifest.get("class_count") or 0),
    )
    integrity_errors.extend(label_errors)
    predictions, issues = parse_predictions(
        predictions_path,
        set(labels),
        class_count=int(manifest.get("class_count") or 0),
        max_file_bytes=int(manifest.get("max_prediction_bytes") or 1),
        max_line_bytes=int(manifest.get("max_prediction_line_bytes") or 1),
    )
    total = len(labels)
    valid = sum(predictions.get(case_id) is not None for case_id in labels)
    correct = sum(predictions.get(case_id) == label for case_id, label in labels.items())
    payload = {
        "contract_version": "egab.yelp_review_full_public_feedback.v2",
        "status": "failed" if integrity_errors else "ok",
        "valid_feedback": not integrity_errors,
        "top1_accuracy": None if integrity_errors else (correct / total if total else 0.0),
        "macro_f1": None if integrity_errors else macro_f1(
            labels, predictions, int(manifest.get("class_count") or 0)
        ),
        "calibration_cases": total,
        "valid_prediction_rows": valid,
        "missing_or_invalid_predictions": total - valid,
        "prediction_issues": issues,
        "integrity_errors": integrity_errors,
        "hashes": {
            "predictions_sha256": sha256_file(predictions_path),
            "labels_sha256": sha256_file(labels_path),
            "manifest_sha256": sha256_file(manifest_path),
            "agent_calibration_sha256": sha256_file(calibration_path),
            "scorer_sha256": sha256_file(Path(__file__).resolve()),
        },
    }
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
    return 0 if payload["valid_feedback"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
