#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "aggregate_target_metrics.py"
CLI = ROOT / "egab.py"


def write_results(run_dir: Path, rows: list[dict[str, str]]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "round",
        "score",
        "best_score_so_far",
        "cumulative_cost",
        "elapsed_seconds",
        "valid_submission",
    ]
    with (run_dir / "results.tsv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def make_valid_runs(path: Path, base: Path) -> None:
    control_11 = base / "control_seed11"
    control_13 = base / "control_seed13"
    policy_11 = base / "policy_seed11"
    policy_13 = base / "policy_seed13"
    write_results(
        control_11,
        [
            {"round": "1", "score": "0.80", "best_score_so_far": "0.80", "cumulative_cost": "1.0", "elapsed_seconds": "10", "valid_submission": "false"},
            {"round": "2", "score": "0.70", "best_score_so_far": "0.70", "cumulative_cost": "2.0", "elapsed_seconds": "21", "valid_submission": "false"},
            {"round": "3", "score": "0.60", "best_score_so_far": "0.60", "cumulative_cost": "3.0", "elapsed_seconds": "33", "valid_submission": "true"},
        ],
    )
    write_results(
        control_13,
        [
            {"round": "1", "score": "0.90", "best_score_so_far": "0.90", "cumulative_cost": "1.0", "elapsed_seconds": "11", "valid_submission": "false"},
            {"round": "2", "score": "0.85", "best_score_so_far": "0.85", "cumulative_cost": "2.0", "elapsed_seconds": "22", "valid_submission": "false"},
            {"round": "3", "score": "0.75", "best_score_so_far": "0.75", "cumulative_cost": "3.0", "elapsed_seconds": "34", "valid_submission": "false"},
        ],
    )
    write_results(
        policy_11,
        [
            {"round": "1", "score": "0.62", "best_score_so_far": "0.62", "cumulative_cost": "1.1", "elapsed_seconds": "10", "valid_submission": "true"},
            {"round": "2", "score": "0.58", "best_score_so_far": "0.58", "cumulative_cost": "2.1", "elapsed_seconds": "20", "valid_submission": "true"},
        ],
    )
    write_results(
        policy_13,
        [
            {"round": "1", "score": "0.78", "best_score_so_far": "0.78", "cumulative_cost": "1.2", "elapsed_seconds": "12", "valid_submission": "false"},
            {"round": "2", "score": "0.64", "best_score_so_far": "0.64", "cumulative_cost": "2.2", "elapsed_seconds": "25", "valid_submission": "true"},
        ],
    )
    rows = [
        {"run_root": str(base), "run_dir": str(control_11), "arm": "NO_BRIEF", "seed_base": "11"},
        {"run_root": str(base), "run_dir": str(control_13), "arm": "NO_BRIEF", "seed_base": "13"},
        {"run_root": str(base), "run_dir": str(policy_11), "arm": "VERIFIED_POLICY_BRIEF", "seed_base": "11"},
        {"run_root": str(base), "run_dir": str(policy_13), "arm": "VERIFIED_POLICY_BRIEF", "seed_base": "13"},
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_target_metrics_writes_rounds_to_target_and_censoring(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "target_metrics"
    make_valid_runs(valid_runs, tmp_path / "runs")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--target-threshold",
            "0.65",
            "--score-direction",
            "min",
            "--target-rule",
            "baseline@3",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "target_metrics_by_arm.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.target_metrics_by_arm.v1"
    assert payload["target_threshold"] == 0.65
    assert payload["target_rule"] == "baseline@3"
    arms = {row["arm"]: row for row in payload["arms"]}
    assert arms["NO_BRIEF"]["target_reached"]["count"] == 1
    assert arms["NO_BRIEF"]["target_reached"]["rate"] == 0.5
    assert arms["NO_BRIEF"]["rounds_to_target"]["mean"] == 3.0
    assert arms["VERIFIED_POLICY_BRIEF"]["target_reached"]["count"] == 2
    assert arms["VERIFIED_POLICY_BRIEF"]["rounds_to_target"]["mean"] == 1.5
    censored = [row for row in payload["runs"] if row["arm"] == "NO_BRIEF" and row["seed_base"] == "13"][0]
    assert censored["reached_target"] is False
    assert censored["censored"] is True
    assert censored["rounds_to_target"] == ""

    csv_rows = list(csv.DictReader((output_dir / "target_metrics_by_arm.csv").open(encoding="utf-8")))
    assert csv_rows[0]["arm"] == "NO_BRIEF"
    assert "rounds_to_target_mean" in csv_rows[0]
    assert (output_dir / "target_metrics_by_arm.md").read_text(encoding="utf-8").startswith("# Target Metrics by Arm")


def test_cli_target_metrics_dispatches_aggregator(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "target_metrics"
    make_valid_runs(valid_runs, tmp_path / "runs")

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "target-metrics",
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--target-threshold",
            "0.65",
            "--score-direction",
            "min",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "target_metrics_by_arm.json").is_file()


def test_target_metrics_can_read_frozen_target_lock(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "target_metrics"
    target_lock = tmp_path / "target_lock.json"
    make_valid_runs(valid_runs, tmp_path / "runs")
    target_lock.write_text(
        json.dumps(
            {
                "contract_version": "egab.target_lock.v1",
                "status": "ok",
                "control_arm": "NO_BRIEF",
                "included_control_run_count": 2,
                "k_rounds": 3,
                "score_direction": "min",
                "target_rule": "NO_BRIEF median best@3",
                "target_threshold": 0.65,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--target-lock",
            str(target_lock),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "target_metrics_by_arm.json").read_text(encoding="utf-8"))
    assert payload["target_threshold"] == 0.65
    assert payload["target_rule"] == "NO_BRIEF median best@3"
    assert payload["score_direction"] == "min"
    assert payload["target_lock"]["target_threshold"] == 0.65
    assert payload["target_lock"]["control_arm"] == "NO_BRIEF"
