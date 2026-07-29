from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from scripts.freeze_pmlb_mixed_prospective_selection import (
    canonical_source_family,
    enumerate_fresh_candidates,
    freeze_selection,
    is_eligible,
)


def _write_dataset(root: Path, name: str) -> None:
    dataset = root / "datasets" / name
    dataset.mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "task": "classification",
                "n_classes": 2,
                "n_instances": 200,
                "n_features": 4,
                "imbalance": 0.1,
            }
        ]
    ).to_csv(dataset / "summary_stats.tsv", sep="\t", index=False)
    (dataset / "metadata.yaml").write_text(
        "features:\n"
        "  - {name: a, type: continuous}\n"
        "  - {name: b, type: continuous}\n"
        "  - {name: c, type: categorical}\n"
        "  - {name: d, type: binary}\n",
        encoding="utf-8",
    )
    (dataset / f"{name}.tsv.gz").write_bytes(b"not-opened")


def test_related_datasets_share_conservative_source_families() -> None:
    assert canonical_source_family("spect") == canonical_source_family("spectf")
    assert canonical_source_family("heart_disease_hungarian") == (
        canonical_source_family("heart_disease_cleveland")
    )
    assert canonical_source_family("Hill_Valley_with_noise") == (
        canonical_source_family("Hill_Valley_without_noise")
    )


def test_expanded_eligibility_is_fixed_and_excludes_seen_datasets() -> None:
    summary = {
        "task": "classification",
        "n_classes": "2",
        "n_instances": "150",
        "n_features": "100",
        "imbalance": "0.4",
    }
    assert is_eligible("fresh", summary, excluded_datasets=set())
    assert not is_eligible("fresh", summary, excluded_datasets={"fresh"})


def test_enumeration_uses_metadata_without_opening_target_table(
    tmp_path: Path, monkeypatch
) -> None:
    _write_dataset(tmp_path, "fresh")
    reference = {"tasks": [{"dataset": "seen"}]}
    original = pd.read_csv

    def guarded(path, *args, **kwargs):
        if str(path).endswith(".tsv.gz"):
            raise AssertionError("target values were opened")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(
        "scripts.freeze_pmlb_mixed_prospective_selection.pd.read_csv", guarded
    )
    rows = enumerate_fresh_candidates(
        tmp_path, reference_selection=reference
    )

    assert [row["dataset"] for row in rows] == ["fresh"]
    assert rows[0]["feature_type_counts"] == {
        "binary": 1,
        "categorical": 1,
        "continuous": 2,
    }


def test_freeze_partitions_whole_source_families_before_diagnostics(
    tmp_path: Path, monkeypatch
) -> None:
    source = tmp_path / "source"
    for name in (
        "heart_disease_hungarian",
        "heart_disease_va_long_beach",
        "hepatitis",
        "spect",
    ):
        _write_dataset(source, name)
    reference_path = tmp_path / "reference.json"
    reference_path.write_text(
        json.dumps(
            {
                "status": "metadata_only_selection_frozen_before_structural_diagnostics",
                "source_commit": "fixture-commit",
                "tasks": [
                    {
                        "dataset": "heart_disease_cleveland",
                        "source_family": "old-heart",
                    },
                    {"dataset": "spectf", "source_family": "old-spect"},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "scripts.freeze_pmlb_mixed_prospective_selection._source_commit",
        lambda source_root: "fixture-commit",
    )
    monkeypatch.setattr(
        "scripts.freeze_pmlb_mixed_prospective_selection.EXPECTED_DATASETS",
        frozenset(
            {
                "heart_disease_hungarian",
                "heart_disease_va_long_beach",
                "hepatitis",
                "spect",
            }
        ),
    )

    report = freeze_selection(
        source_root=source,
        reference_selection_path=reference_path,
        output=tmp_path / "frozen",
    )

    heart = [
        row for row in report["tasks"] if row["dataset"].startswith("heart_")
    ]
    assert len({row["phase"] for row in heart}) == 1
    assert all(row["excluded_reference_sources"] for row in heart)
    assert report["pilot_task_count"] == 4
    assert report["confirmatory_task_count"] == 0
    assert report["dataset_tables_opened_for_selection"] is False
    assert report["target_structural_states_seen"] is False
