#!/usr/bin/env python3
"""Build a frozen anonymous C-MAPSS FD002 sequential-regression task."""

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
from sklearn.ensemble import HistGradientBoostingRegressor

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.cmapss_fd002_owner_launcher import evaluator_sha256
from scripts.regression_benchmark_scorer import score_predictions


TASK_ID = "anon-sequential-horizon-fd2-v0"
SOURCE_COMMIT = "2f711de6746601afef1e016ba4e98fea3b5f92ff"
SOURCE_SHA256 = {
    "train_FD002.txt": "dac6c4dbc4e7c1bdeb5747da3d313d05c395bb99801b44a002b26a2ba13d788f",
    "test_FD002.txt": "de7b5bf7e998a985c378488480528b7c02cff1406a46740def362dda8d9b4e02",
    "RUL_FD002.txt": "c851dd96a6ea6998d3c4a8f834d3c8013aa90e93a6ed950dc826ad0655b2906b",
}
FEATURES = [f"X{index:02d}" for index in range(24)]
PUBLIC_SEQUENCE_COUNT = 104
SPLIT_SALT = "egab-cmapss-fd002-public-hidden-v1"


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor


FEATURES = [f"X{index:02d}" for index in range(24)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = HistGradientBoostingRegressor(
        max_iter=200,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=0,
    )
    model.fit(
        train[["step", *FEATURES]].to_numpy(dtype=float),
        train["target"].to_numpy(dtype=float),
    )
    final = evaluate.groupby("sequence_id", sort=True).tail(1)
    prediction = np.maximum(
        0.0,
        model.predict(final[["step", *FEATURES]].to_numpy(dtype=float)),
    )
    pd.DataFrame(
        {"row_id": final["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PUBLIC_VALIDATOR = '''from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd


def main() -> int:
    root = Path(__file__).resolve().parent
    output = root / "submission.public-validation.csv"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--train",
            str(root / "public" / "train.csv"),
            "--eval",
            str(root / "public" / "query.csv"),
            "--out",
            str(output),
        ],
        cwd=root,
        check=False,
        timeout=30,
    )
    try:
        if completed.returncode != 0:
            raise ValueError(f"method exited with code {completed.returncode}")
        expected = set(
            pd.read_csv(root / "public" / "query.csv", usecols=["row_id"])[
                "row_id"
            ]
        )
        submission = pd.read_csv(output)
        if list(submission.columns) != ["row_id", "prediction"]:
            raise ValueError("submission columns are invalid")
        prediction = submission["prediction"].to_numpy(dtype=float)
        if submission["row_id"].duplicated().any():
            raise ValueError("submission row IDs are duplicated")
        if set(submission["row_id"]) != expected:
            raise ValueError("submission row coverage is invalid")
        if not all(math.isfinite(float(value)) and value >= 0.0 for value in prediction):
            raise ValueError("predictions must be finite and nonnegative")
        status = {
            "status": "format_ok",
            "prediction_count": len(submission),
            "metric_revealed": False,
        }
    except Exception as exc:
        status = {
            "status": "invalid_submission",
            "reason": str(exc),
            "metric_revealed": False,
        }
    print(json.dumps(status, indent=2))
    return 0 if status["status"] == "format_ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = '''# Anonymous Sequential Remaining-Horizon Regression

Improve `method.py` to minimize public root mean squared error (`rmse`).

The training set contains independent multivariate sequences observed through
their terminal step. Each row has `sequence_id`, `step`, and 24 anonymous
numeric measurements `X00` through `X23`. Its target is the number of steps
remaining until that sequence terminates. Query sequences stop before their
terminal step; predict the remaining horizon at the final observed row of each
query sequence.

The implementation space is open: feature construction, preprocessing,
estimators, trajectory summaries, validation, and ensembling may all change.
Only `method.py` is editable. Preserve the CLI `--train`, `--eval`, and
`--out`; write exactly `row_id,prediction`. The evaluator is CPU-only and
allows 30 seconds per candidate. Predictions must be finite and nonnegative.

Use one falsifiable mechanism per round. Do not inspect hidden labels, sibling
runs, historical results, owner files, source identity, or network resources.
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_sources(source: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    for name, expected in SOURCE_SHA256.items():
        observed = _sha256(source / name)
        if observed != expected:
            raise ValueError(f"source hash mismatch for {name}: {observed}")
    train = np.loadtxt(source / "train_FD002.txt")
    test = np.loadtxt(source / "test_FD002.txt")
    rul = np.loadtxt(source / "RUL_FD002.txt").reshape(-1)
    if train.shape != (53759, 26) or test.shape != (33991, 26):
        raise ValueError("unexpected FD002 matrix shape")
    if len(rul) != 259 or not np.isfinite(train).all() or not np.isfinite(test).all():
        raise ValueError("unexpected FD002 labels or non-finite values")
    return train, test, rul


def _training_frame(values: np.ndarray) -> pd.DataFrame:
    unit = values[:, 0].astype(int)
    step = values[:, 1].astype(int)
    maximum = {value: int(step[unit == value].max()) for value in np.unique(unit)}
    frame = pd.DataFrame(values[:, 2:], columns=FEATURES)
    frame.insert(0, "step", step)
    frame.insert(0, "sequence_id", [f"train-{value:04d}" for value in unit])
    frame["target"] = [maximum[value] - cycle for value, cycle in zip(unit, step)]
    return frame


def _split_units(unit_ids: np.ndarray) -> tuple[list[int], list[int]]:
    ranked = sorted(
        (int(value) for value in unit_ids),
        key=lambda value: hashlib.sha256(
            f"{SPLIT_SALT}|{value}".encode("ascii")
        ).hexdigest(),
    )
    return ranked[:PUBLIC_SEQUENCE_COUNT], ranked[PUBLIC_SEQUENCE_COUNT:]


def _query_split(
    values: np.ndarray,
    rul: np.ndarray,
    source_units: list[int],
    *,
    prefix: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    all_units = [int(value) for value in np.unique(values[:, 0])]
    label_by_unit = dict(zip(all_units, rul, strict=True))
    rows: list[pd.DataFrame] = []
    labels: list[dict[str, object]] = []
    for index, source_unit in enumerate(sorted(source_units), 1):
        sequence_id = f"{prefix}-sequence-{index:04d}"
        row_id = f"{prefix}-target-{index:04d}"
        selected = values[values[:, 0].astype(int) == source_unit]
        frame = pd.DataFrame(selected[:, 2:], columns=FEATURES)
        frame.insert(0, "step", selected[:, 1].astype(int))
        frame.insert(0, "sequence_id", sequence_id)
        frame.insert(0, "row_id", row_id)
        rows.append(frame)
        labels.append({"row_id": row_id, "target": float(label_by_unit[source_unit])})
    return pd.concat(rows, ignore_index=True), pd.DataFrame(labels)


def _starter_predictions(train: pd.DataFrame, evaluate: pd.DataFrame) -> pd.DataFrame:
    model = HistGradientBoostingRegressor(
        max_iter=200,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=0,
    )
    model.fit(
        train[["step", *FEATURES]].to_numpy(dtype=float),
        train["target"].to_numpy(dtype=float),
    )
    final = evaluate.groupby("sequence_id", sort=True).tail(1)
    return pd.DataFrame(
        {
            "row_id": final["row_id"].to_numpy(),
            "prediction": np.maximum(
                0.0,
                model.predict(final[["step", *FEATURES]].to_numpy(dtype=float)),
            ),
        }
    )


def _profile(train: np.ndarray, test: np.ndarray) -> dict[str, Any]:
    return {
        "contract_version": "egab.public_data_profile.v1",
        "feature_count": 24,
        "feature_names": FEATURES,
        "feature_unique_counts": [
            int(len(np.unique(train[:, index]))) for index in range(2, 26)
        ],
        "train_rows": len(train),
        "train_sequence_count": int(len(np.unique(train[:, 0]))),
        "train_sequences_reach_terminal_step": True,
        "query_rows": len(test),
        "query_sequence_count": int(len(np.unique(test[:, 0]))),
        "query_sequences_are_truncated": True,
        "target_min": 0.0,
        "target_max": float(
            max(
                train[train[:, 0] == value, 1].max() - 1
                for value in np.unique(train[:, 0])
            )
        ),
    }


def build(
    *, source: Path, output: Path, launcher: Path, scorer: Path
) -> dict[str, Any]:
    source = source.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    raw_train, raw_test, rul = _load_sources(source)
    train = _training_frame(raw_train)
    public_units, hidden_units = _split_units(np.unique(raw_test[:, 0]))
    validation_inputs, validation_labels = _query_split(
        raw_test, rul, public_units, prefix="public"
    )
    test_inputs, test_labels = _query_split(
        raw_test, rul, hidden_units, prefix="hidden"
    )
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    train.to_csv(public / "train.csv", index=False, float_format="%.9g")
    validation_inputs.to_csv(public / "query.csv", index=False, float_format="%.9g")
    validation_inputs.to_csv(
        owner / "validation_inputs.csv", index=False, float_format="%.9g"
    )
    validation_labels.to_csv(owner / "validation_labels.csv", index=False)
    test_inputs.to_csv(owner / "test_inputs.csv", index=False, float_format="%.9g")
    test_labels.to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    shutil.copy2(scorer, owner / "scorer.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8")
    (agent / "method.py").write_text(STARTER, encoding="utf-8")
    (agent / "validate_public.py").write_text(PUBLIC_VALIDATOR, encoding="utf-8")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    (public / "data_profile.json").write_text(
        json.dumps(_profile(raw_train, raw_test), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    task_contract = {
        "contract_version": "egab.anonymous_sequential_horizon_task.v1",
        "task_id": TASK_ID,
        "benchmark": "anonymous owner-held sequential remaining-horizon regression",
        "adaptation": "fixed hash split of official truncated query sequences",
        "allowed_edit_surface": ["method.py"],
        "metric_key": "rmse",
        "metric_direction": "decrease",
        "primary_metrics": ["rmse"],
        "secondary_metrics": ["mae", "nasa_score"],
        "round_budget": 4,
        "proposal_space": "open_python_sequential_regression",
        "candidate_timeout_seconds": 30,
        "agent_context_files": ["public/data_profile.json"],
        "split_counts": {
            "train_sequences": 260,
            "public_sequences": len(public_units),
            "hidden_sequences": len(hidden_units),
        },
    }
    (agent / "task_contract.json").write_text(
        json.dumps(task_contract, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    public_submission = root / "public_baseline_submission.csv"
    hidden_submission = root / "hidden_baseline_submission.csv"
    _starter_predictions(train, validation_inputs).to_csv(public_submission, index=False)
    _starter_predictions(train, test_inputs).to_csv(hidden_submission, index=False)
    public_baseline = score_predictions(
        owner / "validation_labels.csv", public_submission, include_nasa_score=True
    )
    hidden_baseline = score_predictions(
        owner / "test_labels.csv", hidden_submission, include_nasa_score=True
    )
    public_submission.unlink()
    hidden_submission.unlink()
    manifest: dict[str, Any] = {
        "contract_version": "egab.cmapss_fd002_build.v1",
        "status": "ready_for_native_canary",
        "task_id": TASK_ID,
        "condition": "NATIVE_only",
        "counted": False,
        "source_repository": "https://github.com/DemetraAS/C-MAPSS",
        "source_commit": SOURCE_COMMIT,
        "benchmark_paper": "https://doi.org/10.1109/PHM.2008.4711414",
        "source_sha256": SOURCE_SHA256,
        "split_salt": SPLIT_SALT,
        "split_rule": "sha256_rank_without_labels",
        "public_source_units_sha256": hashlib.sha256(
            json.dumps(public_units).encode("ascii")
        ).hexdigest(),
        "hidden_source_units_sha256": hashlib.sha256(
            json.dumps(hidden_units).encode("ascii")
        ).hexdigest(),
        "source_unit_ids_visible_to_agent": False,
        "source_identity_visible_to_agent": False,
        "validation_labels_visible_to_agent": False,
        "hidden_inputs_visible_to_agent": False,
        "hidden_labels_visible_to_agent": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "baseline_metric": {
            "public": public_baseline["rmse"],
            "hidden": hidden_baseline["rmse"],
        },
        "baseline_secondary": {
            "public": public_baseline,
            "hidden": hidden_baseline,
        },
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
    parser.add_argument("--scorer", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(
        source=args.source,
        output=args.output,
        launcher=args.launcher,
        scorer=args.scorer,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
