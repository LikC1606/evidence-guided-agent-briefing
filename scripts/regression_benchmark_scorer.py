#!/usr/bin/env python3
"""Frozen prediction scorer for the held-out scientific regression suite."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


INVALID_ERROR = 1_000_000.0


def _load_labels(path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if list(frame.columns) != ["row_id", "target"]:
        raise ValueError("labels must contain exactly row_id,target")
    if frame["row_id"].duplicated().any():
        raise ValueError("label row_id values must be unique")
    values = frame["target"].to_numpy(dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("labels contain non-finite values")
    return frame


def _load_submission(path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if list(frame.columns) != ["row_id", "prediction"]:
        raise ValueError("submission must contain exactly row_id,prediction")
    if frame["row_id"].duplicated().any():
        raise ValueError("submission row_id values must be unique")
    values = frame["prediction"].to_numpy(dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("submission contains non-finite predictions")
    return frame


def _nasa_score(error: np.ndarray) -> float:
    penalties = np.where(
        error < 0.0,
        np.exp(np.minimum(-error / 13.0, 50.0)) - 1.0,
        np.exp(np.minimum(error / 10.0, 50.0)) - 1.0,
    )
    return float(np.sum(penalties))


def score_predictions(
    labels_path: str | Path,
    submission_path: str | Path,
    *,
    include_nasa_score: bool = False,
) -> dict[str, Any]:
    labels = _load_labels(labels_path)
    submission = _load_submission(submission_path)
    expected_ids = set(labels["row_id"].tolist())
    actual_ids = set(submission["row_id"].tolist())
    if actual_ids != expected_ids or len(labels) != len(submission):
        raise ValueError("submission row IDs do not match evaluator row IDs")
    merged = labels.merge(submission, on="row_id", how="inner", validate="one_to_one")
    actual = merged["target"].to_numpy(dtype=float)
    predicted = merged["prediction"].to_numpy(dtype=float)
    error = predicted - actual
    mse = float(np.mean(np.square(error)))
    mae = float(np.mean(np.abs(error)))
    denominator = float(np.sum(np.square(actual - np.mean(actual))))
    r2 = 1.0 - float(np.sum(np.square(error))) / denominator if denominator > 0.0 else 0.0
    metrics: dict[str, Any] = {
        "schema_version": 1,
        "status": "ok",
        "rmse": math.sqrt(mse),
        "mae": mae,
        "r2": r2,
        "prediction_count": len(merged),
        "invalid_count": 0,
    }
    if include_nasa_score:
        metrics["nasa_score"] = _nasa_score(error)
    return metrics


def invalid_metrics(message: str, *, include_nasa_score: bool) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "schema_version": 1,
        "status": "invalid",
        "rmse": INVALID_ERROR,
        "mae": INVALID_ERROR,
        "r2": -INVALID_ERROR,
        "prediction_count": 0,
        "invalid_count": 1,
        "error": message,
    }
    if include_nasa_score:
        metrics["nasa_score"] = INVALID_ERROR
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--nasa-score", action="store_true")
    args = parser.parse_args()
    try:
        metrics = score_predictions(
            args.labels,
            args.submission,
            include_nasa_score=args.nasa_score,
        )
    except Exception as exc:
        metrics = invalid_metrics(str(exc), include_nasa_score=args.nasa_score)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    return 0 if metrics["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
