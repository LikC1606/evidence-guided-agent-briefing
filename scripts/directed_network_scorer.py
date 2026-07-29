#!/usr/bin/env python3
"""Deterministic AUPRC/AUROC scoring for ranked directed networks."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


EDGE_COLUMNS = ["source", "target", "score"]
GOLD_COLUMNS = ["source", "target", "label"]


def invalid_metrics(reason: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "reason": reason,
        "auprc": 0.0,
        "auroc": 0.0,
        "edge_count": 0,
        "positive_edge_count": 0,
    }


def _read_table(path: Path, columns: list[str]) -> pd.DataFrame:
    frame = pd.read_csv(path, sep="\t")
    if list(frame.columns) != columns:
        raise ValueError(f"expected columns {columns}, found {list(frame.columns)}")
    if frame.empty:
        raise ValueError("edge table is empty")
    return frame


def _edge_keys(frame: pd.DataFrame) -> pd.Series:
    source = frame["source"].astype(str)
    target = frame["target"].astype(str)
    if (source.str.len() == 0).any() or (target.str.len() == 0).any():
        raise ValueError("edge endpoints must be non-empty")
    if (source == target).any():
        raise ValueError("self-interactions are not allowed")
    keys = source + "\0" + target
    if keys.duplicated().any():
        raise ValueError("directed edge pairs must be unique")
    return keys


def validate_submission(
    gold_path: Path, submission_path: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gold = _read_table(gold_path, GOLD_COLUMNS)
    submission = _read_table(submission_path, EDGE_COLUMNS)
    gold_keys = _edge_keys(gold)
    submission_keys = _edge_keys(submission)
    if len(gold) != len(submission) or set(gold_keys) != set(submission_keys):
        raise ValueError(
            "submission must cover every directed non-self edge exactly once"
        )
    labels = pd.to_numeric(gold["label"], errors="raise")
    if not labels.isin([0, 1]).all() or labels.nunique() != 2:
        raise ValueError("gold labels must be binary and contain both classes")
    scores = pd.to_numeric(submission["score"], errors="raise")
    if not scores.map(math.isfinite).all():
        raise ValueError("submission scores must be finite")
    normalized = submission.assign(score=scores, _key=submission_keys)
    ordered = normalized.set_index("_key").loc[list(gold_keys)].reset_index(drop=True)
    return gold.assign(label=labels.astype(int)), ordered


def score_submission(gold_path: Path, submission_path: Path) -> dict[str, Any]:
    gold, submission = validate_submission(gold_path, submission_path)
    labels = gold["label"].to_numpy(dtype=int)
    scores = submission["score"].to_numpy(dtype=float)
    return {
        "status": "ok",
        "auprc": float(average_precision_score(labels, scores)),
        "auroc": float(roc_auc_score(labels, scores)),
        "edge_count": int(len(labels)),
        "positive_edge_count": int(labels.sum()),
        "positive_edge_rate": float(labels.mean()),
    }
