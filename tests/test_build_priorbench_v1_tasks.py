from __future__ import annotations

import ast
from pathlib import Path

import pandas as pd

from scripts.build_priorbench_v1_tasks import build_pmlb_frames, build_ucr_frames
from scripts.pmlb_gametes_owner_launcher import (
    SUPPORTED_TASK_IDS,
    audit_candidate_source,
    is_supported_task_id,
)


def _ts(rows: list[tuple[list[float], str]]) -> bytes:
    body = "\n".join(
        ",".join(str(value) for value in values) + ":" + label for values, label in rows
    )
    return (
        "@problemName fixture\n"
        "@timestamps false\n"
        "@missing false\n"
        "@univariate true\n"
        "@equalLength true\n"
        f"@seriesLength {len(rows[0][0])}\n"
        "@classLabel true a b\n"
        "@data\n"
        f"{body}\n"
    ).encode("utf-8")


def test_ucr_frames_apply_frozen_public_partition_and_official_hidden() -> None:
    train_rows = [
        ([float(index), float(index + 1)], "ab"[index % 2]) for index in range(6)
    ]
    test_rows = [
        ([float(index + 10), float(index + 11)], "ab"[index % 2]) for index in range(4)
    ]
    train, public, hidden, identity = build_ucr_frames(
        train_content=_ts(train_rows),
        test_content=_ts(test_rows),
        selected={
            "dataset": "Fixture",
            "official_train_partition": {
                "train": [0, 1, 4, 5],
                "public": [2, 3],
            },
        },
    )
    assert list(train.columns) == ["row_id", "f000", "f001", "target"]
    assert len(train) == 4
    assert len(public) == 2
    assert len(hidden) == 4
    assert train["row_id"].str.startswith("tr").all()
    assert public["row_id"].str.startswith("pu").all()
    assert hidden["row_id"].str.startswith("hi").all()
    assert hidden["f000"].tolist() == [10.0, 11.0, 12.0, 13.0]
    assert identity["class_mapping"] == {"a": 0, "b": 1}


def test_pmlb_frames_are_deterministic_seeded_truth_table_draws() -> None:
    truth = pd.DataFrame(
        [
            {"left": left, "right": right, "target": left ^ right}
            for left in (0, 1)
            for right in (0, 1)
        ]
    )
    selected = {
        "task_id": "priorbench-rule-01-v1",
        "split_rows": {"train": 12, "public": 8, "hidden": 10},
        "split_seeds": {"train": 11, "public": 22, "hidden": 33},
    }
    first = build_pmlb_frames(truth_table=truth, selected=selected)
    second = build_pmlb_frames(truth_table=truth, selected=selected)
    for left, right in zip(first[:3], second[:3], strict=True):
        pd.testing.assert_frame_equal(left, right)
    train, public, hidden, identity = first
    assert (len(train), len(public), len(hidden)) == (12, 8, 10)
    assert list(train.columns) == ["row_id", "f000", "f001", "target"]
    assert set(train[["f000", "f001"]].stack().unique()) <= {0, 1}
    assert set(identity["feature_mapping"].values()) == {"left", "right"}


def test_owner_launcher_supports_all_priorbench_ids_and_blocks_source_names() -> None:
    expected = {
        *(f"priorbench-sequence-{index:02d}-v1" for index in range(1, 4)),
        *(f"priorbench-rule-{index:02d}-v1" for index in range(1, 4)),
    }
    assert expected <= SUPPORTED_TASK_IDS
    source = """def main():\n    label = 'ToeSegmentation1'\n    return label\n"""
    assert "forbidden_string:toesegmentation1" in audit_candidate_source(source)


def test_owner_launcher_accepts_only_well_formed_heldout_task_ids() -> None:
    assert is_supported_task_id("egab-v15-sequence-01-v1")
    assert is_supported_task_id("egab-v15q-sequence-06-v1")
    assert is_supported_task_id("egab-v15x-sequence-02-v1")
    assert is_supported_task_id("priorbench-heldout-sequence-01-v1")
    assert is_supported_task_id("priorbench-heldout-rule-99-v1")
    assert is_supported_task_id("priorbench-c0-rule-01-v1")
    assert is_supported_task_id("priorbench-pmlb-loo-01-v1")
    assert is_supported_task_id("priorbench-pmlb-loo-99-v1")
    assert not is_supported_task_id("priorbench-heldout-sequence-1-v1")
    assert not is_supported_task_id("priorbench-pmlb-loo-1-v1")
    assert not is_supported_task_id("priorbench-heldout-other-01-v1")
    assert not is_supported_task_id("../priorbench-heldout-rule-01-v1")


def test_builder_does_not_import_target_metric_code() -> None:
    path = Path(__file__).parents[1] / "scripts" / "build_priorbench_v1_tasks.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert not {name for name in imported if "metric" in name or "score" in name}
    assert "Treat the 100 coordinates" not in path.read_text(encoding="utf-8")
