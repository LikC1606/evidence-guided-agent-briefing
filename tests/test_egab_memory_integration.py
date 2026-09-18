#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.run_egab_memory_pilot import resolve_config, trajectory_ids, run_offline_tests

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "egab_memory_pilot_v1.json"


def test_trajectory_matrix_is_24() -> None:
    cfg = resolve_config(CONFIG)
    ids = trajectory_ids(cfg)
    assert len(ids) == 24
    # 3 datasets x 2 repeats x 4 arms, all fold 0
    assert len({t["dataset_id"] for t in ids}) == 3
    assert len({t["arm"] for t in ids}) == 4
    assert {t["outer_fold"] for t in ids} == {0}
    assert len({t["repeat_id"] for t in ids}) == 2
    arms = {t["arm"] for t in ids}
    assert arms == {"NATIVE", "STATIC", "GENERIC_MEMORY", "EGAB_MEMORY"}


def test_offline_tests_four_group_memory_budget(tmp_path) -> None:
    cfg = resolve_config(CONFIG)
    out = tmp_path / "out"
    rec = run_offline_tests(cfg, out)
    assert rec["status"] == "passed"
    by_arm = {r["arm"]: r for r in rec["results"]}
    # dynamic arms update once; static/native do not waste update calls
    assert by_arm["NATIVE"]["memory_updates"] == 0
    assert by_arm["STATIC"]["memory_updates"] == 0
    assert by_arm["GENERIC_MEMORY"]["memory_updates"] == 1
    assert by_arm["EGAB_MEMORY"]["memory_updates"] == 1
    assert all(r["events"] == 1 for r in rec["results"])
