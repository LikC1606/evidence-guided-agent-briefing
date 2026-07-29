#!/usr/bin/env python3
"""Deterministic domain-macro scoring for multiclass predictions."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score


SUBMISSION_COLUMNS = ["case_id", "sample_id", "prediction"]
GOLD_COLUMNS = ["case_id", "sample_id", "label"]


def invalid_metrics(reason: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "reason": reason,
        "balanced_accuracy": 0.0,
        "macro_f1": 0.0,
        "accuracy": 0.0,
        "case_count": 0,
        "sample_count": 0,
    }


def _read_table(path: Path, columns: list[str]) -> pd.DataFrame:
    frame = pd.read_csv(path, sep="\t")
    if list(frame.columns) != columns:
        raise ValueError(f"expected columns {columns}, found {list(frame.columns)}")
    if frame.empty:
        raise ValueError("classification table is empty")
    return frame


def _normalize_keys(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    case_ids = frame["case_id"].astype(str)
    if (case_ids.str.len() == 0).any():
        raise ValueError("case_id values must be non-empty")
    sample_ids = pd.to_numeric(frame["sample_id"], errors="raise")
    if not sample_ids.map(math.isfinite).all():
        raise ValueError("sample_id values must be finite")
    if not (sample_ids == sample_ids.astype(int)).all():
        raise ValueError("sample_id values must be integers")
    sample_ids = sample_ids.astype(int)
    keys = case_ids + "\0" + sample_ids.astype(str)
    if keys.duplicated().any():
        raise ValueError("case_id and sample_id pairs must be unique")
    return frame.assign(case_id=case_ids, sample_id=sample_ids), keys


def _integer_labels(values: pd.Series, name: str) -> pd.Series:
    numeric = pd.to_numeric(values, errors="raise")
    if not numeric.map(math.isfinite).all():
        raise ValueError(f"{name} values must be finite")
    if not (numeric == numeric.astype(int)).all():
        raise ValueError(f"{name} values must be integers")
    return numeric.astype(int)


def validate_submission(
    gold_path: Path, submission_path: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gold, gold_keys = _normalize_keys(_read_table(gold_path, GOLD_COLUMNS))
    submission, submission_keys = _normalize_keys(
        _read_table(submission_path, SUBMISSION_COLUMNS)
    )
    if len(gold) != len(submission) or set(gold_keys) != set(submission_keys):
        raise ValueError("submission must cover every case sample exactly once")

    labels = _integer_labels(gold["label"], "label")
    predictions = _integer_labels(submission["prediction"], "prediction")
    allowed = set(labels)
    if not set(predictions).issubset(allowed):
        raise ValueError("predictions contain a class absent from the gold label space")
    normalized = submission.assign(prediction=predictions, _key=submission_keys)
    ordered = normalized.set_index("_key").loc[list(gold_keys)].reset_index(drop=True)
    return gold.assign(label=labels), ordered


def score_submission(gold_path: Path, submission_path: Path) -> dict[str, Any]:
    gold, submission = validate_submission(gold_path, submission_path)
    rows: list[dict[str, Any]] = []
    for case_id, indices in gold.groupby("case_id", sort=True).groups.items():
        labels = gold.loc[indices, "label"].to_numpy(dtype=int)
        predictions = submission.loc[indices, "prediction"].to_numpy(dtype=int)
        case_classes = sorted(set(labels))
        rows.append(
            {
                "case_id": str(case_id),
                "balanced_accuracy": float(
                    balanced_accuracy_score(labels, predictions)
                ),
                "macro_f1": float(
                    f1_score(
                        labels,
                        predictions,
                        labels=case_classes,
                        average="macro",
                        zero_division=0,
                    )
                ),
                "accuracy": float(accuracy_score(labels, predictions)),
                "sample_count": int(len(labels)),
                "class_count": int(len(case_classes)),
            }
        )
    return {
        "status": "ok",
        "balanced_accuracy": sum(row["balanced_accuracy"] for row in rows)
        / len(rows),
        "macro_f1": sum(row["macro_f1"] for row in rows) / len(rows),
        "accuracy": sum(row["accuracy"] for row in rows) / len(rows),
        "case_count": len(rows),
        "sample_count": int(sum(row["sample_count"] for row in rows)),
        "aggregation": "macro_mean_over_domains",
        "per_case": rows,
    }
