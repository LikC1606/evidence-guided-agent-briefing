#!/usr/bin/env python3
"""Build two leakage-isolated anonymous CWRU vibration tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.io import loadmat

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.cwru_vibration_owner_launcher import evaluator_sha256, score_submission
from scripts.task_prior_contracts import atomic_write_json


OFFICIAL_OVERVIEW_URL = (
    "https://engineering.case.edu/bearingdatacenter/download-data-file"
)
OFFICIAL_TABLE_URL = (
    "https://engineering.case.edu/bearingdatacenter/"
    "12k-drive-end-bearing-fault-data"
)
WINDOW_LENGTH = 2048
WINDOWS_PER_RECORD = 32
CLASS_NAMES = {0: "normal", 1: "inner", 2: "ball", 3: "outer_6"}


@dataclass(frozen=True)
class SourceFile:
    file_id: int
    load_hp: int
    class_id: int
    sha256: str

    @property
    def url(self) -> str:
        return f"https://engineering.case.edu/sites/default/files/{self.file_id}.mat"


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    signal_code: str
    row_seed: int


SOURCE_FILES = (
    SourceFile(97, 0, 0, "16bf48babcf1c7ac224bc1a81cd9eafdb27e42d5cf559761907e067e8eeadf3c"),
    SourceFile(98, 1, 0, "37e6612c05e65c415dcfa2ab27a3fda648a5863160fa898b884a14743044e045"),
    SourceFile(99, 2, 0, "4b97e6b5361f45efb6951dc3b1aebcdb3b89cb69d0f96d6f5c297dd9f45eee75"),
    SourceFile(100, 3, 0, "88a5990cb541320e91505a1d72139e1993500ffe6e292a451011667f4138ca78"),
    SourceFile(209, 0, 1, "9f723d6d9d2eba714c6dc50f99321dffa73d8b1e4d3605675b2c2251511eff80"),
    SourceFile(210, 1, 1, "596692397e77e129a00f7b7a61c4c3ffd6c7a59979b89039e7f70a7431cce1c7"),
    SourceFile(211, 2, 1, "8296a02ee489c2d16cbd9fc278ca2e29b22475cec70ebe840558c78b6b743dc1"),
    SourceFile(212, 3, 1, "bfe13761f545a26b217db897a12d27e16fec74306aa86ade8dbdc8ebe587c253"),
    SourceFile(222, 0, 2, "fcc0ee740fa123b1f4683f555458891719efb2857afd9fdee63e8fde0ed14469"),
    SourceFile(223, 1, 2, "7287410fd2217e3b332c5ab4732a68963be046d7d17bd40efa41cabe6a0514e5"),
    SourceFile(224, 2, 2, "8a16894c2ff4d6bcdb9f4c345c0d5f13737b3bd6d15015d6b566c86e7a3ee7b7"),
    SourceFile(225, 3, 2, "ece92fa141af03473fdfca80d00d9112472a20340224514e79979c6ddc97a6cf"),
    SourceFile(246, 0, 3, "9e02c5e5785f51cc9a60bf31ccb14e6869ff7d452e4aedefa325aa8a6d9da4e9"),
    SourceFile(247, 1, 3, "83ed7f952bd0e1c412ca490e1757a36c4f91ffdef75ce359daaeec4a5b0466fa"),
    SourceFile(248, 2, 3, "d3418e8f9884493548bdddb5406f84a4fd0e73ec153b8f3dfd4633525685ff10"),
    SourceFile(249, 3, 3, "2468c6faf7d93483ffba1f2a10b17820f024d5a34037256e7ee38dfde541e974"),
)
TASKS = (
    TaskSpec("anon-vibration-de-v0", "DE", 2026072501),
    TaskSpec("anon-vibration-fe-v0", "FE", 2026072502),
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
    values = frame[columns].to_numpy(dtype=float)
    quantiles = np.quantile(
        values, [0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99], axis=1
    ).T
    absolute = np.abs(values)
    absolute_quantiles = np.quantile(
        absolute, [0.50, 0.75, 0.90, 0.95, 0.99], axis=1
    ).T
    moments = np.column_stack(
        (
            values.mean(axis=1),
            values.std(axis=1),
            np.mean(values ** 3, axis=1),
            np.mean(values ** 4, axis=1),
            absolute.mean(axis=1),
            absolute.max(axis=1),
        )
    )
    return np.column_stack((quantiles, absolute_quantiles, moments))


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
        LogisticRegression(C=1.0, max_iter=5000, random_state=0),
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=int))
    observed = model.predict_proba(_features(evaluate))
    probability = np.zeros((len(evaluate), 4), dtype=float)
    probability[:, model.classes_.astype(int)] = observed
    output = pd.DataFrame({"row_id": evaluate["row_id"].to_numpy()})
    for class_id in range(4):
        output[f"p{class_id}"] = probability[:, class_id]
    output.to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = """# Anonymous Four-Class Numeric Record Classification

Predict one of four balanced classes from anonymized numeric records. The
visible training records, public endpoint, and hidden endpoint come from
disjoint owner groups.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,p0,p1,p2,p3`, where each row contains finite class probabilities that
sum to one. Macro one-vs-rest ROC-AUC is primary; macro average precision and
accuracy are secondary. The hypothesis and Python program spaces are open.
scikit-learn, NumPy, pandas, and SciPy are available. Each evaluation must
finish within 120 seconds.

The research-round budget is declared in `task_contract.json`. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _signal_key(file_id: int, signal_code: str) -> str:
    return f"X{file_id:03d}_{signal_code}_time"


def _window_offsets(length: int) -> np.ndarray:
    if length < WINDOW_LENGTH * WINDOWS_PER_RECORD:
        raise ValueError("source recording is too short for frozen windows")
    maximum = length - WINDOW_LENGTH
    lower = int(round(0.05 * maximum))
    upper = int(round(0.95 * maximum))
    offsets = np.rint(
        np.linspace(lower, upper, WINDOWS_PER_RECORD, dtype=float)
    ).astype(int)
    if len(np.unique(offsets)) != WINDOWS_PER_RECORD:
        raise ValueError("frozen window offsets are not unique")
    if np.diff(offsets).min() < WINDOW_LENGTH:
        raise ValueError("frozen windows overlap")
    return offsets


def _read_windows(
    source_root: Path, source: SourceFile, signal_code: str
) -> tuple[np.ndarray, list[int]]:
    path = source_root / f"{source.file_id}.mat"
    if not path.is_file() or _sha256(path) != source.sha256:
        raise ValueError(f"CWRU source identity mismatch: {source.file_id}")
    key = _signal_key(source.file_id, signal_code)
    payload = loadmat(path, variable_names=[key])
    if key not in payload:
        raise ValueError(f"CWRU signal key missing: {key}")
    signal = np.asarray(payload[key], dtype=float).reshape(-1)
    if not np.isfinite(signal).all():
        raise ValueError(f"CWRU signal is non-finite: {key}")
    offsets = _window_offsets(len(signal))
    windows = []
    for offset in offsets:
        window = signal[offset : offset + WINDOW_LENGTH].copy()
        window -= window.mean()
        scale = float(np.sqrt(np.mean(window**2)))
        if not math.isfinite(scale) or scale <= 1e-12:
            raise ValueError(f"CWRU window has invalid scale: {key}@{offset}")
        windows.append(window / scale)
    return np.asarray(windows), offsets.tolist()


def _build_rows(
    source_root: Path, spec: TaskSpec
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    split_for_load = {0: "train", 1: "train", 2: "validation", 3: "test"}
    records: dict[str, list[dict[str, Any]]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    lineage: dict[str, list[dict[str, Any]]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    feature_names = [f"f{index:04d}" for index in range(WINDOW_LENGTH)]
    for source in SOURCE_FILES:
        windows, offsets = _read_windows(source_root, source, spec.signal_code)
        split = split_for_load[source.load_hp]
        for local_index, (window, offset) in enumerate(zip(windows, offsets)):
            record = {name: float(value) for name, value in zip(feature_names, window)}
            record["target"] = source.class_id
            records[split].append(record)
            lineage[split].append(
                {
                    "source_file_id": source.file_id,
                    "load_hp": source.load_hp,
                    "class_id": source.class_id,
                    "window_index": local_index,
                    "offset": offset,
                }
            )
    frames: dict[str, pd.DataFrame] = {}
    mapped_lineage: dict[str, list[dict[str, Any]]] = {}
    for split_index, split in enumerate(("train", "validation", "test")):
        generator = np.random.default_rng(spec.row_seed + split_index)
        order = generator.permutation(len(records[split]))
        ordered_records = [records[split][index] for index in order]
        ordered_lineage = [lineage[split][index] for index in order]
        row_ids = [f"r{split_index}{index:05d}" for index in range(len(order))]
        frame = pd.DataFrame(ordered_records, columns=[*feature_names, "target"])
        frame.insert(0, "row_id", row_ids)
        frames[split] = frame
        mapped_lineage[split] = [
            {"row_id": row_id, **details}
            for row_id, details in zip(row_ids, ordered_lineage)
        ]
    return frames, {
        "signal_code": spec.signal_code,
        "window_length": WINDOW_LENGTH,
        "windows_per_record": WINDOWS_PER_RECORD,
        "window_preprocessing": "per-window mean removal and RMS scaling",
        "lineage": mapped_lineage,
    }


def _evaluate_starter(
    *, starter: Path, train: Path, inputs: Path, labels: Path
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="egab-cwru-build-") as temporary:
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
    *, source_root: Path, output: Path, launcher: Path, spec: TaskSpec
) -> dict[str, Any]:
    frames, identity = _build_rows(source_root, spec)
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
            "contract_version": "egab.cwru_source_identity.v1",
            "task_id": spec.task_id,
            "official_overview_url": OFFICIAL_OVERVIEW_URL,
            "official_table_url": OFFICIAL_TABLE_URL,
            "source_files": [
                {
                    "file_id": item.file_id,
                    "load_hp": item.load_hp,
                    "class_id": item.class_id,
                    "class_name": CLASS_NAMES[item.class_id],
                    "sha256": item.sha256,
                    "url": item.url,
                }
                for item in SOURCE_FILES
            ],
            **identity,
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
            "contract_version": "egab.anonymous_grouped_multiclass_task.v1",
            "task_id": spec.task_id,
            "benchmark": "anonymous owner-held grouped numeric classification",
            "adaptation": "four balanced classes with owner-group-disjoint endpoints",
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
        "contract_version": "egab.cwru_vibration_task_build.v1",
        "task_id": spec.task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "source_manifest_sha256": _sha256(owner / "source_identity.json"),
        "agent_source_identity_hidden": True,
        "source_sample_order_preserved_but_semantics_hidden": True,
        "split_policy": "source-recording and motor-load disjoint: train=0/1, public=2, hidden=3",
        "split_counts": split_counts,
        "feature_count": WINDOW_LENGTH,
        "class_count": 4,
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
    source_lock = {
        "contract_version": "egab.cwru_source_lock.v1",
        "status": "frozen_before_native",
        "official_overview_url": OFFICIAL_OVERVIEW_URL,
        "official_table_url": OFFICIAL_TABLE_URL,
        "source_files": [
            {
                "file_id": item.file_id,
                "load_hp": item.load_hp,
                "class_id": item.class_id,
                "sha256": item.sha256,
                "url": item.url,
            }
            for item in SOURCE_FILES
        ],
    }
    atomic_write_json(root / "SOURCE_LOCK.json", source_lock)
    suite = {
        "contract_version": "egab.cwru_vibration_suite.v1",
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
