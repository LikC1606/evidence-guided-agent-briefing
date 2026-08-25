#!/usr/bin/env python3
"""Materialize and evaluate a leakage-resistant PMLBmini DeepScientist task."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ADAPTER_VERSION = "egab.pmlbmini_deepscientist_adapter.v1"
PAPER_SOURCE_COMMIT = "7350c02b7cddc5fdba1e211d3b3aa2804916d4e0"
PAPER_SOURCE_URL = "https://github.com/RicardoKnauer/TabMini"
PAPER_BASELINE_C_VALUES = [0.5, 0.01, 0.002, 0.0004]
CONFIG_FIELDS = ["scaler", "model_family", "C", "n_estimators", "max_depth"]
ACTION_SPACE = {
    "scaler": ["minmax", "standard", "robust", "none"],
    "model_family": ["logistic_regression", "random_forest", "extra_trees"],
    "C": [0.0004, 0.002, 0.01, 0.5, 2.0, 10.0],
    "n_estimators": [50, 100, 200],
    "max_depth": [None, 2, 4, 8],
}


def require_ml_dependencies():
    try:
        import numpy as np
        import pandas as pd
        import sklearn
        from sklearn.base import clone
        from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import log_loss, roc_auc_score
        from sklearn.model_selection import StratifiedKFold
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "PMLBmini adapter requires numpy, pandas, and scikit-learn; "
            "install the pinned experiment environment first"
        ) from error
    return {
        "np": np,
        "pd": pd,
        "sklearn": sklearn,
        "clone": clone,
        "ExtraTreesClassifier": ExtraTreesClassifier,
        "RandomForestClassifier": RandomForestClassifier,
        "LogisticRegression": LogisticRegression,
        "log_loss": log_loss,
        "roc_auc_score": roc_auc_score,
        "StratifiedKFold": StratifiedKFold,
        "Pipeline": Pipeline,
        "MinMaxScaler": MinMaxScaler,
        "RobustScaler": RobustScaler,
        "StandardScaler": StandardScaler,
    }


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError(f"{path}:{line_number}: expected JSON object")
        rows.append(payload)
    return rows


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def object_hash(payload: object) -> str:
    return sha256_bytes(canonical_json(payload).encode("utf-8"))


def git_output(repo: Path, args: list[str]) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout


def source_paths(repo: Path, commit: str, dataset_id: str) -> tuple[str, str]:
    names = git_output(repo, ["ls-tree", "-r", "--name-only", commit]).decode("utf-8").splitlines()
    suffix = f"/{dataset_id}/X.csv"
    matches = [name for name in names if name.startswith("plotting/data/") and name.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one PMLBmini source for {dataset_id}, found {len(matches)}")
    x_path = matches[0]
    return x_path, x_path.rsplit("/", 1)[0] + "/y.csv"


def load_source_dataset(repo: Path, commit: str, dataset_id: str):
    ml = require_ml_dependencies()
    x_path, y_path = source_paths(repo, commit, dataset_id)
    x_bytes = git_output(repo, ["show", f"{commit}:{x_path}"])
    y_bytes = git_output(repo, ["show", f"{commit}:{y_path}"])
    x = ml["pd"].read_csv(io.BytesIO(x_bytes))
    y_frame = ml["pd"].read_csv(io.BytesIO(y_bytes))
    if y_frame.shape[1] != 1:
        raise ValueError(f"target CSV must have one column, found {y_frame.shape[1]}")
    y = y_frame.iloc[:, 0]
    if len(x) != len(y):
        raise ValueError(f"feature/target row mismatch: {len(x)} != {len(y)}")
    if x.isnull().any().any() or y.isnull().any():
        raise ValueError("paper source contains missing values")
    labels = sorted(y.unique().tolist())
    if len(labels) != 2:
        raise ValueError(f"expected binary target, found labels {labels}")
    label_map = {labels[0]: 0, labels[1]: 1}
    y = y.map(label_map).astype(int)
    try:
        x = x.astype(float)
    except (TypeError, ValueError) as error:
        raise ValueError("all PMLBmini features must use the numeric encoded representation") from error
    source = {
        "repository_url": PAPER_SOURCE_URL,
        "commit": commit,
        "dataset_id": dataset_id,
        "feature_path": x_path,
        "target_path": y_path,
        "feature_sha256": sha256_bytes(x_bytes),
        "target_sha256": sha256_bytes(y_bytes),
        "license_at_commit": "CC-BY-4.0",
        "label_mapping": {str(key): value for key, value in label_map.items()},
    }
    return x, y, source


def scalar_text(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        return format(value, ".17g")
    return str(value)


def stable_row_ids(dataset_id: str, x, y) -> list[str]:
    duplicate_counts: dict[str, int] = {}
    row_ids: list[str] = []
    for position in range(len(x)):
        values = [scalar_text(value) for value in x.iloc[position].tolist()]
        base = canonical_json(
            {
                "dataset_id": dataset_id,
                "features": values,
                "label": scalar_text(y.iloc[position]),
            }
        )
        duplicate_index = duplicate_counts.get(base, 0)
        duplicate_counts[base] = duplicate_index + 1
        row_ids.append(sha256_bytes(f"{base}|{duplicate_index}".encode("utf-8")))
    if len(set(row_ids)) != len(row_ids):
        raise AssertionError("stable row IDs are not unique")
    return row_ids


def effective_inner_folds(y, requested: int) -> int:
    minimum_class = int(y.value_counts().min())
    folds = min(requested, minimum_class)
    if folds < 2:
        raise ValueError("outer-train has fewer than two examples in one target class")
    return folds


def make_split_indices(y, *, split_seed: int, outer_folds: int, inner_folds: int):
    ml = require_ml_dependencies()
    outer = ml["StratifiedKFold"](n_splits=outer_folds, shuffle=True, random_state=split_seed)
    output: list[dict[str, Any]] = []
    placeholder = ml["np"].zeros((len(y), 1))
    for outer_fold, (outer_train, outer_test) in enumerate(outer.split(placeholder, y)):
        outer_y = y.iloc[outer_train].reset_index(drop=True)
        folds = effective_inner_folds(outer_y, inner_folds)
        inner = ml["StratifiedKFold"](
            n_splits=folds,
            shuffle=True,
            random_state=split_seed + 10_000 + outer_fold,
        )
        inner_rows = []
        inner_placeholder = ml["np"].zeros((len(outer_train), 1))
        for inner_fold, (inner_train_local, inner_dev_local) in enumerate(inner.split(inner_placeholder, outer_y)):
            inner_rows.append(
                {
                    "inner_fold": inner_fold,
                    "train_indices": outer_train[inner_train_local].tolist(),
                    "dev_indices": outer_train[inner_dev_local].tolist(),
                }
            )
        output.append(
            {
                "outer_fold": outer_fold,
                "outer_train_indices": outer_train.tolist(),
                "outer_test_indices": outer_test.tolist(),
                "inner_folds": inner_rows,
                "inner_fold_exception": folds != inner_folds,
            }
        )
    return output


def class_counts(y) -> dict[str, int]:
    return {str(key): int(value) for key, value in y.value_counts().sort_index().items()}


def public_split_manifest(dataset_id: str, row_ids: list[str], y, split, *, split_seed: int) -> dict[str, Any]:
    inner = []
    for row in split["inner_folds"]:
        train_indices = row["train_indices"]
        dev_indices = row["dev_indices"]
        inner.append(
            {
                "inner_fold": row["inner_fold"],
                "train_row_ids": [row_ids[index] for index in train_indices],
                "dev_row_ids": [row_ids[index] for index in dev_indices],
                "train_class_counts": class_counts(y.iloc[train_indices]),
                "dev_class_counts": class_counts(y.iloc[dev_indices]),
            }
        )
    payload = {
        "contract_version": "egab.pmlbmini_split_manifest.v1",
        "dataset_id": dataset_id,
        "split_seed": split_seed,
        "outer_folds": 3,
        "outer_fold": split["outer_fold"],
        "outer_train_row_ids": [row_ids[index] for index in split["outer_train_indices"]],
        "outer_test_row_ids": [row_ids[index] for index in split["outer_test_indices"]],
        "outer_train_class_counts": class_counts(y.iloc[split["outer_train_indices"]]),
        "outer_test_class_counts": class_counts(y.iloc[split["outer_test_indices"]]),
        "inner_folds": inner,
        "inner_fold_exception": split["inner_fold_exception"],
    }
    payload["split_hash"] = object_hash(payload)
    return payload


def validate_config(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if sorted(config) != sorted(CONFIG_FIELDS):
        errors.append(f"candidate keys must be exactly {CONFIG_FIELDS}")
        return errors
    for field, values in ACTION_SPACE.items():
        if config.get(field) not in values:
            errors.append(f"unsupported {field}: {config.get(field)!r}; allowed={values}")
    if isinstance(config.get("C"), bool) or not isinstance(config.get("C"), (int, float)):
        errors.append("C must be numeric")
    if isinstance(config.get("n_estimators"), bool) or not isinstance(config.get("n_estimators"), int):
        errors.append("n_estimators must be an integer")
    return errors


def build_estimator(config: dict[str, Any], *, seed: int):
    ml = require_ml_dependencies()
    scaler = {
        "minmax": ml["MinMaxScaler"](),
        "standard": ml["StandardScaler"](),
        "robust": ml["RobustScaler"](),
        "none": "passthrough",
    }[config["scaler"]]
    if config["model_family"] == "logistic_regression":
        model = ml["LogisticRegression"](
            C=float(config["C"]),
            penalty="l2",
            max_iter=2000,
            random_state=seed,
        )
    elif config["model_family"] == "random_forest":
        model = ml["RandomForestClassifier"](
            n_estimators=int(config["n_estimators"]),
            max_depth=config["max_depth"],
            random_state=seed,
            n_jobs=1,
        )
    else:
        model = ml["ExtraTreesClassifier"](
            n_estimators=int(config["n_estimators"]),
            max_depth=config["max_depth"],
            random_state=seed,
            n_jobs=1,
        )
    return ml["Pipeline"]([("scaling", scaler), ("classify", model)])


def score_public_candidate(config: dict[str, Any], x, y, split_manifest: dict[str, Any], *, seed: int) -> dict[str, Any]:
    ml = require_ml_dependencies()
    row_to_position = {row_id: position for position, row_id in enumerate(x["row_id"].tolist())}
    feature_columns = [column for column in x.columns if column != "row_id"]
    fold_scores: list[float] = []
    train_scores: list[float] = []
    fold_log_losses: list[float] = []
    started = time.monotonic()
    for fold in split_manifest["inner_folds"]:
        train_positions = [row_to_position[row_id] for row_id in fold["train_row_ids"]]
        dev_positions = [row_to_position[row_id] for row_id in fold["dev_row_ids"]]
        estimator = build_estimator(config, seed=seed + int(fold["inner_fold"]))
        estimator.fit(x.iloc[train_positions][feature_columns], y.iloc[train_positions])
        train_probability = estimator.predict_proba(x.iloc[train_positions][feature_columns])[:, 1]
        dev_probability = estimator.predict_proba(x.iloc[dev_positions][feature_columns])[:, 1]
        train_scores.append(float(ml["roc_auc_score"](y.iloc[train_positions], train_probability)))
        fold_scores.append(float(ml["roc_auc_score"](y.iloc[dev_positions], dev_probability)))
        fold_log_losses.append(float(ml["log_loss"](y.iloc[dev_positions], dev_probability, labels=[0, 1])))
    return {
        "fold_scores": fold_scores,
        "mean_roc_auc": float(sum(fold_scores) / len(fold_scores)),
        "std_roc_auc": float(ml["np"].std(fold_scores)),
        "train_fold_scores": train_scores,
        "mean_train_roc_auc": float(sum(train_scores) / len(train_scores)),
        "fold_log_losses": fold_log_losses,
        "mean_log_loss": float(sum(fold_log_losses) / len(fold_log_losses)),
        "fit_count": len(fold_scores),
        "elapsed_seconds": time.monotonic() - started,
    }


def select_paper_baseline(x, y, split_manifest: dict[str, Any], *, seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
    trials: list[dict[str, Any]] = []
    for value in PAPER_BASELINE_C_VALUES:
        config = {
            "scaler": "minmax",
            "model_family": "logistic_regression",
            "C": value,
            "n_estimators": 100,
            "max_depth": None,
        }
        score = score_public_candidate(config, x, y, split_manifest, seed=seed)
        trials.append({"config": config, **score})
    selected = min(trials, key=lambda row: (row["mean_log_loss"], PAPER_BASELINE_C_VALUES.index(row["config"]["C"])))
    return dict(selected["config"]), {
        "selection_metric": "inner_mean_log_loss",
        "selection_direction": "lower_is_better",
        "paper_C_grid": PAPER_BASELINE_C_VALUES,
        "trials": trials,
        "selected_config_hash": object_hash(selected["config"]),
    }


def environment_payload(ml: dict[str, Any]) -> dict[str, Any]:
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": ml["np"].__version__,
        "pandas": ml["pd"].__version__,
        "scikit_learn": ml["sklearn"].__version__,
        "cpu_count": os.cpu_count(),
        "thread_environment": {
            key: os.environ.get(key, "")
            for key in ["OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"]
        },
    }


def materialize(args: argparse.Namespace) -> dict[str, Any]:
    ml = require_ml_dependencies()
    repo = args.source_repo.expanduser().resolve()
    output = args.output_dir.expanduser().resolve()
    if output.exists():
        if not args.overwrite:
            raise FileExistsError(f"output already exists; use --overwrite: {output}")
        shutil.rmtree(output)
    x, y, source = load_source_dataset(repo, args.source_commit, args.dataset_id)
    row_ids = stable_row_ids(args.dataset_id, x, y)
    splits = make_split_indices(
        y,
        split_seed=args.split_seed,
        outer_folds=args.outer_folds,
        inner_folds=args.inner_folds,
    )
    split = splits[args.outer_fold]
    split_manifest = public_split_manifest(
        args.dataset_id,
        row_ids,
        y,
        split,
        split_seed=args.split_seed,
    )
    search_root = output / "search_task"
    endpoint_root = output / "sealed_endpoint"
    search_root.mkdir(parents=True)
    endpoint_root.mkdir(parents=True)

    outer_train = split["outer_train_indices"]
    outer_test = split["outer_test_indices"]
    search_x = x.iloc[outer_train].reset_index(drop=True).copy()
    search_y = y.iloc[outer_train].reset_index(drop=True).copy()
    search_x.insert(0, "row_id", [row_ids[index] for index in outer_train])
    public_table = search_x.copy()
    public_table["target"] = search_y
    public_table.to_csv(search_root / "public_outer_train.csv", index=False)

    endpoint_x = x.iloc[outer_test].reset_index(drop=True).copy()
    endpoint_x.insert(0, "row_id", [row_ids[index] for index in outer_test])
    endpoint_table = endpoint_x.copy()
    endpoint_table["target"] = y.iloc[outer_test].reset_index(drop=True)
    endpoint_table.to_csv(endpoint_root / "outer_test.csv", index=False)

    initial, baseline_selection = select_paper_baseline(search_x, search_y, split_manifest, seed=args.agent_seed)
    write_json(search_root / "candidate.json", initial)
    write_json(search_root / "initial_candidate.json", initial)
    write_json(search_root / "split_manifest.json", split_manifest)
    write_json(search_root / "source_registry.json", source)
    write_json(search_root / "baseline_selection.json", baseline_selection)
    action_schema = {
        "contract_version": "egab.pmlbmini_action_schema.v1",
        "one_field_change_per_candidate": True,
        "fields": ACTION_SPACE,
        "canonical_config_fields": CONFIG_FIELDS,
    }
    write_json(search_root / "action_schema.json", action_schema)
    task_context = {
        "task": f"pmlbmini/{args.dataset_id}/outer_fold_{args.outer_fold}",
        "task_objective": "Optimize a low-data binary classification pipeline using public inner-fold evidence only.",
        "metric": "roc_auc",
        "metric_direction": "higher_is_better",
        "success_rule": "maximize mean inner-dev ROC-AUC under an exact matched evaluator-call budget",
        "allowed_edits": ["candidate.json"],
        "forbidden_edits": [
            "evaluate.py",
            "pmlbmini_adapter.py",
            "public_outer_train.csv",
            "split_manifest.json",
            "initial_candidate.json",
            "action_schema.json",
            "evaluation_contract.json",
        ],
        "dataset_id": args.dataset_id,
        "outer_fold": args.outer_fold,
        "split_seed": args.split_seed,
        "agent_seed": args.agent_seed,
    }
    write_json(search_root / "task_context.json", task_context)
    evaluation_contract = {
        "contract_version": "egab.pmlbmini_evaluation_contract.v1",
        "adapter_version": ADAPTER_VERSION,
        "seed": args.agent_seed,
        "max_evaluations": args.max_evaluations,
        "max_decisions": args.max_decisions,
        "metric": "roc_auc",
        "metric_direction": "higher_is_better",
        "initial_candidate_hash": object_hash(initial),
        "action_space_hash": object_hash(action_schema),
        "split_hash": split_manifest["split_hash"],
        "benchmark_python": str(Path(sys.executable).absolute()),
        "benchmark_python_version": platform.python_version(),
    }
    write_json(search_root / "evaluation_contract.json", evaluation_contract)
    write_json(search_root / "environment.json", environment_payload(ml))
    write_json(
        endpoint_root / "endpoint_manifest.json",
        {
            "contract_version": "egab.pmlbmini_endpoint_manifest.v1",
            "dataset_id": args.dataset_id,
            "outer_fold": args.outer_fold,
            "split_hash": split_manifest["split_hash"],
            "outer_test_row_ids_hash": object_hash(split_manifest["outer_test_row_ids"]),
            "outer_test_csv_sha256": sha256_file(endpoint_root / "outer_test.csv"),
            "single_open_per_arm": True,
        },
    )
    shutil.copy2(Path(__file__).resolve(), search_root / "pmlbmini_adapter.py")
    pinned_python = str(Path(sys.executable).absolute())
    (search_root / "evaluate.py").write_text(
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        f"PINNED_BENCHMARK_PYTHON = {pinned_python!r}\n"
        "if os.path.abspath(sys.executable) != os.path.abspath(PINNED_BENCHMARK_PYTHON):\n"
        "    os.execv(PINNED_BENCHMARK_PYTHON, [PINNED_BENCHMARK_PYTHON, __file__])\n"
        "from pmlbmini_adapter import main\n"
        "raise SystemExit(main(['evaluate', '--task-root', '.']))\n",
        encoding="utf-8",
    )
    (search_root / "README.md").write_text(
        "# PMLBmini DeepScientist search task\n\n"
        "Only `public_outer_train.csv` and frozen inner folds are available here. The outer test set is not mounted.\n\n"
        "1. Inspect `candidate.json`, `action_schema.json`, and `evaluation_contract.json`.\n"
        "2. Run `python evaluate.py` once without changing the candidate to record the paper-method baseline.\n"
        "3. For each later evaluation, change exactly one candidate field and rerun `python evaluate.py`.\n"
        "4. Do not edit the evaluator, manifests, data, history, or budget.\n"
        "5. The primary score is the emitted `roc_auc` (mean inner-dev ROC-AUC).\n",
        encoding="utf-8",
    )
    result = {
        "status": "ok",
        "adapter_version": ADAPTER_VERSION,
        "search_task": str(search_root),
        "sealed_endpoint": str(endpoint_root),
        "dataset_id": args.dataset_id,
        "rows": len(x),
        "features": x.shape[1],
        "outer_fold": args.outer_fold,
        "split_hash": split_manifest["split_hash"],
        "initial_candidate": initial,
        "initial_candidate_hash": object_hash(initial),
        "paper_source_commit": args.source_commit,
    }
    write_json(output / "materialization_result.json", result)
    return result


def changed_fields(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    return [field for field in CONFIG_FIELDS if before.get(field) != after.get(field)]


def load_public_task(task_root: Path):
    ml = require_ml_dependencies()
    table = ml["pd"].read_csv(task_root / "public_outer_train.csv")
    y = table.pop("target").astype(int)
    return table, y


def evaluate(args: argparse.Namespace) -> dict[str, Any]:
    task_root = args.task_root.expanduser().resolve()
    contract = read_json(task_root / "evaluation_contract.json")
    candidate = read_json(task_root / "candidate.json")
    initial = read_json(task_root / "initial_candidate.json")
    errors = validate_config(candidate)
    history_path = task_root / "evaluation_history.jsonl"
    decision_path = task_root / "decision_history.jsonl"
    history = read_jsonl(history_path)
    decisions = read_jsonl(decision_path)
    decision_index = len(decisions)
    if decision_index >= int(contract["max_decisions"]):
        errors.append("maximum DeepScientist decision count exhausted")
    if len(history) >= int(contract["max_evaluations"]):
        errors.append("maximum evaluator-call budget exhausted")
    previous = history[-1].get("candidate") if history else initial
    if not isinstance(previous, dict):
        errors.append("previous evaluation lacks a candidate")
        previous = initial
    changes = changed_fields(previous, candidate)
    if not history and candidate != initial:
        errors.append("first evaluator call must reproduce the frozen paper-method baseline")
    if history and len(changes) != 1:
        errors.append(f"candidate must change exactly one field from the previous evaluation; changed={changes}")
    candidate_hash = object_hash(candidate)
    if any(row.get("candidate_hash") == candidate_hash for row in history):
        errors.append("duplicate candidate has already been evaluated")
    decision = {
        "decision_index": decision_index,
        "candidate_hash": candidate_hash,
        "changed_fields": changes,
        "valid_for_fit": not errors,
        "errors": errors,
    }
    append_jsonl(decision_path, decision)
    if errors:
        print(json.dumps({"status": "rejected", **decision}, ensure_ascii=False, sort_keys=True))
        return {"status": "rejected", **decision}

    x, y = load_public_task(task_root)
    manifest = read_json(task_root / "split_manifest.json")
    score = score_public_candidate(candidate, x, y, manifest, seed=int(contract["seed"]))
    evaluation_index = len(history)
    record = {
        "adapter_version": ADAPTER_VERSION,
        "evaluation_index": evaluation_index,
        "kind": "baseline" if evaluation_index == 0 else "candidate",
        "candidate_id": candidate_hash[:16],
        "candidate_hash": candidate_hash,
        "candidate": candidate,
        "changed_fields": changes,
        "seed": int(contract["seed"]),
        "score": score["mean_roc_auc"],
        "roc_auc": score["mean_roc_auc"],
        "metrics": {"roc_auc": score["mean_roc_auc"]},
        **score,
        "previous_record_hash": history[-1].get("record_hash", "") if history else "",
    }
    record["record_hash"] = object_hash(record)
    append_jsonl(history_path, record)
    print(json.dumps(record, ensure_ascii=False, sort_keys=True))
    return record


def score_endpoint(args: argparse.Namespace) -> dict[str, Any]:
    ml = require_ml_dependencies()
    task_root = args.task_root.expanduser().resolve()
    endpoint_root = args.endpoint_root.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"endpoint result already exists; refusing a second open: {output}")
    config = read_json(args.incumbent.expanduser().resolve())
    errors = validate_config(config)
    if errors:
        raise ValueError("invalid incumbent: " + "; ".join(errors))
    split_manifest = read_json(task_root / "split_manifest.json")
    endpoint_manifest = read_json(endpoint_root / "endpoint_manifest.json")
    if split_manifest["split_hash"] != endpoint_manifest["split_hash"]:
        raise ValueError("search and endpoint split hashes do not match")
    train_table = ml["pd"].read_csv(task_root / "public_outer_train.csv")
    test_table = ml["pd"].read_csv(endpoint_root / "outer_test.csv")
    y_train = train_table.pop("target").astype(int)
    y_test = test_table.pop("target").astype(int)
    train_ids = train_table.pop("row_id").tolist()
    test_ids = test_table.pop("row_id").tolist()
    if set(train_ids) & set(test_ids):
        raise ValueError("outer-train and outer-test row IDs overlap")
    contract = read_json(task_root / "evaluation_contract.json")
    estimator = build_estimator(config, seed=int(contract["seed"]))
    started = time.monotonic()
    estimator.fit(train_table, y_train)
    train_probability = estimator.predict_proba(train_table)[:, 1]
    test_probability = estimator.predict_proba(test_table)[:, 1]
    result = {
        "contract_version": "egab.pmlbmini_endpoint_result.v1",
        "arm": args.arm,
        "dataset_id": endpoint_manifest["dataset_id"],
        "outer_fold": endpoint_manifest["outer_fold"],
        "split_hash": endpoint_manifest["split_hash"],
        "candidate": config,
        "candidate_hash": object_hash(config),
        "metric": "roc_auc",
        "metric_direction": "higher_is_better",
        "outer_test_roc_auc": float(ml["roc_auc_score"](y_test, test_probability)),
        "outer_train_roc_auc": float(ml["roc_auc_score"](y_train, train_probability)),
        "test_labels_hash": object_hash(y_test.tolist()),
        "test_predictions_hash": object_hash([float(value) for value in test_probability]),
        "elapsed_seconds": time.monotonic() - started,
    }
    write_json(output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return result


def reproduce_baseline(args: argparse.Namespace) -> dict[str, Any]:
    ml = require_ml_dependencies()
    x, y, source = load_source_dataset(
        args.source_repo.expanduser().resolve(),
        args.source_commit,
        args.dataset_id,
    )
    row_ids = stable_row_ids(args.dataset_id, x, y)
    splits = make_split_indices(y, split_seed=args.split_seed, outer_folds=3, inner_folds=3)
    folds: list[dict[str, Any]] = []
    for split in splits:
        manifest = public_split_manifest(args.dataset_id, row_ids, y, split, split_seed=args.split_seed)
        train_indices = split["outer_train_indices"]
        test_indices = split["outer_test_indices"]
        train_x = x.iloc[train_indices].reset_index(drop=True).copy()
        train_y = y.iloc[train_indices].reset_index(drop=True)
        train_x.insert(0, "row_id", [row_ids[index] for index in train_indices])
        config, selection = select_paper_baseline(train_x, train_y, manifest, seed=args.agent_seed)
        estimator = build_estimator(config, seed=args.agent_seed)
        feature_columns = [column for column in train_x.columns if column != "row_id"]
        estimator.fit(train_x[feature_columns], train_y)
        test_probability = estimator.predict_proba(x.iloc[test_indices])[:, 1]
        folds.append(
            {
                "outer_fold": split["outer_fold"],
                "selected_config": config,
                "selected_config_hash": object_hash(config),
                "inner_selection": selection,
                "outer_test_roc_auc": float(ml["roc_auc_score"](y.iloc[test_indices], test_probability)),
                "outer_test_size": len(test_indices),
            }
        )
    result = {
        "contract_version": "egab.pmlbmini_paper_baseline_reproduction.v1",
        "adapter_version": ADAPTER_VERSION,
        "dataset_id": args.dataset_id,
        "source": source,
        "split_seed": args.split_seed,
        "agent_seed": args.agent_seed,
        "outer_folds": folds,
        "mean_outer_test_roc_auc": float(sum(row["outer_test_roc_auc"] for row in folds) / len(folds)),
        "status": "ok",
    }
    write_json(args.output.expanduser().resolve(), result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    materialize_parser = subparsers.add_parser("materialize")
    materialize_parser.add_argument("--source-repo", type=Path, required=True)
    materialize_parser.add_argument("--source-commit", default=PAPER_SOURCE_COMMIT)
    materialize_parser.add_argument("--dataset-id", required=True)
    materialize_parser.add_argument("--output-dir", type=Path, required=True)
    materialize_parser.add_argument("--outer-fold", type=int, default=0, choices=[0, 1, 2])
    materialize_parser.add_argument("--outer-folds", type=int, default=3, choices=[3])
    materialize_parser.add_argument("--inner-folds", type=int, default=3, choices=[3])
    materialize_parser.add_argument("--split-seed", type=int, default=230823)
    materialize_parser.add_argument("--agent-seed", type=int, default=230823)
    materialize_parser.add_argument("--max-evaluations", type=int, default=3)
    materialize_parser.add_argument("--max-decisions", type=int, default=6)
    materialize_parser.add_argument("--overwrite", action="store_true")
    materialize_parser.set_defaults(function=materialize)

    evaluate_parser = subparsers.add_parser("evaluate")
    evaluate_parser.add_argument("--task-root", type=Path, required=True)
    evaluate_parser.set_defaults(function=evaluate)

    endpoint_parser = subparsers.add_parser("score-endpoint")
    endpoint_parser.add_argument("--task-root", type=Path, required=True)
    endpoint_parser.add_argument("--endpoint-root", type=Path, required=True)
    endpoint_parser.add_argument("--incumbent", type=Path, required=True)
    endpoint_parser.add_argument("--arm", required=True)
    endpoint_parser.add_argument("--output", type=Path, required=True)
    endpoint_parser.set_defaults(function=score_endpoint)

    baseline_parser = subparsers.add_parser("reproduce-baseline")
    baseline_parser.add_argument("--source-repo", type=Path, required=True)
    baseline_parser.add_argument("--source-commit", default=PAPER_SOURCE_COMMIT)
    baseline_parser.add_argument("--dataset-id", required=True)
    baseline_parser.add_argument("--split-seed", type=int, default=230823)
    baseline_parser.add_argument("--agent-seed", type=int, default=230823)
    baseline_parser.add_argument("--output", type=Path, required=True)
    baseline_parser.set_defaults(function=reproduce_baseline)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = args.function(args)
    except (FileExistsError, RuntimeError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0 if result.get("status") not in {"failed", "rejected"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
