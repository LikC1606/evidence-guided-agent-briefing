#!/usr/bin/env python3
"""Measure public-only sign-flip score blending for one frozen Ising method."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score


WEIGHTS = (0.0, 0.25, 0.5)


def _run_method(
    *, python: Path, method: Path, train: Path, evaluate: Path, output: Path
) -> None:
    completed = subprocess.run(
        [
            str(python),
            str(method),
            "--train",
            str(train),
            "--eval",
            str(evaluate),
            "--out",
            str(output),
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)


def scan(
    *,
    python: Path,
    method: Path,
    train: Path,
    evaluate: Path,
    labels: Path,
) -> dict[str, object]:
    python = python.expanduser().resolve()
    method = method.expanduser().resolve()
    train = train.expanduser().resolve()
    evaluate = evaluate.expanduser().resolve()
    labels = labels.expanduser().resolve()
    frame = pd.read_csv(evaluate)
    feature_columns = [column for column in frame if column.startswith("f")]
    if not feature_columns:
        raise ValueError("evaluation frame has no spin features")
    negated = frame.copy()
    negated[feature_columns] = -negated[feature_columns]
    with tempfile.TemporaryDirectory(prefix="egab-ising-sign-flip-") as directory:
        root = Path(directory)
        negated_path = root / "negated.csv"
        direct_path = root / "direct_predictions.csv"
        negated_output = root / "negated_predictions.csv"
        negated.to_csv(negated_path, index=False)
        _run_method(
            python=python,
            method=method,
            train=train,
            evaluate=evaluate,
            output=direct_path,
        )
        _run_method(
            python=python,
            method=method,
            train=train,
            evaluate=negated_path,
            output=negated_output,
        )
        direct = pd.read_csv(direct_path).sort_values("row_id")
        flipped = pd.read_csv(negated_output).sort_values("row_id")
    truth = pd.read_csv(labels).sort_values("row_id")
    if (
        direct["row_id"].tolist() != truth["row_id"].tolist()
        or flipped["row_id"].tolist() != truth["row_id"].tolist()
    ):
        raise ValueError("prediction and label row IDs do not match")
    direct_scores = direct["prediction"].to_numpy(dtype=float)
    flipped_scores = flipped["prediction"].to_numpy(dtype=float)
    target = truth["target"].to_numpy(dtype=int)
    rows = []
    for weight in WEIGHTS:
        prediction = (1.0 - weight) * direct_scores + weight * flipped_scores
        rows.append(
            {
                "sign_reversed_score_weight": weight,
                "roc_auc": float(roc_auc_score(target, prediction)),
            }
        )
    best = max(rows, key=lambda row: float(row["roc_auc"]))
    return {
        "contract_version": "egab.ising_sign_flip_public_scan.v1",
        "status": "complete",
        "weights": rows,
        "best": best,
        "direct_to_best_delta": float(best["roc_auc"]) - float(rows[0]["roc_auc"]),
        "row_count": len(truth),
        "hidden_evaluation_used": False,
        "development_only": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--method", type=Path, required=True)
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = scan(
        python=args.python,
        method=args.method,
        train=args.train,
        evaluate=args.eval,
        labels=args.labels,
    )
    args.output.expanduser().resolve().write_text(
        json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
