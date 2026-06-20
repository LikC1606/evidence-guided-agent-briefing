#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_target_lock.py"
CLI = ROOT / "egab.py"


def write_results(run_dir: Path, rows: list[dict[str, str]]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    fields = ["round", "score", "best_score_so_far", "valid_submission"]
    with (run_dir / "results.tsv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def write_valid_runs(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["run_root", "run_dir", "arm", "seed_base", "run_id"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def make_runs(base: Path, valid_runs: Path) -> None:
    no_brief_11 = base / "no_brief_seed11"
    no_brief_13 = base / "no_brief_seed13"
    policy_11 = base / "policy_seed11"
    write_results(
        no_brief_11,
        [
            {"round": "1", "score": "0.10", "best_score_so_far": "0.10"},
            {"round": "2", "score": "0.50", "best_score_so_far": "0.50"},
            {"round": "3", "score": "0.40", "best_score_so_far": "0.50"},
        ],
    )
    write_results(
        no_brief_13,
        [
            {"round": "1", "score": "0.20", "best_score_so_far": "0.20"},
            {"round": "2", "score": "0.70", "best_score_so_far": "0.70"},
            {"round": "3", "score": "0.60", "best_score_so_far": "0.70"},
        ],
    )
    write_results(
        policy_11,
        [
            {"round": "1", "score": "0.95", "best_score_so_far": "0.95"},
            {"round": "2", "score": "0.99", "best_score_so_far": "0.99"},
        ],
    )
    write_valid_runs(
        valid_runs,
        [
            {"run_root": str(base), "run_dir": str(no_brief_11), "arm": "NO_BRIEF", "seed_base": "11", "run_id": "no_brief_11"},
            {"run_root": str(base), "run_dir": str(no_brief_13), "arm": "NO_BRIEF", "seed_base": "13", "run_id": "no_brief_13"},
            {"run_root": str(base), "run_dir": str(policy_11), "arm": "VERIFIED_POLICY_BRIEF", "seed_base": "11", "run_id": "policy_11"},
        ],
    )


def test_target_lock_freezes_threshold_from_control_only(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "target_lock"
    make_runs(tmp_path / "runs", valid_runs)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--score-direction",
            "max",
            "--k-rounds",
            "3",
            "--summary-stat",
            "median",
            "--min-control-runs",
            "2",
            "--metric-name",
            "accuracy",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "target_lock.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.target_lock.v1"
    assert payload["status"] == "ok"
    assert payload["target_threshold"] == 0.6
    assert payload["calibration_values"] == [0.5, 0.7]
    assert payload["included_control_run_count"] == 2
    assert payload["ignored_non_control_run_count"] == 1
    assert payload["treatment_blind"] is True
    assert payload["target_metrics_args"]["target_threshold"] == 0.6
    assert "Target threshold is computed only from the declared control arm." in payload["invariants"]
    assert (output_dir / "target_lock.md").read_text(encoding="utf-8").startswith("# Target Lock")


def test_cli_target_lock_dispatches_and_rejects_insufficient_control_runs(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "target_lock"
    no_brief_11 = tmp_path / "runs" / "no_brief_seed11"
    write_results(no_brief_11, [{"round": "1", "score": "0.5", "best_score_so_far": "0.5"}])
    write_valid_runs(
        valid_runs,
        [{"run_root": str(tmp_path / "runs"), "run_dir": str(no_brief_11), "arm": "NO_BRIEF", "seed_base": "11", "run_id": "no_brief_11"}],
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "target-lock",
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--score-direction",
            "max",
            "--k-rounds",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads((output_dir / "target_lock.json").read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert payload["target_threshold"] == ""
    assert payload["failure_reasons"] == ["only 1 included control runs; require at least 2"]
