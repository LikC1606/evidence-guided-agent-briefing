#!/usr/bin/env python3
"""Deterministic macro AUROC/AUPRC scoring for anomaly trajectories."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


SUBMISSION_COLUMNS = ["case_id", "sample_id", "score"]
GOLD_COLUMNS = ["case_id", "sample_id", "label"]


def invalid_metrics(reason: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "reason": reason,
        "auroc": 0.0,
        "auprc": 0.0,
        "case_count": 0,
        "sample_count": 0,
        "positive_sample_count": 0,
    }


def _read_table(path: Path, columns: list[str]) -> pd.DataFrame:
    frame = pd.read_csv(path, sep="\t")
    if list(frame.columns) != columns:
        raise ValueError(f"expected columns {columns}, found {list(frame.columns)}")
    if frame.empty:
        raise ValueError("trajectory table is empty")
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


def validate_submission(
    gold_path: Path, submission_path: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gold, gold_keys = _normalize_keys(_read_table(gold_path, GOLD_COLUMNS))
    submission, submission_keys = _normalize_keys(
        _read_table(submission_path, SUBMISSION_COLUMNS)
    )
    if len(gold) != len(submission) or set(gold_keys) != set(submission_keys):
        raise ValueError("submission must cover every case sample exactly once")

    labels = pd.to_numeric(gold["label"], errors="raise")
    if not labels.isin([0, 1]).all():
        raise ValueError("gold labels must be binary")
    for case_id, case_labels in gold.assign(label=labels).groupby(
        "case_id", sort=True
    )["label"]:
        if case_labels.nunique() != 2:
            raise ValueError(f"gold case {case_id} must contain both classes")

    scores = pd.to_numeric(submission["score"], errors="raise")
    if not scores.map(math.isfinite).all():
        raise ValueError("submission scores must be finite")
    normalized = submission.assign(score=scores, _key=submission_keys)
    ordered = normalized.set_index("_key").loc[list(gold_keys)].reset_index(drop=True)
    return gold.assign(label=labels.astype(int)), ordered


def score_submission(gold_path: Path, submission_path: Path) -> dict[str, Any]:
    gold, submission = validate_submission(gold_path, submission_path)
    rows: list[dict[str, Any]] = []
    for case_id, indices in gold.groupby("case_id", sort=True).groups.items():
        labels = gold.loc[indices, "label"].to_numpy(dtype=int)
        scores = submission.loc[indices, "score"].to_numpy(dtype=float)
        rows.append(
            {
                "case_id": str(case_id),
                "auroc": float(roc_auc_score(labels, scores)),
                "auprc": float(average_precision_score(labels, scores)),
                "sample_count": int(len(labels)),
                "positive_sample_count": int(labels.sum()),
                "positive_sample_rate": float(labels.mean()),
            }
        )
    return {
        "status": "ok",
        "auroc": sum(row["auroc"] for row in rows) / len(rows),
        "auprc": sum(row["auprc"] for row in rows) / len(rows),
        "case_count": len(rows),
        "sample_count": int(sum(row["sample_count"] for row in rows)),
        "positive_sample_count": int(
            sum(row["positive_sample_count"] for row in rows)
        ),
        "aggregation": "macro_mean_over_trajectories",
        "per_case": rows,
    }
