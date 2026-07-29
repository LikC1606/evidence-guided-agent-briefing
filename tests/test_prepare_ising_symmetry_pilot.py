from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

from scripts.pmlb_gametes_owner_launcher import evaluator_sha256, is_supported_task_id
from scripts.prepare_ising_symmetry_pilot import (
    TASK_ID,
    critical_test_indices,
    prepare,
)


def _write_fixture(path: Path) -> None:
    size = 4
    feature_count = size * size

    def rows(count: int) -> str:
        values = []
        for index in range(count):
            bit = 1 if index % 3 else 0
            row = [bit if feature % 2 else 1 - bit for feature in range(feature_count)]
            values.append(" ".join(map(str, row)))
        return "\n".join(values) + "\n"

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        prefix = "to_upload/L_4"
        archive.writestr(f"{prefix}/Xtrain.txt", rows(12))
        archive.writestr(f"{prefix}/ytrain.txt", "0\n" * 6 + "1\n" * 6)
        archive.writestr(f"{prefix}/Xtest.txt", rows(10))
        archive.writestr(f"{prefix}/ytest.txt", "0\n1\n" * 5)


def test_ising_builder_freezes_disjoint_owner_split_and_runnable_starter(
    tmp_path: Path,
) -> None:
    source = tmp_path / "ising.zip"
    _write_fixture(source)
    output = tmp_path / "prepared"
    root = Path(__file__).parents[1]
    report = prepare(
        source_zip=source,
        launcher=root / "scripts" / "pmlb_gametes_owner_launcher.py",
        output=output,
        python=Path(sys.executable),
        lattice_size=4,
        train_per_class=2,
        public_rows=4,
    )

    task = output / TASK_ID
    train = pd.read_csv(task / "agent_seed" / "public" / "train.csv")
    public_labels = pd.read_csv(task / "owner_eval" / "validation_labels.csv")
    hidden_labels = pd.read_csv(task / "owner_eval" / "test_labels.csv")
    assert train.groupby("target").size().to_dict() == {0: 2, 1: 2}
    assert set(train.filter(regex=r"^f").stack().unique()) <= {-1, 1}
    assert len(public_labels) == 4
    assert len(hidden_labels) == 6
    assert set(public_labels["row_id"]).isdisjoint(hidden_labels["row_id"])
    assert set(public_labels["target"]) == {0, 1}
    assert set(hidden_labels["target"]) == {0, 1}
    assert not (task / "agent_seed" / "source_identity.json").exists()
    assert report["hidden_evaluation_used"] is False
    assert report["evaluator_sha256"] == evaluator_sha256(task / "owner_eval")
    assert report["baseline_metric"]["public"] == 0.5
    assert report["baseline_metric"]["hidden"] is None

    preparation = json.loads(
        (output / "ISING_PREPARATION.json").read_text(encoding="utf-8")
    )
    assert preparation["target_agent_calls_seen"] is False
    assert preparation["treatment_outcomes_seen"] is False


def test_ising_owner_task_id_is_explicitly_supported() -> None:
    assert is_supported_task_id(TASK_ID)
    assert not is_supported_task_id("ising-l40-phase-v1")


def test_critical_window_keeps_both_halves_of_boundary_block() -> None:
    labels = [0] * 25 + [1] * 25
    selected = critical_test_indices(labels, blocks_per_side=2, block_rows=10)
    assert selected == set(range(10, 40))
