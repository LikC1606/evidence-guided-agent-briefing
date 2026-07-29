from __future__ import annotations

import json
from pathlib import Path

from scripts.build_adbench_fixed_prior_experiment import build


PRIOR = Path(r"D:\My work\egab_runs\adbench_wilt_prior_v11a_20260720")
SNAPSHOT = Path(
    r"D:\My work\egab_runs\adbench_wilt_native_screen_v1_20260720\snapshot"
)
TASK_ID = "adbench-wilt-supervised-v0"


def test_build_generic_adbench_canary_freezes_one_replicate_block(
    tmp_path: Path,
) -> None:
    output = tmp_path / "experiment"
    audit = build(
        output=output,
        prior_root=PRIOR,
        snapshot=SNAPSHOT,
        remote_experiment_root="/workspace/air/egab_runs/wilt-fixture",
        task_id=TASK_ID,
        protocol_id="egab-adbench-wilt-v11-smoke",
        replicate_ids=("1",),
        randomization_seed=20260725,
    )
    execution = json.loads(
        (output / "execution_manifest.json").read_text(encoding="utf-8")
    )
    plan = json.loads(
        (output / "PUBLIC_DEVELOPMENT_PLAN.json").read_text(encoding="utf-8")
    )

    assert audit["status"] == "ok"
    assert audit["cell_count"] == 5
    assert audit["replicate_count"] == 1
    assert audit["robust_factor_count"] == 4
    assert audit["probability_arm_audit"]["literature_crosses_neutral"] is True
    assert execution["task_ids"] == [TASK_ID]
    assert execution["prior_use_policy"] == (
        "continuous_expected_utility_open_proposal_space"
    )
    assert execution["hidden_evaluation_allowed"] is False
    assert len(plan["rows"]) == 5
    assert {row["replicate_id"] for row in plan["rows"]} == {"1"}
