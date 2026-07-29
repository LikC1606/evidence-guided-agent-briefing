#!/usr/bin/env python3
"""Build an owner-held Matbench glass classification canary."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.matbench_classification_owner_launcher import evaluator_sha256


TASK_ID = "matbench-glass-classification-v0"
MATBENCH_COMMIT = "936176db18ca4cd7b38cbd957c017a5bac770c6b"
MATMINER_COMMIT = "8ddb18c74064ab3668d7b5aed7c360abdfdae5de"
SOURCE_SHA256 = "36beb654e2a463ee2a6572105bea0ca2961eee7c7b26a25377bff2c3b338e53a"
SPLIT_SHA256 = "94c17bc3dac32c67d33d69289927a5fec174497e74bbc47293e23d3d147e9a6d"
SPLIT_BLOB_SHA = "ca9d0d157b31cadb7d99ba7c404cd96cfa09cad9"
DEFAULT_HIDDEN_FOLD = 0
DEFAULT_PUBLIC_FOLD = 1
OFFICIAL_FOLDS = tuple(range(5))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


STARTER = '''from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\\.?[0-9]*)")


def _composition(formula: str) -> dict[str, float]:
    values: dict[str, float] = {}
    for element, raw_amount in FORMULA_TOKEN.findall(formula):
        amount = float(raw_amount) if raw_amount else 1.0
        values[element] = values.get(element, 0.0) + amount
    total = sum(values.values())
    if total <= 0:
        raise ValueError(f"unparseable composition: {formula}")
    return {element: amount / total for element, amount in values.items()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = make_pipeline(
        DictVectorizer(sparse=False),
        StandardScaler(),
        LogisticRegression(C=1.0, max_iter=2000),
    )
    model.fit(
        [_composition(value) for value in train["composition"]],
        train["target"].to_numpy(dtype=int),
    )
    prediction = model.predict_proba(
        [_composition(value) for value in evaluate["composition"]]
    )[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM_TEMPLATE = '''# Matbench Glass Formation

Predict bulk metallic glass-forming ability from chemical composition on the
Matbench `glass` task. The hidden endpoint is official fold {hidden_fold}; the
public endpoint is disjoint official fold {public_fold}. Remaining labels are
visible training data.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is a finite score and higher means more
likely glass-forming. ROC-AUC is primary and average precision is secondary.
The hypothesis space is open; scikit-learn, NumPy, pandas, and SciPy are
available.

The controller declares the Agent research-round budget in `task_contract.json`.
Hidden evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
'''


FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\.?[0-9]*)")


def _composition(formula: str) -> dict[str, float]:
    values: dict[str, float] = {}
    for element, raw_amount in FORMULA_TOKEN.findall(formula):
        amount = float(raw_amount) if raw_amount else 1.0
        values[element] = values.get(element, 0.0) + amount
    total = sum(values.values())
    if total <= 0:
        raise ValueError(f"unparseable composition: {formula}")
    return {element: amount / total for element, amount in values.items()}


def _baseline_metrics(
    train: pd.DataFrame, evaluate: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    model = make_pipeline(
        DictVectorizer(sparse=False),
        StandardScaler(),
        LogisticRegression(C=1.0, max_iter=2000),
    )
    model.fit(
        [_composition(value) for value in train["composition"]],
        train["target"].to_numpy(dtype=int),
    )
    prediction = model.predict_proba(
        [_composition(value) for value in evaluate["composition"]]
    )[:, 1]
    target = labels["target"].to_numpy(dtype=int)
    return {
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
    }


def _validate_folds(*, hidden_fold: int, public_fold: int) -> None:
    if hidden_fold not in OFFICIAL_FOLDS or public_fold not in OFFICIAL_FOLDS:
        raise ValueError(f"folds must be in {OFFICIAL_FOLDS}")
    if hidden_fold == public_fold:
        raise ValueError("hidden and public folds must be distinct")


def build(
    *,
    source: Path,
    split_source: Path,
    output: Path,
    launcher: Path,
    hidden_fold: int = DEFAULT_HIDDEN_FOLD,
    public_fold: int = DEFAULT_PUBLIC_FOLD,
) -> dict[str, Any]:
    source = source.resolve()
    split_source = split_source.resolve()
    root = output.resolve()
    if root.exists():
        raise FileExistsError(root)
    _validate_folds(hidden_fold=hidden_fold, public_fold=public_fold)
    if _sha256(source) != SOURCE_SHA256:
        raise ValueError("Matbench glass source hash mismatch")
    if _sha256(split_source) != SPLIT_SHA256:
        raise ValueError("Matbench split source hash mismatch")
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    if payload.get("columns") != ["composition", "gfa"]:
        raise ValueError("unexpected Matbench glass columns")
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) != 5680:
        raise ValueError("unexpected Matbench glass row count")

    split_payload = json.loads(split_source.read_text(encoding="utf-8"))
    official = split_payload["splits"]["matbench_glass"]
    public_ids = set(official[f"fold_{public_fold}"]["test"])
    hidden_ids = set(official[f"fold_{hidden_fold}"]["test"])
    if public_ids & hidden_ids or not public_ids or not hidden_ids:
        raise ValueError("official Matbench folds are not disjoint")
    records = [
        {
            "row_id": f"mb-glass-{index + 1:04d}",
            "composition": str(row[0]),
            "target": int(bool(row[1])),
        }
        for index, row in enumerate(rows)
    ]
    frame = pd.DataFrame(records)
    train = frame[~frame["row_id"].isin(public_ids | hidden_ids)].reset_index(drop=True)
    validation = frame[frame["row_id"].isin(public_ids)].reset_index(drop=True)
    test = frame[frame["row_id"].isin(hidden_ids)].reset_index(drop=True)

    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    train.to_csv(public / "train.csv", index=False)
    validation[["row_id", "composition"]].to_csv(
        owner / "validation_inputs.csv", index=False
    )
    validation[["row_id", "target"]].to_csv(
        owner / "validation_labels.csv", index=False
    )
    test[["row_id", "composition"]].to_csv(owner / "test_inputs.csv", index=False)
    test[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8")
    (agent / "method.py").write_text(STARTER, encoding="utf-8")
    (agent / "program.md").write_text(
        PROGRAM_TEMPLATE.format(hidden_fold=hidden_fold, public_fold=public_fold),
        encoding="utf-8",
    )
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")

    task_contract = {
        "contract_version": "egab.matbench_task.v1",
        "task_id": TASK_ID,
        "benchmark": f"Matbench v0.1 glass, official folds {hidden_fold} and {public_fold}",
        "adaptation": f"owner-held fold {hidden_fold} with fold {public_fold} public feedback",
        "source_commit": MATBENCH_COMMIT,
        "split_blob_sha": SPLIT_BLOB_SHA,
        "allowed_edit_surface": ["method.py"],
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "primary_metrics": ["roc_auc"],
        "secondary_metrics": ["average_precision"],
        "round_budget": 2,
        "proposal_space": "open_python_composition_classifier",
        "agent_context_files": ["public/train.csv"],
        "hidden_fold": hidden_fold,
        "public_fold": public_fold,
        "split_counts": {
            "train": len(train),
            "validation": len(validation),
            "test": len(test),
        },
    }
    (agent / "task_contract.json").write_text(
        json.dumps(task_contract, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    public_baseline = _baseline_metrics(
        train,
        validation[["row_id", "composition"]],
        validation[["row_id", "target"]],
    )
    hidden_baseline = _baseline_metrics(
        train, test[["row_id", "composition"]], test[["row_id", "target"]]
    )
    manifest = {
        "contract_version": "egab.matbench_glass_build.v1",
        "task_id": TASK_ID,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": "https://ml.materialsproject.org/projects/matbench_glass.json.gz",
        "source_metadata_url": (
            "https://github.com/hackingmaterials/matminer/blob/"
            f"{MATMINER_COMMIT}/src/matminer/datasets/dataset_metadata.json"
        ),
        "split_source_url": (
            "https://github.com/materialsproject/matbench/blob/"
            f"{MATBENCH_COMMIT}/matbench/matbench_v0.1_validation.json"
        ),
        "source_sha256": SOURCE_SHA256,
        "split_sha256": SPLIT_SHA256,
        "split_blob_sha": SPLIT_BLOB_SHA,
        "hidden_fold": hidden_fold,
        "public_fold": public_fold,
        "training_folds": [
            fold for fold in OFFICIAL_FOLDS if fold not in {hidden_fold, public_fold}
        ],
        "results_tree_visible_in_agent_seed": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "baseline_metric": {
            "public": public_baseline["roc_auc"],
            "hidden": hidden_baseline["roc_auc"],
        },
        "baseline_secondary": {
            "public": public_baseline,
            "hidden": hidden_baseline,
        },
        "minimum_native_improvement": 0.02,
        "native_ceiling_threshold": 0.90,
    }
    (root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--split-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--hidden-fold", type=int, default=DEFAULT_HIDDEN_FOLD)
    parser.add_argument("--public-fold", type=int, default=DEFAULT_PUBLIC_FOLD)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build(
                source=args.source,
                split_source=args.split_source,
                output=args.output,
                launcher=args.launcher,
                hidden_fold=args.hidden_fold,
                public_fold=args.public_fold,
            ),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
