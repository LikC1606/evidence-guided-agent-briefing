from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.freeze_pmlb_mixed_replication_selection import CONTRACT_VERSION
from scripts.run_pmlb_mixed_structural_diagnostics import (
    run_diagnostics,
    validate_frozen_selection,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source"
    dataset_root = source / "datasets" / "fresh"
    dataset_root.mkdir(parents=True)
    data = dataset_root / "fresh.tsv.gz"
    pd.DataFrame(
        {
            "a": list(range(160)),
            "b": [index % 2 for index in range(160)],
            "target": [index % 2 for index in range(160)],
        }
    ).to_csv(data, sep="\t", index=False)
    selection = {
        "contract_version": CONTRACT_VERSION,
        "status": "metadata_only_selection_frozen_before_structural_diagnostics",
        "source_commit": "fixture-commit",
        "task_count": 1,
        "source_family_count": 1,
        "tasks": [
            {
                "task_id": "task-1",
                "dataset": "fresh",
                "source_family": "family-1",
                "dataset_file_sha256": _sha256(data),
                "feature_types": {"a": "continuous", "b": "binary"},
                "feature_type_counts": {"continuous": 1, "binary": 1},
            }
        ],
        "dataset_tables_opened_for_selection": False,
        "structural_diagnostics_computed": False,
        "target_states_seen": False,
        "agent_calls_seen": False,
        "treatment_outcomes_seen": False,
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    return source, selection_path


def test_selection_validation_rejects_post_freeze_state(tmp_path: Path) -> None:
    _, selection_path = _fixture(tmp_path)
    selection = json.loads(selection_path.read_text())
    selection["target_states_seen"] = True
    with pytest.raises(ValueError, match="post-freeze"):
        validate_frozen_selection(selection)


def test_runner_records_structural_properties_without_agent_metrics(
    tmp_path: Path, monkeypatch
) -> None:
    source, selection = _fixture(tmp_path)
    monkeypatch.setattr(
        "scripts.run_pmlb_mixed_structural_diagnostics._source_commit",
        lambda path: "fixture-commit",
    )
    monkeypatch.setattr(
        "scripts.run_pmlb_mixed_structural_diagnostics.diagnose_mixed_structure",
        lambda frame, feature_types: {
            "train_rows": 96,
            "P001": {"state": "true", "gain_mean": 0.02},
            "P002": {"state": "false", "gain_mean": -0.01},
        },
    )

    report = run_diagnostics(
        source_root=source,
        selection_path=selection,
        output=tmp_path / "diagnostics",
    )

    assert report["status"] == "complete_frozen_selection_structural_diagnostics"
    assert report["factor_state_counts"] == {
        "P001": {"true": 1, "false": 0},
        "P002": {"true": 0, "false": 1},
    }
    assert report["agent_calls_seen"] is False
    assert report["target_agent_metrics_computed"] is False
    assert report["treatment_outcomes_seen"] is False


def test_runner_resumes_only_matching_task_prefix(tmp_path: Path, monkeypatch) -> None:
    source, selection = _fixture(tmp_path)
    monkeypatch.setattr(
        "scripts.run_pmlb_mixed_structural_diagnostics._source_commit",
        lambda path: "fixture-commit",
    )
    monkeypatch.setattr(
        "scripts.run_pmlb_mixed_structural_diagnostics.diagnose_mixed_structure",
        lambda frame, feature_types: {
            "train_rows": 96,
            "P001": {"state": "true", "gain_mean": 0.02},
            "P002": {"state": "false", "gain_mean": -0.01},
        },
    )
    destination = tmp_path / "diagnostics"
    destination.mkdir()
    selection_sha = _sha256(selection)
    (destination / "PMLB_MIXED_DIAGNOSTICS.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.pmlb_mixed_structural_diagnostics.v1",
                "status": "running_structural_diagnostics_without_agent_calls",
                "selection_sha256": selection_sha,
                "maximum_tasks": None,
                "diagnostics": [],
            }
        ),
        encoding="utf-8",
    )

    report = run_diagnostics(
        source_root=source,
        selection_path=selection,
        output=destination,
        resume=True,
    )

    assert report["diagnosed_task_count"] == 1
    assert report["status"] == "complete_frozen_selection_structural_diagnostics"

    broken = json.loads((destination / "PMLB_MIXED_DIAGNOSTICS.json").read_text())
    broken["status"] = "running_structural_diagnostics_without_agent_calls"
    broken["diagnostics"][0]["task_id"] = "wrong-task"
    (destination / "PMLB_MIXED_DIAGNOSTICS.json").write_text(
        json.dumps(broken), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="task prefix differs"):
        run_diagnostics(
            source_root=source,
            selection_path=selection,
            output=destination,
            resume=True,
        )
