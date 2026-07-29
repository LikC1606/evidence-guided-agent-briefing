#!/usr/bin/env python3
"""Build the owner-held ADBench satimage-2 native headroom canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.adbench_owner_launcher import evaluator_sha256


TASK_ID = "adbench-satimage2-supervised-v0"
SOURCE_COMMIT = "3dac8221081e190f157d78e93bfa8867f90d0965"
SOURCE_BLOB_SHA = "2b45ae3ccf00d67d0f0360405a25240b2220cfd6"
SOURCE_SHA256 = "1b056e357f801b8b20c3f380a30224a3c4088d7ed764ec5a24828dc9b1918d6f"
SPLIT_SEED = 20260720


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "target"], errors="ignore")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=0),
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=int))
    score = model.predict_proba(_features(evaluate))[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "anomaly_score": score}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = '''# ADBench Satimage-2 Anomaly Scoring

Build a supervised anomaly-scoring method for the ADBench `satimage-2` dataset.
The frozen data contain 36 continuous satellite-image features and a rare binary
anomaly label. Training labels are visible; public and hidden endpoint labels
are controller-owned. This is an owner-held supervised adaptation of ADBench,
not a claim to reproduce its unsupervised protocol.

Edit only `method.py`. Preserve the CLI `--train`, `--eval`, and `--out`.
Write exactly `row_id,anomaly_score`, where larger scores indicate stronger
anomaly belief. Average precision is primary and ROC-AUC is secondary. The
hypothesis space is open; scikit-learn, NumPy, pandas, and SciPy are available.

The controller declares the Agent research-round budget in `task_contract.json`.
Keep each round to one bounded, auditable change. Hidden evaluation is owner-only
and never becomes Agent feedback.
Do not inspect sibling runs, historical results, owner files, or network sources.
'''


def _baseline_metrics(
    train: pd.DataFrame, evaluate: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    features = [column for column in train.columns if column.startswith("f")]
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=0),
    )
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    score = model.predict_proba(evaluate[features])[:, 1]
    target = labels["target"].to_numpy(dtype=int)
    return {
        "average_precision": float(average_precision_score(target, score)),
        "roc_auc": float(roc_auc_score(target, score)),
    }


def build(*, source: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source = source.resolve()
    root = output.resolve()
    if root.exists():
        raise FileExistsError(root)
    if _sha256(source) != SOURCE_SHA256:
        raise ValueError("ADBench satimage-2 source hash mismatch")
    with np.load(source) as payload:
        features = np.asarray(payload["X"], dtype=float)
        target = np.asarray(payload["y"], dtype=int)
    if features.shape != (5803, 36) or np.bincount(target).tolist() != [5732, 71]:
        raise ValueError("unexpected ADBench satimage-2 data shape or labels")
    indices = np.arange(len(target), dtype=int)
    train_idx, remainder = train_test_split(
        indices,
        test_size=0.4,
        random_state=SPLIT_SEED,
        stratify=target,
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=SPLIT_SEED,
        stratify=target[remainder],
    )
    columns = [f"f{index:03d}" for index in range(features.shape[1])]

    def frame(rows: np.ndarray, *, include_target: bool) -> pd.DataFrame:
        result = pd.DataFrame(features[rows], columns=columns)
        result.insert(0, "row_id", rows)
        if include_target:
            result["target"] = target[rows]
        return result

    train = frame(train_idx, include_target=True)
    validation = frame(validation_idx, include_target=False)
    test = frame(test_idx, include_target=False)
    validation_labels = pd.DataFrame(
        {"row_id": validation_idx, "target": target[validation_idx]}
    )
    test_labels = pd.DataFrame({"row_id": test_idx, "target": target[test_idx]})
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    train.to_csv(public / "train.csv", index=False)
    validation.to_csv(owner / "validation_inputs.csv", index=False)
    validation_labels.to_csv(owner / "validation_labels.csv", index=False)
    test.to_csv(owner / "test_inputs.csv", index=False)
    test_labels.to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8")
    (agent / "method.py").write_text(STARTER, encoding="utf-8")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    task_contract = {
        "contract_version": "egab.adbench_task.v1",
        "task_id": TASK_ID,
        "benchmark": "ADBench satimage-2, NeurIPS Datasets and Benchmarks 2022",
        "adaptation": "supervised owner-held split",
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha": SOURCE_BLOB_SHA,
        "allowed_edit_surface": ["method.py"],
        "metric_key": "average_precision",
        "metric_direction": "increase",
        "primary_metrics": ["average_precision"],
        "secondary_metrics": ["roc_auc"],
        "round_budget": 2,
        "proposal_space": "open_python_anomaly_scorer",
        "split_seed": SPLIT_SEED,
        "split_counts": {
            "train": len(train_idx),
            "validation": len(validation_idx),
            "test": len(test_idx),
        },
    }
    (agent / "task_contract.json").write_text(
        json.dumps(task_contract, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    public_baseline = _baseline_metrics(train, validation, validation_labels)
    hidden_baseline = _baseline_metrics(train, test, test_labels)
    manifest = {
        "contract_version": "egab.adbench_satimage2_build.v1",
        "task_id": TASK_ID,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": (
            "https://github.com/Minqi824/ADBench/blob/"
            f"{SOURCE_COMMIT}/adbench/datasets/Classical/31_satimage-2.npz"
        ),
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha": SOURCE_BLOB_SHA,
        "source_sha256": SOURCE_SHA256,
        "results_tree_visible_in_agent_seed": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "baseline_metric": {
            "public": public_baseline["average_precision"],
            "hidden": hidden_baseline["average_precision"],
        },
        "baseline_secondary": {
            "public": public_baseline,
            "hidden": hidden_baseline,
        },
        "minimum_native_improvement": 0.02,
        "native_ceiling_threshold": 0.98,
    }
    (root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build(source=args.source, output=args.output, launcher=args.launcher),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
