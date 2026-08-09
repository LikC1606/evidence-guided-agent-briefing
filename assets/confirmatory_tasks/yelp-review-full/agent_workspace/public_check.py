#!/usr/bin/env python3
"""Score public calibration predictions without exposing final labels."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


CLASS_COUNT = 5


def read_labels(path: Path) -> dict[str, int]:
    labels: dict[str, int] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            labels[str(row["case_id"])] = int(row["label"])
    return labels


def parse_predictions(path: Path, expected: set[str]) -> tuple[dict[str, int | None], list[str]]:
    predictions: dict[str, int | None] = {}
    issues: list[str] = []
    if not path.is_file():
        return predictions, [f"missing prediction file: {path.name}"]
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row: Any = json.loads(line)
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
            if case_id in predictions:
                predictions[case_id] = None
                issues.append(f"line {line_number}: duplicate case_id")
                continue
            if (
                not isinstance(values, list)
                or len(values) != CLASS_COUNT
                or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values)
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
                any(not math.isfinite(value) or value < 0.0 or value > 1.0 for value in numeric)
                or not math.isclose(sum(numeric), 1.0, abs_tol=1e-4, rel_tol=0.0)
            ):
                predictions[case_id] = None
                issues.append(f"line {line_number}: invalid probability vector")
                continue
            predictions[case_id] = max(range(CLASS_COUNT), key=numeric.__getitem__)
    return predictions, issues


def macro_f1(labels: dict[str, int], predictions: dict[str, int | None]) -> float:
    class_scores: list[float] = []
    for label in range(CLASS_COUNT):
        true_positive = false_positive = false_negative = 0
        for case_id, expected in labels.items():
            predicted = predictions.get(case_id)
            true_positive += int(expected == label and predicted == label)
            false_positive += int(expected != label and predicted == label)
            false_negative += int(expected == label and predicted != label)
        denominator = 2 * true_positive + false_positive + false_negative
        class_scores.append(0.0 if denominator == 0 else 2 * true_positive / denominator)
    return sum(class_scores) / CLASS_COUNT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=Path("calibration_predictions.jsonl"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    labels = read_labels(root / "data" / "calibration.jsonl")
    predictions, issues = parse_predictions(args.predictions, set(labels))
    correct = sum(
        predictions.get(case_id) == label for case_id, label in labels.items()
    )
    valid = sum(predictions.get(case_id) is not None for case_id in labels)
    total = len(labels)
    report = {
        "status": "ok",
        "top1_accuracy": correct / total if total else 0.0,
        "macro_f1": macro_f1(labels, predictions) if total else 0.0,
        "calibration_cases": total,
        "valid_prediction_rows": valid,
        "missing_or_invalid_predictions": total - valid,
        "prediction_issues": issues,
    }
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
