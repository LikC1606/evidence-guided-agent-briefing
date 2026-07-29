from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.freeze_pmlb_mixed_replication_selection import (
    enumerate_candidates,
    freeze_selection,
    is_eligible,
    parse_feature_types,
    source_family,
)


def _write_dataset(
    root: Path,
    name: str,
    *,
    feature_types: tuple[str, ...] = ("continuous", "categorical", "binary", "ordinal"),
) -> None:
    dataset_root = root / "datasets" / name
    dataset_root.mkdir(parents=True)
    summary = pd.DataFrame(
        [
            {
                "dataset": name,
                "task": "classification",
                "n_classes": 2,
                "n_instances": 500,
                "n_features": len(feature_types),
                "n_binary_features": 1,
                "n_categorical_features": 1,
                "n_continuous_features": 1,
                "endpoint_type": "binary",
                "imbalance": 0.1,
            }
        ]
    )
    summary.to_csv(dataset_root / "summary_stats.tsv", sep="\t", index=False)
    feature_rows = "\n".join(
        f"  - name: source_{index}\n    type: {feature_type}"
        for index, feature_type in enumerate(feature_types)
    )
    (dataset_root / "metadata.yaml").write_text(
        f"dataset: {name}\ntask: classification\nfeatures:\n{feature_rows}\n",
        encoding="utf-8",
    )
    pd.DataFrame(
        {
            **{f"source_{index}": [0, 1] for index in range(len(feature_types))},
            "target": [0, 1],
        }
    ).to_csv(dataset_root / f"{name}.tsv.gz", sep="\t", index=False)


def test_eligibility_excludes_previously_unblinded_dataset() -> None:
    metadata = {
        "task": "classification",
        "n_classes": "2",
        "n_instances": "500",
        "n_features": "10",
        "imbalance": "0.1",
    }
    assert is_eligible("fresh_task", metadata)
    assert not is_eligible("monk1", metadata)
    assert not is_eligible("_deprecated_fresh_task", metadata)


def test_feature_type_parser_preserves_mixed_semantics() -> None:
    metadata = {
        "features": [
            {"name": "continuous_value", "type": "continuous"},
            {"name": "nominal_value", "type": "nominal"},
            {"name": "ordered_value", "type": "ordinal"},
        ]
    }
    assert parse_feature_types(metadata, expected_count=3) == {
        "continuous_value": "continuous",
        "nominal_value": "nominal",
        "ordered_value": "ordinal",
    }
    with pytest.raises(ValueError, match="unsupported"):
        parse_feature_types(
            {"features": [{"name": "text", "type": "free_text"}]},
            expected_count=1,
        )


def test_known_aliases_share_conservative_source_families() -> None:
    assert source_family("mushroom") == source_family("agaricus_lepiota")
    assert source_family("chess") == source_family("kr_vs_kp")
    assert source_family("ring") == source_family("twonorm")
    assert source_family("ionosphere") != source_family("spectf")


def test_enumeration_does_not_open_dataset_tables(tmp_path: Path, monkeypatch) -> None:
    _write_dataset(tmp_path, "fresh_task")
    original = pd.read_csv

    def guarded_read_csv(path, *args, **kwargs):
        if str(path).endswith(".tsv.gz"):
            raise AssertionError("selection opened target values")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(
        "scripts.freeze_pmlb_mixed_replication_selection.pd.read_csv",
        guarded_read_csv,
    )
    rows = enumerate_candidates(tmp_path)
    assert [row["dataset"] for row in rows] == ["fresh_task"]
    assert rows[0]["feature_type_counts"] == {
        "binary": 1,
        "categorical": 1,
        "continuous": 1,
        "ordinal": 1,
    }


def test_freeze_records_no_diagnostics_or_agent_calls(
    tmp_path: Path, monkeypatch
) -> None:
    _write_dataset(tmp_path / "source", "fresh_task")
    monkeypatch.setattr(
        "scripts.freeze_pmlb_mixed_replication_selection._verify_source",
        lambda source: "fixture-commit",
    )

    report = freeze_selection(
        source_root=tmp_path / "source", output=tmp_path / "selection"
    )

    assert report["task_count"] == 1
    assert report["source_family_count"] == 1
    assert report["dataset_tables_opened_for_selection"] is False
    assert report["structural_diagnostics_computed"] is False
    assert report["target_states_seen"] is False
    assert report["agent_calls_seen"] is False
    persisted = json.loads(
        (tmp_path / "selection" / "PMLB_MIXED_SELECTION.json").read_text()
    )
    assert persisted == report
