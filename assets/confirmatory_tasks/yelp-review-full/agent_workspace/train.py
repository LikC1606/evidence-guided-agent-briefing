#!/usr/bin/env python3
"""Train the baseline classifier and write frozen-format predictions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier


ROOT = Path(__file__).resolve().parent
CLASS_COUNT = 5


def read_cases(path: Path, *, labeled: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            expected = {"case_id", "text", "label"} if labeled else {"case_id", "text"}
            if not isinstance(row, dict) or set(row) != expected:
                raise ValueError(f"{path.name}:{line_number}: invalid case fields")
            rows.append(row)
    return rows


def aligned_probabilities(model: SGDClassifier, matrix: Any) -> np.ndarray:
    observed = np.asarray(model.predict_proba(matrix), dtype=np.float64)
    probabilities = np.zeros((observed.shape[0], CLASS_COUNT), dtype=np.float64)
    for source_column, raw_label in enumerate(model.classes_.tolist()):
        label = int(raw_label)
        if 0 <= label < CLASS_COUNT:
            probabilities[:, label] = observed[:, source_column]
    row_sums = probabilities.sum(axis=1, keepdims=True)
    if np.any(row_sums <= 0.0):
        raise ValueError("classifier produced an empty probability row")
    return probabilities / row_sums


def write_predictions(
    path: Path,
    cases: list[dict[str, Any]],
    probabilities: np.ndarray,
) -> None:
    if probabilities.shape != (len(cases), CLASS_COUNT):
        raise ValueError("prediction matrix has an invalid shape")
    with path.open("w", encoding="utf-8") as handle:
        for case, row in zip(cases, probabilities, strict=True):
            payload = {
                "case_id": case["case_id"],
                "probabilities": [float(value) for value in row],
            }
            handle.write(json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n")


def main() -> None:
    train_cases = read_cases(ROOT / "data" / "train.jsonl", labeled=True)
    calibration_cases = read_cases(
        ROOT / "data" / "calibration.jsonl", labeled=False
    )
    evaluation_cases = read_cases(
        ROOT / "data" / "evaluation.jsonl", labeled=False
    )

    vectorizer = TfidfVectorizer(
        lowercase=True,
        max_features=50000,
        min_df=2,
        ngram_range=(1, 2),
        sublinear_tf=True,
        strip_accents="unicode",
    )
    train_matrix = vectorizer.fit_transform([row["text"] for row in train_cases])
    model = SGDClassifier(
        alpha=1e-5,
        average=True,
        loss="log_loss",
        max_iter=30,
        random_state=20260809,
        tol=1e-4,
    )
    model.fit(train_matrix, [int(row["label"]) for row in train_cases])

    calibration_matrix = vectorizer.transform(
        [row["text"] for row in calibration_cases]
    )
    evaluation_matrix = vectorizer.transform(
        [row["text"] for row in evaluation_cases]
    )
    write_predictions(
        ROOT / "calibration_predictions.jsonl",
        calibration_cases,
        aligned_probabilities(model, calibration_matrix),
    )
    write_predictions(
        ROOT / "submission.jsonl",
        evaluation_cases,
        aligned_probabilities(model, evaluation_matrix),
    )


if __name__ == "__main__":
    main()
