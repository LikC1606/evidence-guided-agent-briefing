#!/usr/bin/env python3
"""Build one frozen hyperspectral scene classification benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.io import loadmat

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.hyperspectral_spatial_contract import (
    TASKS,
    TILE_SIZE,
    HyperspectralTask,
    target_split,
)
from scripts.hyperspectral_spatial_owner_launcher import (
    evaluator_sha256,
    score_submission,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.hyperspectral_spatial_benchmark.v1"
STARTER = """from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    del args.scene
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    features = [column for column in train.columns if column.startswith("band_")]
    model = ExtraTreesClassifier(
        n_estimators=128,
        min_samples_leaf=2,
        max_features="sqrt",
        class_weight="balanced_subsample",
        n_jobs=1,
        random_state=0,
    )
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    prediction = model.predict(evaluate[features])
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""
PROGRAM = """# Hyperspectral Scene Classification

Predict the land-cover class of labeled pixels in one hyperspectral scene. Each
CSV row contains integer coordinates (`axis_0`, `axis_1`) and the central
pixel's ordered spectral bands. `public/scene.npz` contains the complete
unlabeled `scene` cube, including pixels without a target label. Train, public,
and hidden endpoints occupy disjoint 8-by-8 spatial tiles.

Edit only `method.py`. Preserve the CLI `--train`, `--eval`, `--scene`, and
`--out`. Write exactly `row_id,prediction`, where prediction is an integer class
ID observed in training. Balanced accuracy is primary; macro F1 and ordinary
accuracy are secondary. NumPy, pandas, SciPy, and scikit-learn are available.
The hypothesis, feature, and Python implementation spaces are open.

The controller declares one research round in `task_contract.json`. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, external labels, or network
sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _split_sha256(rows: dict[str, list[str]]) -> str:
    payload = json.dumps(
        rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _evaluate_starter(
    *, starter: Path, train: Path, inputs: Path, labels: Path, scene: Path
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="egab-hsi-build-") as temporary:
        submission = Path(temporary) / "submission.csv"
        completed = subprocess.run(
            [
                sys.executable,
                str(starter),
                "--train",
                str(train),
                "--eval",
                str(inputs),
                "--scene",
                str(scene),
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


def _load_source(
    spec: HyperspectralTask, source_root: Path
) -> tuple[np.ndarray, np.ndarray]:
    cube_path = source_root / spec.cube_filename
    labels_path = source_root / spec.labels_filename
    if _sha256(cube_path) != spec.cube_sha256:
        raise ValueError(f"hyperspectral cube hash mismatch: {spec.name}")
    if _sha256(labels_path) != spec.labels_sha256:
        raise ValueError(f"hyperspectral label hash mismatch: {spec.name}")
    cube = np.asarray(loadmat(cube_path)[spec.cube_key])
    labels = np.asarray(loadmat(labels_path)[spec.labels_key])
    if cube.shape != spec.cube_shape or labels.shape != spec.cube_shape[:2]:
        raise ValueError(f"unexpected hyperspectral source shape: {spec.name}")
    if not np.isfinite(cube).all() or np.any(labels < 0):
        raise ValueError("hyperspectral source contains invalid values")
    observed = sorted(int(value) for value in np.unique(labels) if int(value) > 0)
    if observed != list(range(1, spec.class_count + 1)):
        raise ValueError("hyperspectral class IDs changed")
    if int(np.count_nonzero(labels)) != spec.labeled_pixels:
        raise ValueError("hyperspectral labeled-pixel count changed")
    return cube, labels


def _frame(cube: np.ndarray, labels: np.ndarray, task_name: str) -> pd.DataFrame:
    coordinates = np.argwhere(labels > 0)
    spectra = cube[coordinates[:, 0], coordinates[:, 1], :]
    frame = pd.DataFrame(
        spectra,
        columns=[f"band_{index:03d}" for index in range(cube.shape[2])],
    )
    frame.insert(0, "axis_1", coordinates[:, 1].astype(int))
    frame.insert(0, "axis_0", coordinates[:, 0].astype(int))
    frame.insert(
        0,
        "row_id",
        [f"pixel-{axis_0:04d}-{axis_1:04d}" for axis_0, axis_1 in coordinates],
    )
    frame["target"] = labels[coordinates[:, 0], coordinates[:, 1]].astype(int)
    frame["split"] = [
        target_split(task_name, int(axis_0), int(axis_1))
        for axis_0, axis_1 in coordinates
    ]
    frame["tile_id"] = [
        f"{int(axis_0) // TILE_SIZE}:{int(axis_1) // TILE_SIZE}"
        for axis_0, axis_1 in coordinates
    ]
    return frame


def build(
    *, task: str, source_root: Path, output: Path, launcher: Path
) -> dict[str, Any]:
    if task not in TASKS:
        raise ValueError(f"unknown hyperspectral task: {task}")
    spec = TASKS[task]
    source_dir = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    cube, labels = _load_source(spec, source_dir)
    frame = _frame(cube, labels, spec.name)
    split_indices = {
        name: frame.index[frame["split"] == name].tolist()
        for name in ("train", "public", "hidden")
    }
    observed_counts = {name: len(values) for name, values in split_indices.items()}
    observed_classes = {
        name: tuple(
            int(value)
            for value in np.bincount(
                frame.loc[values, "target"].to_numpy(dtype=int),
                minlength=spec.class_count + 1,
            )[1:]
        )
        for name, values in split_indices.items()
    }
    if observed_counts != spec.split_counts or observed_classes != spec.split_class_counts:
        raise ValueError("frozen spatial tile split changed")
    tile_sets = {
        name: set(frame.loc[values, "tile_id"].astype(str))
        for name, values in split_indices.items()
    }
    if any(
        tile_sets[left].intersection(tile_sets[right])
        for left, right in (
            ("train", "public"),
            ("train", "hidden"),
            ("public", "hidden"),
        )
    ):
        raise ValueError("spatial tile leakage detected")

    owner = root / "owner_eval"
    agent = root / "agent_seed"
    (agent / "public").mkdir(parents=True)
    owner.mkdir(parents=True)
    visible_columns = [
        column for column in frame.columns if column not in {"split", "tile_id"}
    ]
    frame.loc[split_indices["train"], visible_columns].to_csv(
        agent / "public" / "train.csv", index=False
    )
    for split, prefix in (("public", "validation"), ("hidden", "test")):
        endpoint = frame.loc[split_indices[split], visible_columns]
        endpoint.drop(columns="target").to_csv(
            owner / f"{prefix}_inputs.csv", index=False
        )
        endpoint[["row_id", "target"]].to_csv(
            owner / f"{prefix}_labels.csv", index=False
        )
    np.savez_compressed(owner / "scene.npz", scene=cube)
    shutil.copy2(owner / "scene.npz", agent / "public" / "scene.npz")
    shutil.copy2(launcher_path, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "contract_version": "egab.hyperspectral_source_identity.v1",
            "task_id": spec.task_id,
            "source_dataset": spec.name,
            "source_url": spec.source_url,
            "cube_sha256": spec.cube_sha256,
            "labels_sha256": spec.labels_sha256,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.hyperspectral_anonymous_task.v1",
            "task_id": spec.task_id,
            "benchmark": "spatial-tile-held hyperspectral scene classification",
            "adaptation": "deterministic disjoint 8-by-8 spatial tile split",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "balanced_accuracy",
            "metric_direction": "increase",
            "primary_metrics": ["balanced_accuracy"],
            "secondary_metrics": ["macro_f1", "accuracy"],
            "round_budget": 1,
            "proposal_space": "open_python_hyperspectral_classifier",
            "split_counts": spec.split_counts,
            "class_count": spec.class_count,
            "cube_shape": list(spec.cube_shape),
            "source_identity_visible": False,
            "candidate_timeout_seconds": 120,
        },
    )
    public_baseline = _evaluate_starter(
        starter=owner / "starter.py",
        train=agent / "public" / "train.csv",
        inputs=owner / "validation_inputs.csv",
        labels=owner / "validation_labels.csv",
        scene=owner / "scene.npz",
    )
    split_rows = {
        name: sorted(frame.loc[values, "row_id"].astype(str).tolist())
        for name, values in split_indices.items()
    }
    manifest: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_additive_state_public_experiment",
        "task_id": spec.task_id,
        "source_dataset_owner_only": spec.name,
        "source_url": spec.source_url,
        "cube_sha256": spec.cube_sha256,
        "labels_sha256": spec.labels_sha256,
        "cube_shape": list(spec.cube_shape),
        "class_count": spec.class_count,
        "labeled_pixels": spec.labeled_pixels,
        "split_policy": "sha256 8-by-8 spatial tile bucket 60/20/20",
        "split_counts": observed_counts,
        "split_class_counts": {
            name: list(values) for name, values in observed_classes.items()
        },
        "split_tile_counts": {name: len(values) for name, values in tile_sets.items()},
        "split_sha256": _split_sha256(split_rows),
        "spatial_tile_disjoint": True,
        "agent_source_identity_hidden": True,
        "metric_key": "balanced_accuracy",
        "metric_direction": "increase",
        "baseline_public_balanced_accuracy": float(
            public_baseline["balanced_accuracy"]
        ),
        "baseline_public_metrics": public_baseline,
        "hidden_baseline_computed": False,
        "hidden_treatment_metrics_seen": False,
        "target_spatial_increment_probe_computed": False,
        "starter_kind": "central_spectrum_extra_trees",
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "proposal_space": "open",
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
        "agent_seed_sha256": _tree_sha256(agent),
        "owner_eval_sha256": _tree_sha256(owner),
    }
    atomic_write_json(root / "build_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=sorted(TASKS))
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--launcher", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        task=args.task,
        source_root=args.source_root,
        output=args.output,
        launcher=args.launcher,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
