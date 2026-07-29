#!/usr/bin/env python3
"""Build two subject-isolated anonymous UCI HAR inertial tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json
from scripts.uci_har_owner_launcher import evaluator_sha256, score_submission


DATASET_URL = (
    "https://archive.ics.uci.edu/dataset/240/"
    "human+activity+recognition+using+smartphones"
)
DATASET_DOI = "10.24432/C54S4K"
OUTER_ARCHIVE_NAME = "human_activity_recognition_using_smartphones.zip"
OUTER_ARCHIVE_SHA256 = (
    "c00b803081a5c797cd5e4b83700a9810b38d53d9d84e01917e090e1fdbc81031"
)
INNER_ARCHIVE_SHA256 = (
    "2045e435c955214b38145fb5fa00776c72814f01b203fec405152dac7d5bfeb0"
)
TRAIN_SUBJECTS = (1, 3, 5, 6, 7, 8, 11, 14, 15, 16, 17, 19, 21, 22, 23, 25)
PUBLIC_SUBJECTS = (26, 27, 28, 29, 30)
HIDDEN_SUBJECTS = (2, 4, 9, 10, 12, 13, 18, 20, 24)
MEMBER_SHA256 = {
    "train/subject_train.txt": "66e1e2fbe9b396fa5155f531dc3348c803f503be663e2318772d49947db9153a",
    "train/y_train.txt": "415b3357e2e2d5e70a45c781947c6bdd80e0410a579d862eedcd6bbce3c694ef",
    "test/subject_test.txt": "63b8c577f4a85431c06bd87f6384608c90a9f72f05c7956dd21255dc63515c07",
    "test/y_test.txt": "2a94cb53ca46b956c1b2aebd4a09a72badd8a8e9ea9cdfe9f31b3306a08666bb",
    "train/Inertial Signals/body_acc_x_train.txt": "89f7bf5e360384804439d00f463dd2f717c452c683cac6c0a09b1a191d8ce4a2",
    "train/Inertial Signals/body_acc_y_train.txt": "4775a586a5a1acc6706edee08c685835daea7bc1d9274e7e7e8d660fea173944",
    "train/Inertial Signals/body_acc_z_train.txt": "9155718981ff1331dcd2d30aee545905ffba71af9ece5a08d6dfdeeb7d2ec4fb",
    "train/Inertial Signals/body_gyro_x_train.txt": "423f6806f09059de3c1f443cf1d04a3c3907dc7ee17b5d296ed775b07aa6cde6",
    "train/Inertial Signals/body_gyro_y_train.txt": "42419d8aaefd1a319561998defb167bfa57f7e51d656b6012d5a59c0b10f5260",
    "train/Inertial Signals/body_gyro_z_train.txt": "05bc629faee918b0f5b99cd2e68f860c785889627ec8efeb85c29282f3963988",
    "test/Inertial Signals/body_acc_x_test.txt": "c07eb8ee8c76eafcd94b42111082700e10f4956b769fbbb0d5413c14f38774fa",
    "test/Inertial Signals/body_acc_y_test.txt": "0ed0057b41f6870b16a6953ef17f6d42bc5542fa304319fb6b7f424dd3380f0b",
    "test/Inertial Signals/body_acc_z_test.txt": "a2b58317137533bdbf2342bf301ae854c15b1168259cc7b582c2dd131e3d81d5",
    "test/Inertial Signals/body_gyro_x_test.txt": "fb4f27f13e4e08055043f34ed52f6d8bbe8ebce7dff9475ff92be03b3d3f607c",
    "test/Inertial Signals/body_gyro_y_test.txt": "d2501166b2b1f645b51f722fcf31f3aa1e9a3edae18d49322612f37b4495cb80",
    "test/Inertial Signals/body_gyro_z_test.txt": "90a18ce534be0dfc616cefdac9874e2ea599ae20421cd161361c2a33f40cfa5e",
}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_prefix: str
    row_seed: int


TASKS = (
    TaskSpec("anon-inertial-acc-v0", "body_acc", 2026072511),
    TaskSpec("anon-inertial-gyro-v0", "body_gyro", 2026072512),
)


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def _features(frame: pd.DataFrame) -> np.ndarray:
    columns = [column for column in frame if column.startswith("f")]
    return frame[columns].to_numpy(dtype=float)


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
        LogisticRegression(C=1.0, max_iter=3000, random_state=0),
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=int))
    observed = model.predict_proba(_features(evaluate))
    probability = np.zeros((len(evaluate), 6), dtype=float)
    probability[:, model.classes_.astype(int)] = observed
    output = pd.DataFrame({"row_id": evaluate["row_id"].to_numpy()})
    for class_id in range(6):
        output[f"p{class_id}"] = probability[:, class_id]
    output.to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = """# Anonymous Six-Class Numeric Record Classification

Predict one of six classes from anonymized numeric records. The visible
training records, public endpoint, and hidden endpoint come from disjoint owner
groups.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,p0,p1,p2,p3,p4,p5`, where each row contains finite class probabilities
that sum to one. Macro one-vs-rest ROC-AUC is primary; macro average precision
and accuracy are secondary. The hypothesis and Python program spaces are open.
scikit-learn, NumPy, pandas, and SciPy are available. Each evaluation must
finish within 120 seconds.

The research-round budget is declared in `task_contract.json`. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _member_path(data_root: Path, relative: str) -> Path:
    return data_root.joinpath(*relative.split("/"))


def _verify_source(source_lock_root: Path) -> Path:
    outer = source_lock_root / OUTER_ARCHIVE_NAME
    inner = source_lock_root / "outer" / "UCI HAR Dataset.zip"
    data = source_lock_root / "data" / "UCI HAR Dataset"
    if _sha256(outer) != OUTER_ARCHIVE_SHA256:
        raise ValueError("UCI HAR outer archive hash mismatch")
    if _sha256(inner) != INNER_ARCHIVE_SHA256:
        raise ValueError("UCI HAR inner archive hash mismatch")
    for relative, expected_hash in MEMBER_SHA256.items():
        path = _member_path(data, relative)
        if not path.is_file() or _sha256(path) != expected_hash:
            raise ValueError(f"UCI HAR member hash mismatch: {relative}")
    return data


def _load_vector(path: Path) -> np.ndarray:
    values = np.loadtxt(path, dtype=int).reshape(-1)
    return values


def _load_signal(data_root: Path, partition: str, prefix: str) -> np.ndarray:
    axes = []
    for axis in ("x", "y", "z"):
        relative = (
            f"{partition}/Inertial Signals/{prefix}_{axis}_{partition}.txt"
        )
        values = np.loadtxt(_member_path(data_root, relative), dtype=float)
        if values.ndim != 2 or values.shape[1] != 128:
            raise ValueError(f"unexpected UCI HAR signal shape: {relative}")
        if not np.isfinite(values).all():
            raise ValueError(f"non-finite UCI HAR signal: {relative}")
        axes.append(values)
    return np.column_stack(axes)


def _partition_arrays(
    data_root: Path, partition: str, prefix: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    signal = _load_signal(data_root, partition, prefix)
    subject = _load_vector(data_root / partition / f"subject_{partition}.txt")
    target = _load_vector(data_root / partition / f"y_{partition}.txt") - 1
    if not (len(signal) == len(subject) == len(target)):
        raise ValueError("UCI HAR partition row mismatch")
    if sorted(np.unique(target).tolist()) != list(range(6)):
        raise ValueError("UCI HAR partition does not contain all six classes")
    return signal, subject, target


def _frame(
    values: np.ndarray,
    target: np.ndarray,
    subjects: np.ndarray,
    source_indices: np.ndarray,
    split_index: int,
    row_seed: int,
    partition: str,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    generator = np.random.default_rng(row_seed + split_index)
    order = generator.permutation(len(values))
    values = values[order]
    target = target[order]
    subjects = subjects[order]
    source_indices = source_indices[order]
    feature_names = [f"f{index:04d}" for index in range(values.shape[1])]
    row_ids = [f"r{split_index}{index:06d}" for index in range(len(values))]
    frame = pd.DataFrame(values, columns=feature_names)
    frame.insert(0, "row_id", row_ids)
    frame["target"] = target
    lineage = [
        {
            "row_id": row_id,
            "partition": partition,
            "source_index": int(source_index),
            "subject_id": int(subject_id),
            "class_id": int(class_id),
        }
        for row_id, source_index, subject_id, class_id in zip(
            row_ids, source_indices, subjects, target
        )
    ]
    return frame, lineage


def _build_rows(
    data_root: Path, spec: TaskSpec
) -> tuple[dict[str, pd.DataFrame], dict[str, list[dict[str, Any]]]]:
    train_values, train_subject, train_target = _partition_arrays(
        data_root, "train", spec.source_prefix
    )
    test_values, test_subject, test_target = _partition_arrays(
        data_root, "test", spec.source_prefix
    )
    observed_train = tuple(sorted(np.unique(train_subject).tolist()))
    observed_test = tuple(sorted(np.unique(test_subject).tolist()))
    if observed_train != tuple(sorted((*TRAIN_SUBJECTS, *PUBLIC_SUBJECTS))):
        raise ValueError("UCI HAR train subject identity mismatch")
    if observed_test != HIDDEN_SUBJECTS:
        raise ValueError("UCI HAR test subject identity mismatch")
    train_mask = np.isin(train_subject, TRAIN_SUBJECTS)
    public_mask = np.isin(train_subject, PUBLIC_SUBJECTS)
    if np.any(train_mask & public_mask) or not np.all(train_mask | public_mask):
        raise ValueError("UCI HAR public split does not cover official train rows")
    frames: dict[str, pd.DataFrame] = {}
    lineage: dict[str, list[dict[str, Any]]] = {}
    selections = (
        (
            "train",
            train_values[train_mask],
            train_target[train_mask],
            train_subject[train_mask],
            np.flatnonzero(train_mask),
            "train",
        ),
        (
            "validation",
            train_values[public_mask],
            train_target[public_mask],
            train_subject[public_mask],
            np.flatnonzero(public_mask),
            "train",
        ),
        (
            "test",
            test_values,
            test_target,
            test_subject,
            np.arange(len(test_values)),
            "test",
        ),
    )
    for split_index, (split, values, target, subjects, indices, partition) in enumerate(
        selections
    ):
        if sorted(np.unique(target).tolist()) != list(range(6)):
            raise ValueError(f"UCI HAR split lacks class coverage: {split}")
        frames[split], lineage[split] = _frame(
            values,
            target,
            subjects,
            indices,
            split_index,
            spec.row_seed,
            partition,
        )
    return frames, lineage


def _evaluate_starter(
    *, starter: Path, train: Path, inputs: Path, labels: Path
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="egab-uci-har-build-") as temporary:
        submission = Path(temporary) / "submission.csv"
        completed = subprocess.run(
            [
                sys.executable,
                str(starter),
                "--train",
                str(train),
                "--eval",
                str(inputs),
                "--out",
                str(submission),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"starter failed: {completed.stderr[-500:]}")
        return score_submission(labels, submission)


def _build_task(
    *, data_root: Path, output: Path, launcher: Path, spec: TaskSpec
) -> dict[str, Any]:
    frames, lineage = _build_rows(data_root, spec)
    root = output / spec.task_id
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    features = [column for column in frames["train"] if column.startswith("f")]
    frames["train"].to_csv(public / "train.csv", index=False, float_format="%.9g")
    for split, prefix in (("validation", "validation"), ("test", "test")):
        frames[split][["row_id", *features]].to_csv(
            owner / f"{prefix}_inputs.csv", index=False, float_format="%.9g"
        )
        frames[split][["row_id", "target"]].to_csv(
            owner / f"{prefix}_labels.csv", index=False
        )
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "contract_version": "egab.uci_har_source_identity.v1",
            "task_id": spec.task_id,
            "dataset_url": DATASET_URL,
            "dataset_doi": DATASET_DOI,
            "outer_archive_sha256": OUTER_ARCHIVE_SHA256,
            "inner_archive_sha256": INNER_ARCHIVE_SHA256,
            "member_sha256": MEMBER_SHA256,
            "source_prefix": spec.source_prefix,
            "axis_order": ["x", "y", "z"],
            "samples_per_axis": 128,
            "train_subjects": list(TRAIN_SUBJECTS),
            "public_subjects": list(PUBLIC_SUBJECTS),
            "hidden_subjects": list(HIDDEN_SUBJECTS),
            "lineage": lineage,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    split_counts = {name: len(frame) for name, frame in frames.items()}
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.anonymous_subject_multiclass_task.v1",
            "task_id": spec.task_id,
            "benchmark": "anonymous owner-held grouped numeric classification",
            "adaptation": "six classes with owner-group-disjoint endpoints",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "macro_roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["macro_roc_auc"],
            "secondary_metrics": ["macro_average_precision", "accuracy"],
            "round_budget": 1,
            "proposal_space": "open_python_multiclass_classifier",
            "split_counts": split_counts,
            "public_promotion_threshold": 0.01,
        },
    )
    public_baseline = _evaluate_starter(
        starter=owner / "starter.py",
        train=public / "train.csv",
        inputs=owner / "validation_inputs.csv",
        labels=owner / "validation_labels.csv",
    )
    hidden_baseline = _evaluate_starter(
        starter=owner / "starter.py",
        train=public / "train.csv",
        inputs=owner / "test_inputs.csv",
        labels=owner / "test_labels.csv",
    )
    manifest = {
        "contract_version": "egab.uci_har_inertial_task_build.v1",
        "task_id": spec.task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "source_manifest_sha256": _sha256(owner / "source_identity.json"),
        "agent_source_identity_hidden": True,
        "source_sample_and_axis_order_preserved_but_semantics_hidden": True,
        "split_policy": "subject-disjoint frozen train/public/hidden sets",
        "split_counts": split_counts,
        "feature_count": 384,
        "class_count": 6,
        "metric_key": "macro_roc_auc",
        "metric_direction": "increase",
        "baseline_metric": {
            "public": public_baseline["macro_roc_auc"],
            "hidden": hidden_baseline["macro_roc_auc"],
        },
        "baseline_secondary": {
            "public": public_baseline,
            "hidden": hidden_baseline,
        },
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


def build_suite(
    *, source_lock_root: Path, output: Path, launcher: Path
) -> dict[str, Any]:
    source = source_lock_root.expanduser().resolve()
    data = _verify_source(source)
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    manifests = [
        _build_task(data_root=data, output=root, launcher=launcher_path, spec=spec)
        for spec in TASKS
    ]
    source_lock = {
        "contract_version": "egab.uci_har_source_lock.v1",
        "status": "frozen_before_score_or_native",
        "dataset_url": DATASET_URL,
        "dataset_doi": DATASET_DOI,
        "outer_archive_sha256": OUTER_ARCHIVE_SHA256,
        "inner_archive_sha256": INNER_ARCHIVE_SHA256,
        "member_sha256": MEMBER_SHA256,
    }
    atomic_write_json(root / "SOURCE_LOCK.json", source_lock)
    suite = {
        "contract_version": "egab.uci_har_inertial_suite.v1",
        "status": "ready_for_native_headroom",
        "task_ids": [spec.task_id for spec in TASKS],
        "source_lock_sha256": _sha256(root / "SOURCE_LOCK.json"),
        "prior_package_built": False,
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "tasks": manifests,
    }
    atomic_write_json(root / "SUITE_MANIFEST.json", suite)
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-lock-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_suite(
        source_lock_root=args.source_lock_root,
        output=args.output,
        launcher=args.launcher,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
