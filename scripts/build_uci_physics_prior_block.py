#!/usr/bin/env python3
"""Build the frozen, pre-treatment UCI physical-regression task block."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.uci_physics_owner_launcher import evaluator_sha256


CONTRACT_VERSION = "egab.uci_physics_prior_block_build.v1"
SPLIT_NAMESPACE = "egab-uci-physics-prior-block-v1-20260730"


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_name: str
    source_sha256: str
    source_url: str
    expected_shape: tuple[int, int]
    target_name: str
    group_columns: tuple[int, ...]
    loader: Callable[[Path], pd.DataFrame]


def _load_yacht(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, sep=r"\s+", header=None)


def _load_concrete(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def _load_energy(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    return frame[[*frame.columns[:8], "Y1"]]


TASKS = (
    TaskSpec(
        task_id="uci-yacht-hydrodynamics-v1",
        source_name="yacht_hydrodynamics/yacht_hydrodynamics.data",
        source_sha256="00dfecc0fc01ddd4c90b558a3ac11b246df8ebcfea130724223475a9a67f0ea1",
        source_url="https://archive.ics.uci.edu/static/public/243/yacht+hydrodynamics.zip",
        expected_shape=(308, 7),
        target_name="residuary_resistance",
        group_columns=(0, 1, 2, 3, 4),
        loader=_load_yacht,
    ),
    TaskSpec(
        task_id="uci-concrete-strength-v1",
        source_name="uci_concrete_data.csv",
        source_sha256="8d4b15b6fc68cd932d745cbd663d5ceae66dd54422e99c1e4865f2936ab7e2af",
        source_url="https://archive.ics.uci.edu/static/public/165/data.csv",
        expected_shape=(1030, 9),
        target_name="compressive_strength",
        group_columns=(0, 1, 2, 3, 4, 5, 6, 7),
        loader=_load_concrete,
    ),
    TaskSpec(
        task_id="uci-energy-efficiency-v1",
        source_name="uci_energy_data.csv",
        source_sha256="db44dbe453acd464b5cf65be2fb01a28aa9c5b2630300e65fbe28cde35f5d96f",
        source_url="https://archive.ics.uci.edu/static/public/242/data.csv",
        expected_shape=(768, 9),
        target_name="heating_load",
        group_columns=(0, 1, 2, 3, 4),
        loader=_load_energy,
    ),
)


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor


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
    model = ExtraTreesRegressor(
        n_estimators=128,
        min_samples_leaf=2,
        max_features=1.0,
        random_state=0,
        n_jobs=1,
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=float))
    prediction = model.predict(_features(evaluate))
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = '''# Anonymous Physical Regression

Predict one continuous response from anonymous real-valued scientific features.
Training targets are visible; public, screening, and hidden endpoint labels are
controller-owned. Feature semantics are deliberately absent from this shared
task surface so memorized benchmark identity cannot substitute for the frozen
source-derived task-start prior.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`, and write
exactly `row_id,prediction`. Normalized RMSE is primary and lower is better.
The hypothesis and implementation spaces are open; scikit-learn, NumPy, pandas,
and SciPy are available. Each evaluation must finish within 90 seconds.

Do not inspect sibling runs, historical results, owner files, or network sources.
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _group_key(values: tuple[float, ...]) -> str:
    normalized = json.dumps([float(value) for value in values], separators=(",", ":"))
    return hashlib.sha256(normalized.encode("ascii")).hexdigest()


def _split_rows(spec: TaskSpec, features: np.ndarray) -> dict[str, np.ndarray]:
    groups: dict[str, list[int]] = {}
    for row_index, row in enumerate(features):
        key = _group_key(tuple(float(row[index]) for index in spec.group_columns))
        groups.setdefault(key, []).append(row_index)
    ordered = sorted(
        groups,
        key=lambda key: hashlib.sha256(
            f"{SPLIT_NAMESPACE}|{spec.task_id}|{key}".encode("ascii")
        ).hexdigest(),
    )
    if len(ordered) < 8:
        raise ValueError(f"too few independent groups for {spec.task_id}")
    train_count = len(ordered) // 2
    remaining = len(ordered) - train_count
    public_count = remaining // 3 + (1 if remaining % 3 > 0 else 0)
    screen_count = remaining // 3 + (1 if remaining % 3 > 1 else 0)
    assignments = {
        "train": ordered[:train_count],
        "public": ordered[train_count : train_count + public_count],
        "screen": ordered[
            train_count + public_count : train_count + public_count + screen_count
        ],
        "hidden": ordered[train_count + public_count + screen_count :],
    }
    return {
        name: np.asarray(
            sorted(index for key in keys for index in groups[key]), dtype=int
        )
        for name, keys in assignments.items()
    }


def _metrics(
    train_features: np.ndarray,
    train_target: np.ndarray,
    eval_features: np.ndarray,
    eval_target: np.ndarray,
) -> dict[str, float]:
    model = ExtraTreesRegressor(
        n_estimators=128,
        min_samples_leaf=2,
        max_features=1.0,
        random_state=0,
        n_jobs=1,
    )
    model.fit(train_features, train_target)
    prediction = model.predict(eval_features)
    scale = float(np.std(train_target, ddof=0))
    rmse = float(mean_squared_error(eval_target, prediction) ** 0.5)
    mae = float(mean_absolute_error(eval_target, prediction))
    return {
        "nrmse": rmse / scale,
        "normalized_mae": mae / scale,
        "rmse": rmse,
        "mae": mae,
        "r2": float(r2_score(eval_target, prediction)),
    }


def _build_task(
    *, spec: TaskSpec, source_root: Path, output: Path, launcher: Path
) -> dict[str, Any]:
    source = source_root / spec.source_name
    if _sha256(source) != spec.source_sha256:
        raise ValueError(f"source identity mismatch: {spec.task_id}")
    raw = spec.loader(source)
    if raw.shape != spec.expected_shape:
        raise ValueError(f"source shape mismatch: {spec.task_id}")
    values = raw.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"non-finite source value: {spec.task_id}")
    features = values[:, :-1]
    target = values[:, -1]
    splits = _split_rows(spec, features)
    task_root = output / spec.task_id
    owner = task_root / "owner_eval"
    agent = task_root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    columns = [f"x{index:03d}" for index in range(features.shape[1])]

    def frame(indices: np.ndarray, *, include_target: bool) -> pd.DataFrame:
        result = pd.DataFrame(features[indices], columns=columns)
        result.insert(0, "row_id", indices)
        if include_target:
            result["target"] = target[indices]
        return result

    frame(splits["train"], include_target=True).to_csv(
        public / "train.csv", index=False
    )
    for phase in ("public", "screen", "hidden"):
        frame(splits[phase], include_target=False).to_csv(
            owner / f"{phase}_inputs.csv", index=False
        )
        pd.DataFrame(
            {"row_id": splits[phase], "target": target[splits[phase]]}
        ).to_csv(owner / f"{phase}_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    training_scale = float(np.std(target[splits["train"]], ddof=0))
    metric_contract = {
        "contract_version": "egab.uci_physics_metric.v1",
        "task_id": spec.task_id,
        "metric_key": "nrmse",
        "metric_direction": "decrease",
        "training_target_std": training_scale,
    }
    (owner / "metric_contract.json").write_text(
        json.dumps(metric_contract, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    task_contract = {
        "contract_version": "egab.uci_physics_task.v1",
        "task_id": spec.task_id,
        "benchmark": "anonymous UCI physical regression",
        "allowed_edit_surface": ["method.py"],
        "metric_key": "nrmse",
        "metric_direction": "decrease",
        "round_budget": 2,
        "evaluation_timeout_seconds": 90,
        "proposal_space": "open_python_regressor",
        "feature_count": features.shape[1],
        "prior_timing": "task_start_round_1_only",
    }
    (agent / "task_contract.json").write_text(
        json.dumps(task_contract, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    baseline = {
        phase: _metrics(
            features[splits["train"]],
            target[splits["train"]],
            features[splits[phase]],
            target[splits[phase]],
        )
        for phase in ("public", "screen")
    }
    manifest = {
        "contract_version": "egab.uci_physics_task_build.v1",
        "status": "frozen_before_agent_or_treatment_calls",
        "task_id": spec.task_id,
        "source_name": spec.source_name,
        "source_url": spec.source_url,
        "source_sha256": spec.source_sha256,
        "source_shape": list(spec.expected_shape),
        "target_name_owner_only": spec.target_name,
        "split_namespace": SPLIT_NAMESPACE,
        "split_counts": {name: len(indices) for name, indices in splits.items()},
        "split_row_sha256": {
            name: hashlib.sha256(indices.tobytes()).hexdigest()
            for name, indices in splits.items()
        },
        "baseline_metrics": baseline,
        "minimum_native_nrmse_improvement": 0.03,
        "native_screen_saturation_nrmse": 0.10,
        "hidden_metrics_computed": False,
        "target_agent_calls_seen": False,
        "treatment_outcomes_seen": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
    }
    (task_root / "BUILD_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def build(*, source_root: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    tasks = [
        _build_task(spec=spec, source_root=source, output=root, launcher=launcher)
        for spec in TASKS
    ]
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "frozen_before_agent_or_treatment_calls",
        "task_count": len(tasks),
        "task_ids": [row["task_id"] for row in tasks],
        "tasks": tasks,
        "headroom_gate": {
            "screen_arm": "NATIVE",
            "framework": "autoresearch",
            "rounds": 1,
            "minimum_public_nrmse_improvement": 0.03,
            "minimum_screen_nrmse_improvement": 0.03,
            "screen_saturation_nrmse": 0.10,
            "minimum_admitted_tasks": 2,
            "replacement_allowed": False,
        },
        "hidden_metrics_computed": False,
        "target_agent_calls_seen": False,
        "treatment_outcomes_seen": False,
    }
    (root / "BLOCK_MANIFEST.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(
        source_root=args.source_root, output=args.output, launcher=args.launcher
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
