#!/usr/bin/env python3
"""Build frozen, fast, held-out scientific regression tasks."""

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

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


TASKS = {
    "cmapss-fd001-rul": {
        "cmapss_subset": "FD001",
        "title": "C-MAPSS FD001 Remaining Useful Life",
        "objective": "Predict remaining useful life for unseen turbofan-engine trajectories.",
        "benchmark": "NASA C-MAPSS FD001 run-to-failure prognostics benchmark",
        "description": "multivariate turbofan operating trajectories",
        "secondary_metrics": ["mae", "r2", "nasa_score"],
        "include_nasa_score": True,
        "prior_context": {
            "descriptors": [
                "run-to-failure multivariate turbofan-engine trajectories",
                "one operating condition and one fault mode",
                "training units are observed to failure and evaluation units are truncated",
                "inputs contain cycle, three operating settings, and 21 sensor channels",
            ],
            "exchangeability_scope": (
                "Run-to-failure turbofan prognostics studies with one operating condition, "
                "one fault mode, multivariate condition monitoring, and truncated-trajectory "
                "remaining-useful-life prediction."
            ),
        },
        "source_urls": [
            "https://data.nasa.gov/dataset/c-mapss-aircraft-engine-simulator-data/xaut-bemq/about_data",
            "https://github.com/edwardzjl/CMAPSSData",
            "https://papers.phmsociety.org/index.php/phmconf/article/view/1621",
        ],
    },
    "cmapss-fd003-rul": {
        "cmapss_subset": "FD003",
        "title": "C-MAPSS FD003 Remaining Useful Life",
        "objective": "Predict remaining useful life for unseen turbofan-engine trajectories.",
        "benchmark": "NASA C-MAPSS FD003 run-to-failure prognostics benchmark",
        "description": "multivariate turbofan operating trajectories with two fault modes",
        "secondary_metrics": ["mae", "r2", "nasa_score"],
        "include_nasa_score": True,
        "prior_context": {
            "descriptors": [
                "run-to-failure multivariate turbofan-engine trajectories",
                "one operating condition and two fault modes",
                "training units are observed to failure and evaluation units are truncated",
                "inputs contain cycle, three operating settings, and 21 sensor channels",
            ],
            "exchangeability_scope": (
                "Run-to-failure turbofan prognostics studies with one operating condition, "
                "two fault modes, multivariate condition monitoring, and truncated-trajectory "
                "remaining-useful-life prediction."
            ),
        },
        "source_urls": [
            "https://data.nasa.gov/dataset/c-mapss-aircraft-engine-simulator-data/xaut-bemq/about_data",
            "https://github.com/edwardzjl/CMAPSSData",
            "https://papers.phmsociety.org/index.php/phmconf/article/view/1621",
        ],
    },
    "turbofan-rul-heldout-v0": {
        "cmapss_subset": "FD004",
        "trajectory_task": True,
        "hide_source_urls_from_agent": True,
        "title": "Held-out Turbofan Remaining Useful Life",
        "objective": "Predict remaining useful life for unseen turbofan-engine trajectories.",
        "benchmark": "Held-out run-to-failure turbofan prognostics task",
        "description": "multivariate turbofan operating trajectories",
        "secondary_metrics": ["mae", "r2", "nasa_score"],
        "include_nasa_score": True,
        "prior_context": {
            "descriptors": [
                "run-to-failure multivariate turbofan-engine trajectories",
                "training units are observed to failure and evaluation units are truncated",
                "inputs contain cycle, three operating settings, and 21 sensor channels",
            ],
            "exchangeability_scope": (
                "Run-to-failure turbofan prognostics studies with multivariate condition "
                "monitoring and truncated-trajectory remaining-useful-life prediction."
            ),
        },
        "controller_benchmark": (
            "NASA C-MAPSS FD004 run-to-failure prognostics benchmark"
        ),
        "controller_prior_context": {
            "descriptors": [
                "run-to-failure multivariate turbofan-engine trajectories",
                "six operating conditions and two fault modes",
                "training units are observed to failure and evaluation units are truncated",
                "inputs contain cycle, three operating settings, and 21 sensor channels",
            ],
            "exchangeability_scope": (
                "Run-to-failure turbofan prognostics studies with six operating conditions, "
                "two fault modes, multivariate condition monitoring, and truncated-trajectory "
                "remaining-useful-life prediction."
            ),
        },
        "source_urls": [
            "https://data.nasa.gov/dataset/c-mapss-aircraft-engine-simulator-data/xaut-bemq/about_data",
            "https://github.com/edwardzjl/CMAPSSData",
            "https://papers.phmsociety.org/index.php/phmconf/article/view/1621",
        ],
    },
    "qsar-fish-toxicity": {
        "title": "QSAR Fish Toxicity",
        "objective": "Predict 96-hour fathead-minnow LC50 from six molecular descriptors.",
        "benchmark": "UCI QSAR fish toxicity regression dataset, DOI 10.24432/C5JG7B",
        "description": "descriptor-based aquatic-toxicity regression",
        "secondary_metrics": ["mae", "r2"],
        "include_nasa_score": False,
        "prior_context": {
            "descriptors": [
                "96-hour fathead-minnow acute-toxicity endpoint",
                "small-molecule QSAR regression from six precomputed molecular descriptors",
                "tabular numeric inputs without molecular graphs or assay-time measurements",
            ],
            "exchangeability_scope": (
                "Acute fish-toxicity QSAR studies using molecular descriptors to predict "
                "96-hour LC50 for small organic compounds."
            ),
        },
        "source_urls": [
            "https://archive.ics.uci.edu/dataset/504/qsar+fish+toxicity",
            "https://doi.org/10.1080/1062936X.2015.1018938",
            "https://doi.org/10.24432/C5JG7B",
        ],
    },
    "concrete-strength": {
        "title": "Concrete Compressive Strength",
        "objective": "Predict laboratory concrete compressive strength from mixture and age.",
        "benchmark": "UCI Concrete Compressive Strength regression dataset, DOI 10.24432/C5PK67",
        "description": "nonlinear concrete mixture-property regression",
        "secondary_metrics": ["mae", "r2"],
        "include_nasa_score": False,
        "prior_context": {
            "descriptors": [
                "laboratory concrete mixtures with measured compressive strength",
                "inputs contain binder components, water, superplasticizer, aggregates, and curing age",
                "tabular mixture-property regression over multiple curing ages",
            ],
            "exchangeability_scope": (
                "Laboratory concrete-strength studies spanning Portland cement, supplementary "
                "cementitious materials, mixture proportions, and curing age."
            ),
        },
        "source_urls": [
            "https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength",
            "https://doi.org/10.1016/S0008-8846(98)00165-3",
            "https://doi.org/10.24432/C5PK67",
        ],
    },
}

EXPECTED_SOURCE_SHA256 = {
    "train_FD001.txt": "963b5e22825b34d8b21c69e1aeb4af3e647050eb672ee8834ba4b5d91d2de0f8",
    "test_FD001.txt": "3cda7109ce17bafb5443f2ac926cfcf88154b941b8c4cf95eb55d1ddd6f52851",
    "RUL_FD001.txt": "a19c8ec94931949d0485bdc35118206e9c81c4547b422efb9cf86f4ceddbceca",
    "train_FD003.txt": "b5101e65c0c4eb3cef9a054d61c0a6ff3f993ae704f5ae33dd8b7049dbd15b1d",
    "test_FD003.txt": "2a49dc09c390e0cbc3f9f5f09ac70d87d9f0bdfa142d0c90f3faafc493a9cdd4",
    "RUL_FD003.txt": "9bbd9c3b1e2e8325c5dda1fef8671d10f38a0683371ada73dabaf924a9f953ad",
    "train_FD004.txt": "27ef6160b6a1dcb2613a88de9c239f763b223f02cdc41dc5cdedc5dc189b6218",
    "test_FD004.txt": "1dc675fff0624bac10786927c6715b37d1297657137400d2b1a3138d777a3ba5",
    "RUL_FD004.txt": "196b836b85a95ac7fdbbf29c5fdf1657382eafa445644d114ffaaf50dc2975e1",
    "qsar/qsar_fish_toxicity.csv": "ea70c73b8d4e5b77740861470dc036dd8cf0d6766354d1b247ce015c2dc71168",
    "concrete/Concrete_Data.xls": "710076c66b9ca3f8050e7942f3dcbdbe04013534daeb0077ffd3079a52d8e0c4",
}

CMAPSS_COLUMNS = [
    "unit_id",
    "cycle",
    "setting_1",
    "setting_2",
    "setting_3",
    *[f"sensor_{index}" for index in range(1, 22)],
]
QSAR_COLUMNS = ["CIC0", "SM1_DzZ", "GATS1i", "NdsCH", "NdssC", "MLOGP", "target"]
CONCRETE_COLUMNS = [
    "cement",
    "blast_furnace_slag",
    "fly_ash",
    "water",
    "superplasticizer",
    "coarse_aggregate",
    "fine_aggregate",
    "age_days",
    "target",
]
SPLIT_SEED = 20260716


BASELINE_METHOD = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "unit_id", "target"], errors="ignore")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = HistGradientBoostingRegressor(
        max_iter=160,
        learning_rate=0.06,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=0,
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=float))
    if "unit_id" in evaluate.columns:
        selected = (
            evaluate.sort_values(["unit_id", "cycle"])
            .groupby("unit_id", sort=True, as_index=False)
            .tail(1)
        )
        row_ids = selected["unit_id"].to_numpy()
    else:
        selected = evaluate
        row_ids = selected["row_id"].to_numpy()
    prediction = model.predict(_features(selected))
    output = pd.DataFrame({"row_id": row_ids, "prediction": prediction})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _named_files_sha256(root: Path, names: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _verify_sources(source_root: Path, task_id: str) -> dict[str, str]:
    subset = TASKS[task_id].get("cmapss_subset")
    relatives = (
        [f"train_{subset}.txt", f"test_{subset}.txt", f"RUL_{subset}.txt"]
        if isinstance(subset, str)
        else {
            "qsar-fish-toxicity": ["qsar/qsar_fish_toxicity.csv"],
            "concrete-strength": ["concrete/Concrete_Data.xls"],
        }[task_id]
    )
    observed: dict[str, str] = {}
    for relative in relatives:
        path = source_root.joinpath(*Path(relative).parts)
        if not path.is_file():
            raise FileNotFoundError(f"missing benchmark source: {relative}")
        observed[relative] = _sha256(path)
        if observed[relative] != EXPECTED_SOURCE_SHA256[relative]:
            raise ValueError(f"source hash mismatch: {relative}")
    return observed


def _write_regression_splits(
    frame: pd.DataFrame, workspace: Path, owner: Path
) -> dict[str, int]:
    rng = np.random.default_rng(SPLIT_SEED)
    ranked = frame["target"].rank(method="first").to_numpy(dtype=int) - 1
    strata = ranked % 10
    splits: dict[str, list[int]] = {"train": [], "validation": [], "test": []}
    for stratum in sorted(set(strata.tolist())):
        indices = np.flatnonzero(strata == stratum)
        rng.shuffle(indices)
        train_end = int(0.6 * len(indices))
        validation_end = int(0.8 * len(indices))
        splits["train"].extend(indices[:train_end].tolist())
        splits["validation"].extend(indices[train_end:validation_end].tolist())
        splits["test"].extend(indices[validation_end:].tolist())
    public = workspace / "public"
    public.mkdir(parents=True)
    owner.mkdir(parents=True)
    train = frame.iloc[sorted(splits["train"])].copy()
    validation = frame.iloc[sorted(splits["validation"])].copy()
    test = frame.iloc[sorted(splits["test"])].copy()
    train.to_csv(public / "train.csv", index=False)
    validation.drop(columns="target").to_csv(public / "validation_inputs.csv", index=False)
    validation[["row_id", "target"]].to_csv(public / "validation_labels.csv", index=False)
    validation.drop(columns="target").to_csv(owner / "public_inputs.csv", index=False)
    validation[["row_id", "target"]].to_csv(owner / "public_labels.csv", index=False)
    test.drop(columns="target").to_csv(owner / "test_inputs.csv", index=False)
    test[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    return {name: len(rows) for name, rows in splits.items()}


def _read_cmapss(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, sep=r"\s+", header=None)
    if frame.shape[1] != len(CMAPSS_COLUMNS):
        raise ValueError(f"unexpected C-MAPSS column count in {path}")
    frame.columns = CMAPSS_COLUMNS
    frame["unit_id"] = frame["unit_id"].astype(int)
    frame["cycle"] = frame["cycle"].astype(int)
    return frame


def _write_cmapss_splits(
    source_root: Path, workspace: Path, owner: Path, subset: str
) -> dict[str, int]:
    full_train = _read_cmapss(source_root / f"train_{subset}.txt")
    official_test = _read_cmapss(source_root / f"test_{subset}.txt")
    official_rul = pd.read_csv(
        source_root / f"RUL_{subset}.txt", sep=r"\s+", header=None
    )[0]
    units = np.array(sorted(full_train["unit_id"].unique()), dtype=int)
    rng = np.random.default_rng(SPLIT_SEED)
    rng.shuffle(units)
    validation_units = set(units[-max(1, int(0.2 * len(units))) :].tolist())
    train = full_train[~full_train["unit_id"].isin(validation_units)].copy()
    train_max = train.groupby("unit_id")["cycle"].transform("max")
    train["target"] = train_max - train["cycle"]
    validation_rows: list[pd.DataFrame] = []
    validation_labels: list[dict[str, float | int]] = []
    for unit_id in sorted(validation_units):
        unit = full_train[full_train["unit_id"] == unit_id].copy()
        maximum = int(unit["cycle"].max())
        fraction = 0.55 + 0.25 * ((unit_id * 7919) % 1000) / 999.0
        cutoff = min(maximum - 1, max(2, int(maximum * fraction)))
        validation_rows.append(unit[unit["cycle"] <= cutoff])
        validation_labels.append({"row_id": unit_id, "target": maximum - cutoff})
    public = workspace / "public"
    public.mkdir(parents=True)
    owner.mkdir(parents=True)
    train.to_csv(public / "train.csv", index=False)
    pd.concat(validation_rows, ignore_index=True).to_csv(
        public / "validation_inputs.csv", index=False
    )
    public_validation_inputs = pd.concat(validation_rows, ignore_index=True)
    public_validation_labels = pd.DataFrame(validation_labels)
    public_validation_inputs.to_csv(owner / "public_inputs.csv", index=False)
    public_validation_labels.to_csv(public / "validation_labels.csv", index=False)
    public_validation_labels.to_csv(owner / "public_labels.csv", index=False)
    official_test.to_csv(owner / "test_inputs.csv", index=False)
    test_units = sorted(official_test["unit_id"].unique())
    if len(test_units) != len(official_rul):
        raise ValueError("C-MAPSS test units and RUL labels do not align")
    pd.DataFrame(
        {"row_id": test_units, "target": official_rul.to_numpy(dtype=float)}
    ).to_csv(owner / "test_labels.csv", index=False)
    return {
        "train_units": int(train["unit_id"].nunique()),
        "train_rows": len(train),
        "validation_units": len(validation_units),
        "validation_rows": sum(len(frame) for frame in validation_rows),
        "test_units": len(test_units),
        "test_rows": len(official_test),
    }


def _load_qsar(source_root: Path) -> pd.DataFrame:
    frame = pd.read_csv(
        source_root / "qsar" / "qsar_fish_toxicity.csv",
        sep=";",
        header=None,
        names=QSAR_COLUMNS,
    )
    frame.insert(0, "row_id", np.arange(len(frame), dtype=int))
    return frame


def _load_concrete(source_root: Path) -> pd.DataFrame:
    csv_path = source_root / "concrete" / "concrete.csv"
    if csv_path.is_file():
        frame = pd.read_csv(csv_path)
    else:
        try:
            frame = pd.read_excel(
                source_root / "concrete" / "Concrete_Data.xls", engine="xlrd"
            )
        except ImportError as exc:
            raise RuntimeError(
                "building concrete-strength from XLS requires xlrd>=2"
            ) from exc
    if frame.shape[1] != len(CONCRETE_COLUMNS):
        raise ValueError("unexpected concrete dataset column count")
    frame.columns = CONCRETE_COLUMNS
    frame.insert(0, "row_id", np.arange(len(frame), dtype=int))
    return frame


def _program(task_id: str, spec: dict[str, Any]) -> str:
    special = (
        "Training rows are complete run-to-failure cycles with unit_id, cycle, three settings, "
        "21 sensors, and target RUL. Evaluation rows contain truncated trajectories; emit one "
        "prediction per unit_id."
        if task_id.startswith("cmapss-") or spec.get("trajectory_task") is True
        else "Training rows contain row_id, named scientific features, and target. Evaluation rows omit target; emit one prediction per row_id."
    )
    return f'''# {spec["title"]}

{spec["objective"]}

## Contract

- Edit only `method.py`.
- Keep the CLI `--train`, `--eval`, and `--out` interface.
- Write exactly two CSV columns: `row_id,prediction`.
- {special}
- The hypothesis space is open: the controller supplies no method menu or candidate set.
- Public validation reports RMSE, MAE, and R2; lower RMSE is primary.
- The endpoint evaluator and test labels are controller-owned and hidden.
- Each round permits at most three public evaluations and 120 CPU seconds per evaluation.

Use each round for one testable scientific mechanism. Do not inspect sibling arms, historical runs, controller files, or network resources.
'''


def _task_contract(
    task_id: str, spec: dict[str, Any], *, controller: bool = False
) -> dict[str, Any]:
    prior_context = dict(
        spec.get("controller_prior_context", spec["prior_context"])
        if controller
        else spec["prior_context"]
    )
    source_urls = (
        list(spec["source_urls"])
        if controller or not spec.get("hide_source_urls_from_agent")
        else []
    )
    benchmark = (
        spec.get("controller_benchmark", spec["benchmark"])
        if controller
        else spec["benchmark"]
    )
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": task_id,
        "task_objective": str(spec["objective"]),
        "benchmark": str(benchmark),
        "budget": "Three rounds; at most three public validations per round; 120 CPU seconds per validation.",
        "known_baseline": "Frozen HistGradientBoostingRegressor over the directly available numeric columns.",
        "reproduction_target": "Reproduce the frozen baseline on public validation before testing one mechanism-level change.",
        "primary_metrics": ["rmse"],
        "secondary_metrics": list(spec["secondary_metrics"]),
        "allowed_edits": ["method.py"],
        "forbidden_edits": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public data",
            "owner evaluator",
            "task split",
        ],
        "forbidden_inputs": [
            "hidden endpoint inputs, labels, or metrics",
            "sibling-arm outputs",
            "historical EGAB trajectories",
            "current-run endpoint metrics during prior compilation",
        ],
        "task_visible_local_files": [
            "program.md",
            "task_contract.json",
            "method.py",
            "public/train.csv",
            "public/validation_inputs.csv",
        ],
        "source_constraints": [
            "Use public material available before the first task attempt.",
            "Retain at least two independent sources for any sampled property.",
            *source_urls,
        ],
        "fixed_conditions": [
            "The data hashes, split, baseline, edit surface, metric, and stopping rule are frozen before arm endpoints.",
            "The same task package and public-evaluation budget are used for every arm.",
            "No task may be replaced based on treatment outcomes.",
        ],
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": (
                "controller_prior_compilation_only"
                if controller
                else "shared_with_all_arms"
            ),
            "descriptors": list(prior_context["descriptors"]),
            "exchangeability_scope": str(prior_context["exchangeability_scope"]),
            "excluded_information": [
                "target labels or target values",
                "validation or endpoint metrics",
                "residuals or fitted-error summaries",
                (
                    "held-out split identity or endpoint outcomes"
                    if controller
                    else "hidden benchmark identity or hidden endpoint outcomes"
                ),
                "sibling trajectories or current-run feedback",
            ],
        },
        "available_capabilities": [
            "python:numpy",
            "python:pandas",
            "python:scikit-learn",
            "data:public-train-validation",
        ],
        "protected_edit_markers": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public/",
            "owner_eval/",
        ],
        "metric_key": "rmse",
        "metric_direction": "decrease",
        "allowed_edit_surface": ["method.py"],
        "public_validation_entrypoint": "validate_public.py",
        "agent_context_files": [],
    }


def _public_validation(include_nasa_score: bool) -> str:
    nasa = ", include_nasa_score=True" if include_nasa_score else ""
    return f'''from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from score_public import invalid_metrics, score_predictions


def main() -> int:
    root = Path(__file__).resolve().parent
    submission = root / "submission.public-validation.csv"
    metrics_path = root / "public_validation_metrics.json"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--train",
            "public/train.csv",
            "--eval",
            "public/validation_inputs.csv",
            "--out",
            str(submission),
        ],
        cwd=root,
        check=False,
        timeout=120,
    )
    if completed.returncode == 0:
        try:
            metrics = score_predictions(
                root / "public" / "validation_labels.csv", submission{nasa}
            )
        except Exception as exc:
            metrics = invalid_metrics(str(exc), include_nasa_score={include_nasa_score!r})
    else:
        metrics = invalid_metrics(
            f"method exited with code {{completed.returncode}}",
            include_nasa_score={include_nasa_score!r},
        )
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    return 0 if metrics["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _owner_launcher(task_id: str, include_nasa_score: bool) -> str:
    nasa = ", include_nasa_score=True" if include_nasa_score else ""
    return f'''from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from scorer import invalid_metrics, score_predictions


TASK_ID = {task_id!r}


def _sanitized_environment() -> dict[str, str]:
    blocked = re.compile(r"PASSWORD|TOKEN|SECRET|API_KEY|AUTH|CREDENTIAL", re.I)
    return {{key: value for key, value in os.environ.items() if not blocked.search(key)}}


def _evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py"):
        digest.update(name.encode("utf-8"))
        digest.update(b"\\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\\0")
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.task_id != TASK_ID or args.phase not in {{"smoke", "confirmatory"}}:
        raise SystemExit(2)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=args.output_dir) as temporary:
        sandbox = Path(temporary)
        method = sandbox / "method.py"
        train = sandbox / "train.csv"
        evaluate = sandbox / "evaluation_inputs.csv"
        submission = args.output_dir / "submission.csv"
        shutil.copy2(args.workspace / "method.py", method)
        shutil.copy2(args.workspace / "public" / "train.csv", train)
        evaluation_name = (
            "public_inputs.csv" if args.phase == "smoke" else "test_inputs.csv"
        )
        labels_name = (
            "public_labels.csv" if args.phase == "smoke" else "test_labels.csv"
        )
        shutil.copy2(args.owner_evaluator_root / evaluation_name, evaluate)
        completed = subprocess.run(
            [
                sys.executable,
                str(method),
                "--train",
                str(train),
                "--eval",
                str(evaluate),
                "--out",
                str(submission),
            ],
            cwd=sandbox,
            check=False,
            timeout=120,
            env=_sanitized_environment(),
        )
    if completed.returncode == 0:
        try:
            metrics = score_predictions(
                args.owner_evaluator_root / labels_name, submission{nasa}
            )
        except Exception as exc:
            metrics = invalid_metrics(str(exc), include_nasa_score={include_nasa_score!r})
    else:
        metrics = invalid_metrics(
            f"method exited with code {{completed.returncode}}",
            include_nasa_score={include_nasa_score!r},
        )
    metrics["evaluator_sha256"] = _evaluator_sha256(args.owner_evaluator_root)
    (args.output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\\n", encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2))
    return 0 if metrics["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build_task(
    source_root: Path,
    output_root: Path,
    task_id: str,
    *,
    verify_source_hashes: bool = True,
) -> dict[str, Any]:
    if task_id not in TASKS:
        raise ValueError(f"unknown task: {task_id}")
    source_root = Path(source_root).resolve()
    output_root = Path(output_root).resolve()
    if output_root.exists():
        raise FileExistsError(f"output already exists: {output_root}")
    source_hashes = (
        _verify_sources(source_root, task_id) if verify_source_hashes else {}
    )
    workspace = output_root / "workspace_seed"
    owner = output_root / "owner_eval"
    workspace.mkdir(parents=True)
    subset = TASKS[task_id].get("cmapss_subset")
    if isinstance(subset, str):
        split_counts = _write_cmapss_splits(
            source_root, workspace, owner, subset
        )
    else:
        frame = (
            _load_qsar(source_root)
            if task_id == "qsar-fish-toxicity"
            else _load_concrete(source_root)
        )
        split_counts = _write_regression_splits(frame, workspace, owner)
    spec = TASKS[task_id]
    (workspace / "program.md").write_text(_program(task_id, spec), encoding="utf-8")
    agent_task_contract = _task_contract(task_id, spec)
    controller_task_contract = _task_contract(task_id, spec, controller=True)
    agent_contract_errors = validate_task_contract(agent_task_contract)
    controller_contract_errors = validate_prior_compiler_task_contract(
        controller_task_contract
    )
    if agent_contract_errors or controller_contract_errors:
        raise ValueError(
            "invalid generated task contracts: "
            f"agent={agent_contract_errors}, controller={controller_contract_errors}"
        )
    (workspace / "task_contract.json").write_text(
        json.dumps(agent_task_contract, indent=2) + "\n", encoding="utf-8"
    )
    prior_task_contract = output_root / "prior_task_contract.json"
    prior_task_contract.write_text(
        json.dumps(controller_task_contract, indent=2) + "\n",
        encoding="utf-8",
    )
    (workspace / "method.py").write_text(BASELINE_METHOD, encoding="utf-8")
    (workspace / "validate_public.py").write_text(
        _public_validation(bool(spec["include_nasa_score"])), encoding="utf-8"
    )
    scorer = Path(__file__).with_name("regression_benchmark_scorer.py")
    shutil.copy2(scorer, workspace / "score_public.py")
    shutil.copy2(scorer, owner / "scorer.py")
    (owner / "launcher.py").write_text(
        _owner_launcher(task_id, bool(spec["include_nasa_score"])), encoding="utf-8"
    )
    evaluator_code_sha256 = _named_files_sha256(
        owner, ("launcher.py", "scorer.py")
    )
    manifest = {
        "contract_version": "egab.heldout_scientific_task.v1",
        "task_id": task_id,
        "selection_status": "frozen_before_arm_endpoints",
        "split_seed": SPLIT_SEED,
        "source_sha256": source_hashes,
        "split_counts": split_counts,
        "primary_metric": "rmse",
        "metric_direction": "decrease",
        "rounds": 3,
        "public_evaluations_per_round": 3,
        "evaluation_timeout_seconds": 120,
        "evaluator_code_sha256": evaluator_code_sha256,
        "prior_task_contract_sha256": _sha256(prior_task_contract),
        "workspace_seed_sha256": {
            path.relative_to(workspace).as_posix(): _sha256(path)
            for path in sorted(workspace.rglob("*"))
            if path.is_file()
        },
        "owner_evaluator_sha256": {
            path.relative_to(owner).as_posix(): _sha256(path)
            for path in sorted(owner.rglob("*"))
            if path.is_file()
        },
    }
    (output_root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--task-id", choices=sorted(TASKS), required=True)
    parser.add_argument("--skip-source-hash-check", action="store_true")
    args = parser.parse_args()
    manifest = build_task(
        args.source_root,
        args.output_root,
        args.task_id,
        verify_source_hashes=not args.skip_source_hash_check,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
