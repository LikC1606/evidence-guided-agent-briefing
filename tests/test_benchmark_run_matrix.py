#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_cli_benchmark_matrix_creates_matched_arm_seed_workspaces(tmp_path: Path) -> None:
    output_dir = tmp_path / "matrix"

    completed = subprocess.run(
        [
            "python3",
            str(CLI),
            "benchmark-matrix",
            "--benchmark",
            "MLAgentBench",
            "--task",
            "demo task",
            "--seed",
            "11",
            "--seed",
            "13",
            "--budget",
            "100 rounds",
            "--model-backend",
            "gpt-5.4",
            "--output-dir",
            str(output_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["run_count"] == 6
    assert Path(payload["run_matrix_json"]).is_file()
    assert Path(payload["run_matrix_csv"]).is_file()
    assert Path(payload["run_matrix_md"]).is_file()

    matrix = json.loads((output_dir / "benchmark_run_matrix.json").read_text(encoding="utf-8"))
    assert matrix["contract_version"] == "egab.benchmark_run_matrix.v1"
    assert matrix["matched_factors"]["benchmark"] == "MLAgentBench"
    assert matrix["matched_factors"]["task"] == "demo task"
    assert matrix["matched_factors"]["seed_set"] == [11, 13]
    assert matrix["matched_factors"]["budget"] == "100 rounds"
    assert matrix["matched_factors"]["model_backend"] == "gpt-5.4"
    assert matrix["arms"] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]

    rows = matrix["runs"]
    assert {row["arm"] for row in rows} == {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
    assert {row["seed"] for row in rows} == {11, 13}
    assert {row["framework"] for row in rows} == {"generic"}
    assert {row["round"] for row in rows} == {1}
    assert all(Path(row["workspace"]).is_dir() for row in rows)
    no_brief = next(row for row in rows if row["arm"] == "NO_BRIEF")
    assert "agent_brief.md" in no_brief["must_not_mount"]
    verified = next(row for row in rows if row["arm"] == "VERIFIED_POLICY_BRIEF")
    assert verified["must_mount"] == ["agent_brief.md", "policy_ir.json"]

    with (output_dir / "benchmark_run_matrix.csv").open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == 6
    assert csv_rows[0]["benchmark"] == "MLAgentBench"
