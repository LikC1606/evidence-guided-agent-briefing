#!/usr/bin/env python3
"""Build anonymous ordered-vector candidates for a V14 Native headroom gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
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

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.task_prior_contracts import atomic_write_json


PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
PMLB_REPO_URL = "https://github.com/EpistasisLab/pmlb"
PMLB_PAPER_URL = "https://doi.org/10.1186/s13040-017-0154-4"
UCI_DATASET_URL = "https://archive.ics.uci.edu/dataset/166/hill+valley"
SOURCE_SHA256 = {
    "Hill_Valley_with_noise": "519d15a29a75c6449b8492b38f7f626865da61a392c1b69a1aa51ce2cf5a802a",
    "Hill_Valley_without_noise": "c3fd942d6e092d477236c2fd28f5277030a248ded8b1be1b42f999305dd48be7",
}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_dataset: str
    split_seed: int
    row_seed: int


TASKS = (
    TaskSpec("anon-vector-e-v0", "Hill_Valley_with_noise", 202607261, 4817),
    TaskSpec("anon-vector-f-v0", "Hill_Valley_without_noise", 202607262, 9323),
)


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
        LogisticRegression(max_iter=3000, random_state=0),
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(_features(evaluate))[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = """# Anonymous Numeric Vector Classification

Predict a balanced binary target from 100 anonymized numeric features. The
visible training labels, public endpoint, and hidden endpoint are disjoint.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is a finite score and higher means class
1. ROC-AUC is primary and average precision is secondary. The hypothesis and
Python program spaces are open; scikit-learn, NumPy, pandas, and SciPy are
available. Each evaluation must finish within 120 seconds.

The research-round budget is declared in `task_contract.json`. Hidden evaluation
is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset_path(source_root: Path, dataset: str) -> Path:
    return source_root / "datasets" / dataset / f"{dataset}.tsv.gz"


def _baseline(
    train: pd.DataFrame, inputs: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    features = [column for column in train if column.startswith("f")]
    model = make_pipeline(
        StandardScaler(), LogisticRegression(max_iter=3000, random_state=0)
    )
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(inputs[features])[:, 1]
    target = labels["target"].to_numpy(dtype=int)
    return {
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
    }


def _ordered_shape_score(frame: pd.DataFrame, features: list[str]) -> np.ndarray:
    values = frame[features].to_numpy(dtype=float)
    edge_level = np.median(np.column_stack((values[:, :10], values[:, -10:])), axis=1)
    centered = values - edge_level[:, None]
    return centered.max(axis=1) + centered.min(axis=1)


def _shape_probe(
    train: pd.DataFrame, inputs: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    features = [column for column in train if column.startswith("f")]
    train_score = _ordered_shape_score(train, features)
    train_auc = float(roc_auc_score(train["target"], train_score))
    direction = 1.0 if train_auc >= 0.5 else -1.0
    prediction = direction * _ordered_shape_score(inputs, features)
    target = labels["target"].to_numpy(dtype=int)
    return {
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
        "direction_learned_from_train": direction,
    }


def _build_task(
    *, source_root: Path, output: Path, launcher: Path, spec: TaskSpec
) -> dict[str, Any]:
    source_path = _dataset_path(source_root, spec.source_dataset)
    if not source_path.is_file() or _sha256(source_path) != SOURCE_SHA256[
        spec.source_dataset
    ]:
        raise ValueError(f"PMLB source identity mismatch: {spec.source_dataset}")
    frame = pd.read_csv(source_path, sep="\t")
    if frame.shape != (1212, 101) or sorted(frame["target"].unique()) != [0, 1]:
        raise ValueError(f"unexpected ordered-vector source: {spec.source_dataset}")
    source_features = [column for column in frame if column != "target"]
    generator = np.random.default_rng(spec.row_seed)
    source_row_order = generator.permutation(len(frame))
    anonymous = frame.iloc[source_row_order][source_features].reset_index(drop=True)
    feature_mapping = {
        f"f{index:03d}": source_feature
        for index, source_feature in enumerate(source_features)
    }
    anonymous = anonymous.rename(
        columns={source: target for target, source in feature_mapping.items()}
    )
    anonymous.insert(0, "row_id", [f"r{index:06d}" for index in range(len(frame))])
    anonymous["target"] = frame.iloc[source_row_order]["target"].to_numpy(dtype=int)

    indices = np.arange(len(anonymous))
    train_idx, remainder = train_test_split(
        indices,
        train_size=0.1,
        random_state=spec.split_seed,
        stratify=anonymous["target"],
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=spec.split_seed,
        stratify=anonymous.iloc[remainder]["target"],
    )
    train = anonymous.iloc[train_idx].sort_values("row_id").reset_index(drop=True)
    validation = anonymous.iloc[validation_idx].sort_values("row_id").reset_index(drop=True)
    test = anonymous.iloc[test_idx].sort_values("row_id").reset_index(drop=True)
    features = list(feature_mapping)

    root = output / spec.task_id
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    train.to_csv(public / "train.csv", index=False)
    validation[["row_id", *features]].to_csv(owner / "validation_inputs.csv", index=False)
    validation[["row_id", "target"]].to_csv(owner / "validation_labels.csv", index=False)
    test[["row_id", *features]].to_csv(owner / "test_inputs.csv", index=False)
    test[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "source_dataset": spec.source_dataset,
            "source_commit": PMLB_COMMIT,
            "source_sha256": SOURCE_SHA256[spec.source_dataset],
            "source_row_order": source_row_order.tolist(),
            "feature_mapping": feature_mapping,
            "source_feature_order_preserved": True,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    split_counts = {"train": len(train), "validation": len(validation), "test": len(test)}
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.anonymous_numeric_vector_task.v1",
            "task_id": spec.task_id,
            "benchmark": "anonymous owner-held numeric vector classification",
            "adaptation": "owner-held stratified 10/45/45 low-label split with anonymous rows and columns",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 3,
            "proposal_space": "open_python_binary_classifier",
            "split_counts": split_counts,
        },
    )
    public_baseline = _baseline(
        train, validation[["row_id", *features]], validation[["row_id", "target"]]
    )
    hidden_baseline = _baseline(
        train, test[["row_id", *features]], test[["row_id", "target"]]
    )
    public_probe = _shape_probe(
        train, validation[["row_id", *features]], validation[["row_id", "target"]]
    )
    hidden_probe = _shape_probe(
        train, test[["row_id", *features]], test[["row_id", "target"]]
    )
    manifest = {
        "contract_version": "egab.pmlb_ordered_shape_candidate.v1",
        "task_id": spec.task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "source_commit": PMLB_COMMIT,
        "source_dataset": spec.source_dataset,
        "source_sha256": SOURCE_SHA256[spec.source_dataset],
        "source_urls": {
            "pmlb_repository": PMLB_REPO_URL,
            "pmlb_paper": PMLB_PAPER_URL,
            "uci_dataset": UCI_DATASET_URL,
        },
        "agent_source_identity_hidden": True,
        "source_feature_order_preserved_but_semantics_hidden": True,
        "split_seed": spec.split_seed,
        "row_seed": spec.row_seed,
        "split_counts": split_counts,
        "evaluation_regime": "low_label_sample_efficiency",
        "train_fraction": 0.1,
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_metric": {
            "public": public_baseline["roc_auc"],
            "hidden": hidden_baseline["roc_auc"],
        },
        "baseline_secondary": {"public": public_baseline, "hidden": hidden_baseline},
        "owner_only_ordered_shape_probe": {"public": public_probe, "hidden": hidden_probe},
        "minimum_native_improvement": 0.02,
        "native_ceiling_threshold": 0.95,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "prior_package_built": False,
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
    }
    atomic_write_json(root / "build_manifest.json", manifest)
    return manifest


def build_suite(*, source_root: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    manifests = [
        _build_task(source_root=source, output=root, launcher=launcher_path, spec=spec)
        for spec in TASKS
    ]
    suite = {
        "contract_version": "egab.pmlb_ordered_shape_candidate_suite.v1",
        "status": "ready_for_native_headroom",
        "task_ids": [spec.task_id for spec in TASKS],
        "source_commit": PMLB_COMMIT,
        "prior_package_built": False,
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "tasks": manifests,
    }
    atomic_write_json(root / "SUITE_MANIFEST.json", suite)
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_suite(
        source_root=args.source_root, output=args.output, launcher=args.launcher
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
