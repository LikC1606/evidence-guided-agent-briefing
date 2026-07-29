#!/usr/bin/env python3
"""Build one frozen few-shot Ising phase-classification pilot package."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "ising-l60-phase-v1"
TRIANGULAR_TASK_ID = "ising-l60-triangular-phase-v1"
TRIANGULAR_CRITICAL_TASK_ID = "ising-l60-triangular-critical4-fewshot4-v1"
SELECTION_NAMESPACE = "egab-ising-l60-native-screen-20260729"
SOURCE_COMMIT = "2ba5d43a0bb198e6ff582e7ab57b7d332a4c0e0c"
TRAIN_PER_CLASS = 8
PUBLIC_TEST_ROWS = 2050
NATIVE_CEILING_THRESHOLD = 0.99
MINIMUM_NATIVE_IMPROVEMENT = 0.002


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "target"], errors="ignore")


def _read(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    for column in frame.columns:
        if column.startswith("f"):
            frame[column] = frame[column].astype("int8", copy=False)
    return frame


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = _read(args.train)
    evaluate = _read(args.eval)
    model = ExtraTreesClassifier(
        n_estimators=256,
        max_features="sqrt",
        class_weight="balanced",
        random_state=0,
        n_jobs=1,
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


def _program(
    lattice_size: int, train_rows: int, test_geometry: str, critical_blocks: int
) -> str:
    endpoint = (
        "square-lattice"
        if test_geometry == "square"
        else "triangular-lattice out-of-distribution"
    )
    endpoint_scope = (
        " The endpoints are restricted to the frozen near-boundary temperature window."
        if critical_blocks
        else ""
    )
    return f"""# Few-Shot Lattice Phase Classification

Predict a binary phase label from {train_rows} labeled snapshots of a
{lattice_size} by {lattice_size} square lattice. Each row is flattened in
row-major order and each lattice site has value -1 or +1. The public and hidden
endpoints are disjoint official {endpoint} snapshots from the same benchmark.
{endpoint_scope}

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is finite and higher means class 1.
ROC-AUC is primary and average precision is secondary. The scientific
hypothesis and Python implementation spaces are open; scikit-learn, NumPy,
pandas, and SciPy are available. Each evaluation must finish within 180 seconds.

Hidden evaluation is owner-only and never becomes agent feedback. Do not
inspect sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _file_manifest(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]


def _selection_key(kind: str, index: int) -> str:
    return hashlib.sha256(
        f"{SELECTION_NAMESPACE}|{kind}|{index}".encode("ascii")
    ).hexdigest()


def select_train_indices(labels: list[int], per_class: int) -> list[int]:
    if per_class < 1:
        raise ValueError("per-class training count must be positive")
    classes = sorted(set(labels))
    if classes != [0, 1]:
        raise ValueError("Ising phase labels must be binary 0/1")
    selected: list[int] = []
    for label in classes:
        candidates = [index for index, value in enumerate(labels) if value == label]
        if len(candidates) < per_class:
            raise ValueError(f"not enough training rows for class {label}")
        selected.extend(
            sorted(candidates, key=lambda index: _selection_key("train", index))[
                :per_class
            ]
        )
    return sorted(selected)


def select_public_indices(
    labels: list[int], public_rows: int, candidate_indices: Iterable[int] | None = None
) -> set[int]:
    candidates_all = (
        list(range(len(labels)))
        if candidate_indices is None
        else sorted({int(index) for index in candidate_indices})
    )
    if not candidates_all or candidates_all[0] < 0 or candidates_all[-1] >= len(labels):
        raise ValueError("public split candidate indices are invalid")
    if not 2 <= public_rows <= len(candidates_all) - 2:
        raise ValueError("public split must leave at least two hidden rows")
    classes = sorted({labels[index] for index in candidates_all})
    if classes != [0, 1]:
        raise ValueError("Ising test labels must be binary 0/1")
    counts = {
        label: sum(labels[index] == label for index in candidates_all)
        for label in classes
    }
    raw = {
        label: counts[label] * public_rows / len(candidates_all) for label in classes
    }
    quotas = {label: int(raw[label]) for label in classes}
    remaining = public_rows - sum(quotas.values())
    order = sorted(classes, key=lambda label: (-(raw[label] - quotas[label]), label))
    for label in order[:remaining]:
        quotas[label] += 1
    selected: set[int] = set()
    for label in classes:
        candidates = [index for index in candidates_all if labels[index] == label]
        chosen = sorted(
            candidates, key=lambda index: _selection_key("official-test", index)
        )[: quotas[label]]
        selected.update(chosen)
    if len(selected) != public_rows:
        raise RuntimeError("public split selection count changed")
    return selected


def critical_test_indices(
    labels: list[int], *, blocks_per_side: int, block_rows: int = 250
) -> set[int]:
    if blocks_per_side < 1 or block_rows < 1:
        raise ValueError("critical-window dimensions must be positive")
    if sorted(set(labels)) != [0, 1]:
        raise ValueError("critical-window labels must be binary")
    last_zero = max(index for index, value in enumerate(labels) if value == 0)
    first_one = min(index for index, value in enumerate(labels) if value == 1)
    zero_block = last_zero // block_rows
    one_block = first_one // block_rows
    zero_blocks = set(range(zero_block - blocks_per_side + 1, zero_block + 1))
    one_blocks = set(range(one_block, one_block + blocks_per_side))
    selected = {
        index
        for index, label in enumerate(labels)
        if index // block_rows in (zero_blocks if label == 0 else one_blocks)
    }
    if not selected or {labels[index] for index in selected} != {0, 1}:
        raise ValueError("critical window does not contain both classes")
    return selected


def _read_labels(archive: zipfile.ZipFile, member: str) -> list[int]:
    with archive.open(member) as raw:
        labels = [int(line.strip()) for line in raw if line.strip()]
    if not labels:
        raise ValueError(f"empty label member: {member}")
    return labels


def _feature_names(lattice_size: int) -> list[str]:
    return [f"f{index:04d}" for index in range(lattice_size * lattice_size)]


def _values(line: bytes, feature_count: int) -> list[int]:
    values = [int(value) for value in line.split()]
    if len(values) != feature_count:
        raise ValueError(
            f"lattice row has {len(values)} values, expected {feature_count}"
        )
    observed = set(values)
    if observed <= {0, 1}:
        return [2 * value - 1 for value in values]
    if observed <= {-1, 1}:
        return values
    raise ValueError("lattice row is neither 0/1 nor -1/+1 encoded")


def _write_train(
    archive: zipfile.ZipFile,
    *,
    member: str,
    labels: list[int],
    selected: list[int],
    lattice_size: int,
    destination: Path,
) -> None:
    wanted = set(selected)
    found: set[int] = set()
    with archive.open(member) as raw, destination.open(
        "w", encoding="utf-8", newline=""
    ) as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["row_id", *_feature_names(lattice_size), "target"])
        for index, line in enumerate(raw):
            if index not in wanted:
                continue
            writer.writerow(
                [f"tr{index:06d}", *_values(line, lattice_size**2), labels[index]]
            )
            found.add(index)
    if found != wanted:
        raise ValueError("selected training rows are missing from the archive")


def _open_split_writers(
    owner: Path, lattice_size: int
) -> tuple[dict[str, csv.writer], list[Any]]:
    handles: list[Any] = []
    writers: dict[str, csv.writer] = {}
    features = _feature_names(lattice_size)
    for split in ("validation", "test"):
        inputs = (owner / f"{split}_inputs.csv").open(
            "w", encoding="utf-8", newline=""
        )
        labels = (owner / f"{split}_labels.csv").open(
            "w", encoding="utf-8", newline=""
        )
        handles.extend([inputs, labels])
        writers[f"{split}_inputs"] = csv.writer(inputs, lineterminator="\n")
        writers[f"{split}_labels"] = csv.writer(labels, lineterminator="\n")
        writers[f"{split}_inputs"].writerow(["row_id", *features])
        writers[f"{split}_labels"].writerow(["row_id", "target"])
    return writers, handles


def _write_test_splits(
    archive: zipfile.ZipFile,
    *,
    member: str,
    labels: list[int],
    public_indices: set[int],
    lattice_size: int,
    owner: Path,
    eligible_indices: set[int] | None = None,
) -> dict[str, int]:
    writers, handles = _open_split_writers(owner, lattice_size)
    counts = {"public": 0, "hidden": 0}
    try:
        with archive.open(member) as raw:
            for index, line in enumerate(raw):
                if index >= len(labels):
                    raise ValueError("test feature rows exceed test labels")
                if eligible_indices is not None and index not in eligible_indices:
                    continue
                is_public = index in public_indices
                prefix = "validation" if is_public else "test"
                row_id = f"{'pu' if is_public else 'hi'}{index:06d}"
                writers[f"{prefix}_inputs"].writerow(
                    [row_id, *_values(line, lattice_size**2)]
                )
                writers[f"{prefix}_labels"].writerow([row_id, labels[index]])
                counts["public" if is_public else "hidden"] += 1
    finally:
        for handle in handles:
            handle.close()
    expected_rows = len(labels) if eligible_indices is None else len(eligible_indices)
    if sum(counts.values()) != expected_rows:
        raise ValueError("test feature and label row counts differ")
    return counts


def _run_public_baseline(
    *, task_root: Path, task_id: str, launcher: Path, python: Path
) -> dict[str, Any]:
    output = task_root / "baseline_public_evaluation"
    completed = subprocess.run(
        [
            str(python),
            str(launcher),
            "--task-id",
            task_id,
            "--phase",
            "smoke",
            "--experiment-root",
            "ising-l60-native-screen-baseline",
            "--owner-evaluator-root",
            str(task_root / "owner_eval"),
            "--workspace",
            str(task_root / "agent_seed"),
            "--output-dir",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"Ising starter evaluation failed: {completed.stderr[-1000:]}")
    metrics = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
    if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
        raise ValueError("Ising starter produced an invalid public submission")
    return metrics


def prepare(
    *,
    source_zip: Path,
    launcher: Path,
    output: Path,
    python: Path = Path(sys.executable),
    lattice_size: int = 60,
    train_per_class: int = TRAIN_PER_CLASS,
    public_rows: int = PUBLIC_TEST_ROWS,
    test_geometry: str = "square",
    critical_blocks: int = 0,
) -> dict[str, Any]:
    source = source_zip.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not source.is_file() or not launcher_path.is_file():
        raise FileNotFoundError("source zip or owner launcher is missing")
    if test_geometry not in {"square", "triangular"}:
        raise ValueError("test geometry must be square or triangular")
    if critical_blocks == 0:
        task_id = TASK_ID if test_geometry == "square" else TRIANGULAR_TASK_ID
    elif (
        test_geometry == "triangular"
        and critical_blocks == 4
        and train_per_class == 4
        and public_rows == 350
    ):
        task_id = TRIANGULAR_CRITICAL_TASK_ID
    else:
        raise ValueError("unsupported non-frozen Ising pilot design")
    task_root = destination / task_id
    owner = task_root / "owner_eval"
    agent = task_root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    prefix = f"to_upload/L_{lattice_size}"
    members = {
        "train_x": f"{prefix}/Xtrain.txt",
        "train_y": f"{prefix}/ytrain.txt",
        "test_x": f"{prefix}/{'Xtest.txt' if test_geometry == 'square' else 'TRIANGXtest.txt'}",
        "test_y": f"{prefix}/{'ytest.txt' if test_geometry == 'square' else 'TRIANGytest.txt'}",
    }
    with zipfile.ZipFile(source) as archive:
        missing = set(members.values()) - set(archive.namelist())
        if missing:
            raise FileNotFoundError("missing archive members: " + ", ".join(sorted(missing)))
        train_labels = _read_labels(archive, members["train_y"])
        test_labels = _read_labels(archive, members["test_y"])
        train_indices = select_train_indices(train_labels, train_per_class)
        eligible_indices = (
            critical_test_indices(test_labels, blocks_per_side=critical_blocks)
            if critical_blocks
            else set(range(len(test_labels)))
        )
        public_indices = select_public_indices(
            test_labels, public_rows, eligible_indices
        )
        selection = {
            "contract_version": "egab.ising_symmetry_selection.v1",
            "status": "frozen_by_deterministic_rule_before_agent_calls",
            "task_id": task_id,
            "namespace": SELECTION_NAMESPACE,
            "lattice_size": lattice_size,
            "train_geometry": "square",
            "test_geometry": test_geometry,
            "critical_blocks_per_side": critical_blocks,
            "eligible_test_rows": len(eligible_indices),
            "train_per_class": train_per_class,
            "train_indices": train_indices,
            "public_test_indices_sha256": hashlib.sha256(
                ",".join(map(str, sorted(public_indices))).encode("ascii")
            ).hexdigest(),
            "public_rows": len(public_indices),
            "hidden_rows": len(eligible_indices) - len(public_indices),
            "target_agent_calls_seen": False,
            "treatment_outcomes_seen": False,
        }
        atomic_write_json(destination / "ISING_SELECTION.json", selection)
        _write_train(
            archive,
            member=members["train_x"],
            labels=train_labels,
            selected=train_indices,
            lattice_size=lattice_size,
            destination=public / "train.csv",
        )
        split_counts = _write_test_splits(
            archive,
            member=members["test_x"],
            labels=test_labels,
            public_indices=public_indices,
            lattice_size=lattice_size,
            owner=owner,
            eligible_indices=eligible_indices,
        )
        member_identity = {
            key: {
                "path": value,
                "crc32": f"{archive.getinfo(value).CRC:08x}",
                "bytes": archive.getinfo(value).file_size,
            }
            for key, value in members.items()
        }

    shutil.copy2(launcher_path, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(
        _program(lattice_size, train_per_class * 2, test_geometry, critical_blocks),
        encoding="utf-8",
        newline="\n",
    )
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.ising_symmetry_task.v1",
            "task_id": task_id,
            "benchmark": "few-shot owner-held lattice phase classification",
            "family": "flattened_binary_lattice",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 1,
            "proposal_space": "open_python_binary_classifier",
            "evaluation_timeout_seconds": 180,
            "split_counts": {
                "train": train_per_class * 2,
                **split_counts,
            },
            "lattice_shape": [lattice_size, lattice_size],
            "train_geometry": "square",
            "test_geometry": test_geometry,
            "critical_blocks_per_side": critical_blocks,
            "site_values": [-1, 1],
            "hidden_metric_agent_visible": False,
        },
    )
    atomic_write_json(
        owner / "source_identity.json",
        {
            "repository": "https://github.com/carrasqu/data_nature_phy_paper",
            "commit": SOURCE_COMMIT,
            "source_zip_sha256": _sha256(source),
            "members": member_identity,
            "agent_visible_site_normalization": "official_0_1_to_minus1_plus1",
            "selection_sha256": _sha256(destination / "ISING_SELECTION.json"),
            "source_identity_agent_visible": False,
        },
    )
    baseline = _run_public_baseline(
        task_root=task_root,
        task_id=task_id,
        launcher=owner / "launcher.py",
        python=python.expanduser().resolve(),
    )
    build = {
        "contract_version": "egab.ising_symmetry_build.v1",
        "status": "native_screen_ready",
        "task_id": task_id,
        "source_commit": SOURCE_COMMIT,
        "source_zip_sha256": _sha256(source),
        "selection_sha256": _sha256(destination / "ISING_SELECTION.json"),
        "evaluator_sha256": evaluator_sha256(owner),
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_metric": {"public": baseline["roc_auc"], "hidden": None},
        "baseline_public_metrics_sha256": _sha256(
            task_root / "baseline_public_evaluation" / "metrics.json"
        ),
        "minimum_native_improvement": MINIMUM_NATIVE_IMPROVEMENT,
        "native_ceiling_threshold": NATIVE_CEILING_THRESHOLD,
        "split_counts": {"train": train_per_class * 2, **split_counts},
        "train_geometry": "square",
        "test_geometry": test_geometry,
        "critical_blocks_per_side": critical_blocks,
        "agent_seed_manifest": _file_manifest(agent),
        "owner_manifest": _file_manifest(owner),
        "hidden_evaluation_used": False,
        "target_agent_calls_seen": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(task_root / "build_manifest.json", build)
    atomic_write_json(
        destination / "ISING_PREPARATION.json",
        {
            "contract_version": "egab.ising_symmetry_preparation.v1",
            "status": "prepared_for_native_only_screen",
            "task_id": task_id,
            "task_build_sha256": _sha256(task_root / "build_manifest.json"),
            "baseline_public_roc_auc": baseline["roc_auc"],
            "hidden_evaluation_used": False,
            "target_agent_calls_seen": False,
            "treatment_outcomes_seen": False,
        },
    )
    return build


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-zip", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument(
        "--test-geometry", choices=["square", "triangular"], default="square"
    )
    parser.add_argument("--train-per-class", type=int, default=TRAIN_PER_CLASS)
    parser.add_argument("--public-rows", type=int, default=PUBLIC_TEST_ROWS)
    parser.add_argument("--critical-blocks", type=int, default=0)
    args = parser.parse_args(argv)
    report = prepare(
        source_zip=args.source_zip,
        launcher=args.launcher,
        output=args.output,
        python=args.python,
        test_geometry=args.test_geometry,
        train_per_class=args.train_per_class,
        public_rows=args.public_rows,
        critical_blocks=args.critical_blocks,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
