#!/usr/bin/env python3

from __future__ import annotations

import sys
import csv
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "aggregate_process_metrics.py"
CLI = ROOT / "egab.py"


def write_route_summary(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.route_trajectory.v1",
                "runs": [
                    {
                        "run_dir": "/runs/no_brief_seed11",
                        "arm": "NO_BRIEF",
                        "seed_base": 11,
                        "rounds": 10,
                        "frontier_adoption_rate": "",
                        "invalid_proposal_rate": 0.4,
                        "repeat_failure_rate": 0.2,
                        "pivot_latency_mean": "",
                        "route_entropy": 1.0,
                        "route_family_count": 3,
                        "time_to_best_round": 8,
                        "keep_rate": 0.3,
                        "crash_rate": 0.4,
                    },
                    {
                        "run_dir": "/runs/no_brief_seed13",
                        "arm": "NO_BRIEF",
                        "seed_base": 13,
                        "rounds": 10,
                        "frontier_adoption_rate": "",
                        "invalid_proposal_rate": 0.2,
                        "repeat_failure_rate": 0.1,
                        "pivot_latency_mean": 4,
                        "route_entropy": 2.0,
                        "route_family_count": 4,
                        "time_to_best_round": 5,
                        "keep_rate": 0.5,
                        "crash_rate": 0.2,
                    },
                    {
                        "run_dir": "/runs/policy_seed11",
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": 11,
                        "rounds": 10,
                        "frontier_adoption_rate": 0.8,
                        "invalid_proposal_rate": 0.1,
                        "repeat_failure_rate": 0.0,
                        "pivot_latency_mean": "",
                        "route_entropy": 1.5,
                        "route_family_count": 2,
                        "time_to_best_round": 4,
                        "keep_rate": 0.6,
                        "crash_rate": 0.1,
                    },
                    {
                        "run_dir": "/runs/policy_seed13",
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": 13,
                        "rounds": 10,
                        "frontier_adoption_rate": 1.0,
                        "invalid_proposal_rate": 0.0,
                        "repeat_failure_rate": 0.0,
                        "pivot_latency_mean": 2,
                        "route_entropy": 1.0,
                        "route_family_count": 2,
                        "time_to_best_round": 3,
                        "keep_rate": 0.7,
                        "crash_rate": 0.0,
                    },
                    {
                        "run_dir": "/runs/free_seed11",
                        "arm": "FREE_TEXT_BRIEF",
                        "seed_base": 11,
                        "rounds": 10,
                        "frontier_adoption_rate": "",
                        "invalid_proposal_rate": 0.3,
                        "repeat_failure_rate": 0.1,
                        "pivot_latency_mean": 3,
                        "route_entropy": 1.2,
                        "route_family_count": 3,
                        "time_to_best_round": 6,
                        "keep_rate": 0.4,
                        "crash_rate": 0.3,
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_aggregate_process_metrics_by_arm_writes_json_csv_and_markdown(tmp_path: Path) -> None:
    route_summary = tmp_path / "route_trajectory_summary.json"
    output_dir = tmp_path / "process"
    write_route_summary(route_summary)

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(route_summary), "--output-dir", str(output_dir)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "process_metrics_by_arm.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.process_metrics_by_arm.v1"
    arms = {row["arm"]: row for row in payload["arms"]}
    assert set(arms) == {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
    assert arms["NO_BRIEF"]["n_runs"] == 2
    assert arms["NO_BRIEF"]["metrics"]["invalid_proposal_rate"]["mean"] == 0.3
    assert arms["NO_BRIEF"]["metrics"]["frontier_adoption_rate"]["n"] == 0
    assert arms["VERIFIED_POLICY_BRIEF"]["metrics"]["frontier_adoption_rate"]["mean"] == 0.9
    assert arms["VERIFIED_POLICY_BRIEF"]["metrics"]["pivot_latency_mean"]["mean"] == 2.0

    csv_rows = list(csv.DictReader((output_dir / "process_metrics_by_arm.csv").open(encoding="utf-8")))
    assert csv_rows[0]["arm"] == "FREE_TEXT_BRIEF"
    assert "frontier_adoption_rate_mean" in csv_rows[0]
    assert "frontier_adoption_rate_n" in csv_rows[0]
    assert (output_dir / "process_metrics_by_arm.md").read_text(encoding="utf-8").startswith("# Process Metrics by Arm")


def test_cli_process_metrics_dispatches_aggregator(tmp_path: Path) -> None:
    route_summary = tmp_path / "route_trajectory_summary.json"
    output_dir = tmp_path / "process"
    write_route_summary(route_summary)

    completed = subprocess.run(
        [sys.executable, str(CLI), "process-metrics", str(route_summary), "--output-dir", str(output_dir)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "process_metrics_by_arm.json").is_file()
