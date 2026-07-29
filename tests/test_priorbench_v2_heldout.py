from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.analyze_priorbench_v2_heldout import summarize_strata
from scripts.build_priorbench_v2_heldout_tasks import build_boolean_frames
from scripts.freeze_priorbench_v2_heldout_campaign import (
    EXPECTED_CELL_COUNT,
    PRIOR_REPLICATES,
    build_cells,
)
from scripts.freeze_priorbench_v2_heldout_selection import build_boolean_selection
from scripts.run_priorbench_v1_campaign import CAMPAIGN_CONTRACTS
from scripts.task_prior_contracts import atomic_write_json


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_boolean_selection_is_frozen_and_prior_predictive() -> None:
    rows = build_boolean_selection()

    assert len(rows) == 3
    assert [row["task_id"] for row in rows] == [
        "priorbench-heldout-rule-01-v1",
        "priorbench-heldout-rule-02-v1",
        "priorbench-heldout-rule-03-v1",
    ]
    assert Counter(row["latent_state"] for row in rows) == {"true": 2, "false": 1}
    assert all(row["target_outcomes_used"] is False for row in rows)
    assert all(row["split_rows"] == {"train": 96, "public": 128, "hidden": 1024} for row in rows)


def test_boolean_frames_are_deterministic_disjoint_and_balanced() -> None:
    selected = build_boolean_selection()[0]

    first = build_boolean_frames(selected)
    second = build_boolean_frames(selected)

    for left, right in zip(first[:3], second[:3], strict=True):
        pd.testing.assert_frame_equal(left, right)
    train, public, hidden, identity = first
    assert (len(train), len(public), len(hidden)) == (96, 128, 1024)
    assert set(train["target"]) == {0, 1}
    assert set(public["target"]) == {0, 1}
    assert set(hidden["target"]) == {0, 1}
    assert set(train["row_id"]).isdisjoint(public["row_id"])
    assert set(train["row_id"]).isdisjoint(hidden["row_id"])
    assert identity["latent_state_agent_visible"] is False
    assert identity["generator_family"] == selected["generator_family"]


def test_heldout_manifest_is_96_independent_prior_cells(tmp_path: Path) -> None:
    owner_tasks: list[dict[str, str]] = []
    arm_tasks: list[dict[str, object]] = []
    for index in range(1, 7):
        family = "boolean_rule" if index <= 3 else "ucr_sequence"
        task_id = f"heldout-task-{index}"
        task = tmp_path / task_id
        atomic_write_json(task / "build_manifest.json", {"task_id": task_id, "family": family})
        atomic_write_json(
            task / "predictive_prior.json",
            {"factors": [{"factor_id": "P001", "probability_true": 2 / 3 if index <= 3 else 0.3}]},
        )
        arms: dict[str, dict[str, str]] = {}
        for arm in ("LITERATURE_PRIOR", "UNIFORM_PRIOR"):
            manifest = task / "arms_v2" / arm / "arm_manifest.json"
            atomic_write_json(manifest, {"task_id": task_id, "arm": arm})
            arms[arm] = {"manifest_sha256": _sha256(manifest)}
        owner_tasks.append({"task_id": task_id, "family": family})
        arm_tasks.append({"task_id": task_id, "arms": arms})

    cells = build_cells(
        package_root=tmp_path,
        owner_suite={"tasks": owner_tasks},
        arm_suite={"tasks": arm_tasks},
    )

    assert len(cells) == EXPECTED_CELL_COUNT == 96
    assert len({row["cell_id"] for row in cells}) == 96
    assert Counter(row["arm"] for row in cells) == {
        "LITERATURE_PRIOR": 48,
        "UNIFORM_PRIOR": 48,
    }
    assert Counter(row["framework"] for row in cells) == {
        "autoresearch": 48,
        "deepscientist": 48,
    }
    assert {row["replicate_id"] for row in cells} == set(range(1, PRIOR_REPLICATES + 1))
    assert all(row["common_random_number"] is None for row in cells)
    assert all(row["startup_seed"] is None for row in cells)
    assert "egab.priorbench_v2_heldout_campaign.v1" in CAMPAIGN_CONTRACTS


def test_heldout_analysis_uses_independent_arm_means_within_strata() -> None:
    cells = [
        {
            "task_id": "task-a",
            "framework": "autoresearch",
            "arm": arm,
            "metric": value,
        }
        for arm, values in (
            ("LITERATURE_PRIOR", [0.7, 0.8, 0.9, 1.0]),
            ("UNIFORM_PRIOR", [0.4, 0.5, 0.6, 0.7]),
        )
        for value in values
    ]

    summary = summarize_strata(cells)

    assert len(summary) == 1
    assert summary[0]["literature_mean"] == 0.85
    assert summary[0]["uniform_mean"] == 0.55
    assert abs(summary[0]["delta"] - 0.30) < 1e-12
