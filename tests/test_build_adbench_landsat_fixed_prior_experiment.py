from __future__ import annotations

import json
from pathlib import Path

from scripts.build_adbench_landsat_fixed_prior_experiment import (
    FORMAL_ARMS,
    PROTOCOL_ID,
    build,
)


PRIOR = Path(r"D:\My work\egab_runs\adbench_landsat_prior_v10b_20260720")
SNAPSHOT = Path(
    r"D:\My work\egab_runs\adbench_landsat_native_headroom_v1_20260720\snapshot"
)


def test_build_landsat_canary_freezes_fifteen_cells(tmp_path: Path) -> None:
    output = tmp_path / "experiment"
    audit = build(
        output=output,
        prior_root=PRIOR,
        snapshot=SNAPSHOT,
        remote_experiment_root="/workspace/air/egab_runs/landsat-fixture",
    )
    execution = json.loads(
        (output / "execution_manifest.json").read_text(encoding="utf-8")
    )
    plan = json.loads(
        (output / "PUBLIC_DEVELOPMENT_PLAN.json").read_text(encoding="utf-8")
    )

    assert audit["status"] == "ok"
    assert audit["cell_count"] == 15
    assert audit["robust_factor_count"] == 3
    assert execution["protocol_id"] == PROTOCOL_ID
    assert execution["arms"] == list(FORMAL_ARMS)
    assert execution["frameworks"] == ["autoresearch"]
    assert execution["hidden_evaluation_allowed"] is False
    assert len(plan["rows"]) == 15
    assert {row["replicate_id"] for row in plan["rows"]} == {"1", "2", "3"}
