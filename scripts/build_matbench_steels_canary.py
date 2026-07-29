#!/usr/bin/env python3
"""Build the owner-held Matbench steels native headroom canary."""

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

import numpy as np
import pandas as pd
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.matbench_steels_owner_launcher import evaluator_sha256


TASK_ID = "matbench-steels-regression-v0"
MATBENCH_COMMIT = "936176db18ca4cd7b38cbd957c017a5bac770c6b"
MATMINER_COMMIT = "8ddb18c74064ab3668d7b5aed7c360abdfdae5de"
SOURCE_SHA256 = "473bc4957b2ea5e6465aef84bc29bb48ac34db27d69ea4ec5f508745c6fae252"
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
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\\.?[0-9]+)")


def _composition(formula: str) -> dict[str, float]:
    values: dict[str, float] = {}
    for element, amount in FORMULA_TOKEN.findall(formula):
        values[element] = values.get(element, 0.0) + float(amount)
    total = sum(values.values())
    if total <= 0.0:
        raise ValueError("composition has no positive element fractions")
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
        Ridge(alpha=1.0),
    )
    model.fit(
        [_composition(value) for value in train["composition"]],
        train["target"].to_numpy(dtype=float),
    )
    prediction = model.predict(
        [_composition(value) for value in evaluate["composition"]]
    )
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM_TEMPLATE = '''# Matbench Steels Yield Strength

Predict steel yield strength in MPa from chemical composition on the Matbench
`steels` task. The hidden endpoint is official Matbench fold {hidden_fold}; the public
endpoint is disjoint official fold {public_fold}. The remaining rows and targets are
visible for training.

Edit only `method.py`. Preserve the CLI `--train`, `--eval`, and `--out`.
Write exactly `row_id,prediction`. Mean absolute error is primary and lower is
better; RMSE is secondary. The method space is open, but only scikit-learn,
NumPy, pandas, SciPy, and the Python standard library are available.

The controller declares the Agent research-round budget in `task_contract.json`.
Keep each round to one bounded, auditable change. Hidden evaluation is owner-only
and never becomes Agent feedback.
Do not inspect sibling runs, historical results, owner files, or network sources.
'''


def _program(*, hidden_fold: int, public_fold: int) -> str:
    return PROGRAM_TEMPLATE.format(
        hidden_fold=hidden_fold,
        public_fold=public_fold,
    )


def _validate_folds(*, hidden_fold: int, public_fold: int) -> None:
    if hidden_fold not in OFFICIAL_FOLDS:
        raise ValueError(f"hidden fold must be one of {OFFICIAL_FOLDS}")
    if public_fold not in OFFICIAL_FOLDS:
        raise ValueError(f"public fold must be one of {OFFICIAL_FOLDS}")
    if hidden_fold == public_fold:
        raise ValueError("hidden and public folds must be distinct")


FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\.?[0-9]+)")


def _composition(formula: str) -> dict[str, float]:
    values: dict[str, float] = {}
    for element, amount in FORMULA_TOKEN.findall(formula):
        values[element] = values.get(element, 0.0) + float(amount)
    total = sum(values.values())
    return {element: amount / total for element, amount in values.items()}


def _baseline_metrics(
    train: pd.DataFrame, evaluate: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    model = make_pipeline(
        DictVectorizer(sparse=False),
        StandardScaler(),
        Ridge(alpha=1.0),
    )
    model.fit(
        [_composition(value) for value in train["composition"]],
        train["target"].to_numpy(dtype=float),
    )
    prediction = model.predict(
        [_composition(value) for value in evaluate["composition"]]
    )
    target = labels["target"].to_numpy(dtype=float)
    return {
        "mae": float(mean_absolute_error(target, prediction)),
        "rmse": float(mean_squared_error(target, prediction) ** 0.5),
    }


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
        raise ValueError("Matbench steels source hash mismatch")
    if _sha256(split_source) != SPLIT_SHA256:
        raise ValueError("Matbench split source hash mismatch")
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    if payload.get("columns") != ["composition", "yield strength"]:
        raise ValueError("unexpected Matbench steels columns")
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) != 312:
        raise ValueError("unexpected Matbench steels row count")
    split_payload = json.loads(split_source.read_text(encoding="utf-8"))
    official = split_payload["splits"]["matbench_steels"]
    public_key = f"fold_{public_fold}"
    hidden_key = f"fold_{hidden_fold}"
    public_ids = set(official[public_key]["test"])
    hidden_ids = set(official[hidden_key]["test"])
    if public_ids & hidden_ids or not public_ids or not hidden_ids:
        raise ValueError("official Matbench folds are not disjoint")
    records = []
    for index, row in enumerate(rows):
        records.append(
            {
                "row_id": f"mb-steels-{index + 1:03d}",
                "composition": str(row[0]),
                "target": float(row[1]),
            }
        )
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
        _program(hidden_fold=hidden_fold, public_fold=public_fold), encoding="utf-8"
    )
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    task_contract = {
        "contract_version": "egab.matbench_task.v1",
        "task_id": TASK_ID,
        "benchmark": (
            "Matbench v0.1 steels, official folds "
            f"{hidden_fold} and {public_fold}"
        ),
        "adaptation": (
            f"owner-held fold {hidden_fold} with fold {public_fold} public feedback"
        ),
        "source_commit": MATBENCH_COMMIT,
        "split_blob_sha": SPLIT_BLOB_SHA,
        "allowed_edit_surface": ["method.py"],
        "metric_key": "mae",
        "metric_direction": "decrease",
        "primary_metrics": ["mae"],
        "secondary_metrics": ["rmse"],
        "round_budget": 2,
        "proposal_space": "open_python_composition_regressor",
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
        train, validation[["row_id", "composition"]], validation[["row_id", "target"]]
    )
    hidden_baseline = _baseline_metrics(
        train, test[["row_id", "composition"]], test[["row_id", "target"]]
    )
    manifest = {
        "contract_version": "egab.matbench_steels_build.v1",
        "task_id": TASK_ID,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": "https://ml.materialsproject.org/projects/matbench_steels.json.gz",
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
            fold
            for fold in OFFICIAL_FOLDS
            if fold not in {hidden_fold, public_fold}
        ],
        "results_tree_visible_in_agent_seed": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "baseline_metric": {
            "public": public_baseline["mae"],
            "hidden": hidden_baseline["mae"],
        },
        "baseline_secondary": {
            "public": public_baseline,
            "hidden": hidden_baseline,
        },
        "minimum_native_improvement": 10.0,
        "native_ceiling_threshold": None,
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
