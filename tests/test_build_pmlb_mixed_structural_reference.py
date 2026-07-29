from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.build_pmlb_mixed_structural_reference import build_reference
from scripts.freeze_pmlb_mixed_replication_selection import (
    CONTRACT_VERSION as SELECTION_CONTRACT,
)
from scripts.run_pmlb_mixed_structural_diagnostics import (
    CONTRACT_VERSION as DIAGNOSTICS_CONTRACT,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixtures(tmp_path: Path) -> tuple[Path, Path]:
    tasks = [
        {
            "task_id": f"task-{index}",
            "dataset": f"dataset-{index}",
            "source_family": f"family-{index}",
            "dataset_file_sha256": f"{index:064x}",
        }
        for index in range(1, 9)
    ]
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "task_count": len(tasks),
        "source_family_count": len(tasks),
        "source_commit": "fixture-commit",
        "tasks": tasks,
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    p001_states = ("false", "false", "false", "false", "false", "false", "true", "true")
    p002_states = ("false", "true", "false", "true", "false", "true", "false", "true")
    diagnostics_rows = []
    for task, p001_state, p002_state in zip(
        tasks, p001_states, p002_states, strict=True
    ):
        diagnostics_rows.append(
            {
                "task_id": task["task_id"],
                "dataset_owner_only": task["dataset"],
                "source_family": task["source_family"],
                "dataset_file_sha256": task["dataset_file_sha256"],
                "P001": {
                    "state": p001_state,
                    "additive_auc_mean": 0.7,
                    "joint_auc_mean": 0.72 if p001_state == "true" else 0.69,
                    "gain_mean": 0.02 if p001_state == "true" else -0.01,
                    "gain_threshold": 0.01,
                },
                "P002": {
                    "state": p002_state,
                    "depth2_auc_mean": 0.7,
                    "depth3_auc_mean": 0.72 if p002_state == "true" else 0.7,
                    "gain_mean": 0.02 if p002_state == "true" else 0.0,
                    "gain_threshold": 0.01,
                },
            }
        )
    diagnostics = {
        "contract_version": DIAGNOSTICS_CONTRACT,
        "status": "complete_frozen_selection_structural_diagnostics",
        "selection_sha256": _sha256(selection_path),
        "diagnosed_task_count": len(tasks),
        "source_family_count": len(tasks),
        "diagnostics": diagnostics_rows,
        "agent_calls_seen": False,
        "target_agent_metrics_computed": False,
        "treatment_outcomes_seen": False,
    }
    diagnostics_path = tmp_path / "diagnostics.json"
    diagnostics_path.write_text(json.dumps(diagnostics), encoding="utf-8")
    return selection_path, diagnostics_path


def test_reference_admits_calibrated_factor_and_freezes_balanced_factor_out(
    tmp_path: Path,
) -> None:
    selection, diagnostics = _fixtures(tmp_path)

    report = build_reference(
        selection_path=selection,
        diagnostics_path=diagnostics,
        output=tmp_path / "reference",
    )

    assert report["admitted_factor_ids"] == ["P001"]
    assert report["abstained_factor_ids"] == ["P002"]
    admission = {row["factor_id"]: row for row in report["candidate_factor_admission"]}
    assert admission["P001"]["calibration_beats_uniform"] is True
    assert admission["P002"]["calibration_beats_uniform"] is False
    active = json.loads(
        (tmp_path / "reference" / "reference_class_cases.json").read_text()
    )
    assert [row["factor_id"] for row in active["factors"]] == ["P001"]
    assert report["agent_calls_seen"] is False
    assert report["treatment_outcomes_seen"] is False
