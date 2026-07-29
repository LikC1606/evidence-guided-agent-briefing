#!/usr/bin/env python3
"""Shared builder for frozen owner-held ADBench tabular tasks."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.adbench_owner_launcher import evaluator_sha256


SOURCE_COMMIT = "3dac8221081e190f157d78e93bfa8867f90d0965"


@dataclass(frozen=True)
class AdbenchTabularTaskSpec:
    task_id: str
    dataset_name: str
    source_filename: str
    source_blob_sha: str
    source_sha256: str
    expected_shape: tuple[int, int]
    expected_label_counts: tuple[int, int]
    split_seed: int
    feature_description: str
    minimum_native_improvement: float = 0.02
    native_ceiling_threshold: float = 0.98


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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _program(spec: AdbenchTabularTaskSpec) -> str:
    return f'''# ADBench {spec.dataset_name} Anomaly Scoring

Build a supervised anomaly-scoring method for the ADBench `{spec.dataset_name}`
dataset. The frozen data contain {spec.feature_description} and a binary anomaly
label. Training labels are visible; public and hidden endpoint labels are
controller-owned. This is an owner-held supervised adaptation of ADBench, not a
claim to reproduce its unsupervised protocol.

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


def build_adbench_tabular_canary(
    *,
    spec: AdbenchTabularTaskSpec,
    source: Path,
    output: Path,
    launcher: Path,
) -> dict[str, Any]:
    source = source.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if source.name != spec.source_filename or _sha256(source) != spec.source_sha256:
        raise ValueError(f"ADBench {spec.dataset_name} source identity mismatch")
    with np.load(source) as payload:
        features = np.asarray(payload["X"], dtype=float)
        target = np.asarray(payload["y"], dtype=int).reshape(-1)
    if features.shape != spec.expected_shape or tuple(np.bincount(target)) != (
        spec.expected_label_counts
    ):
        raise ValueError(f"unexpected ADBench {spec.dataset_name} data shape or labels")

    indices = np.arange(len(target), dtype=int)
    train_idx, remainder = train_test_split(
        indices,
        test_size=0.4,
        random_state=spec.split_seed,
        stratify=target,
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=spec.split_seed,
        stratify=target[remainder],
    )
    columns = [f"f{index:04d}" for index in range(features.shape[1])]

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
    (agent / "program.md").write_text(_program(spec), encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    task_contract = {
        "contract_version": "egab.adbench_task.v1",
        "task_id": spec.task_id,
        "benchmark": (
            f"ADBench {spec.dataset_name}, NeurIPS Datasets and Benchmarks 2022"
        ),
        "adaptation": "supervised owner-held split",
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha": spec.source_blob_sha,
        "allowed_edit_surface": ["method.py"],
        "metric_key": "average_precision",
        "metric_direction": "increase",
        "primary_metrics": ["average_precision"],
        "secondary_metrics": ["roc_auc"],
        "round_budget": 2,
        "proposal_space": "open_python_anomaly_scorer",
        "split_seed": spec.split_seed,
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
        "contract_version": "egab.adbench_tabular_build.v1",
        "task_id": spec.task_id,
        "dataset_name": spec.dataset_name,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": (
            "https://github.com/Minqi824/ADBench/blob/"
            f"{SOURCE_COMMIT}/adbench/datasets/Classical/{spec.source_filename}"
        ),
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha": spec.source_blob_sha,
        "source_sha256": spec.source_sha256,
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
        "minimum_native_improvement": spec.minimum_native_improvement,
        "native_ceiling_threshold": spec.native_ceiling_threshold,
    }
    (root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
