#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compare_matched_arms.py"
CLI = ROOT / "egab.py"


def write_endpoint_metrics(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.endpoint_metrics_by_arm.v1",
                "source_valid_run_csv": "main_valid_runs.csv",
                "score_direction": "min",
                "horizons": [3],
                "arms": [],
                "runs": [
                    {
                        "arm": "NO_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/control_seed11",
                        "rounds_observed": 3,
                        "metrics": {"best_at_3": 0.60, "auc_at_3": 0.77},
                    },
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/policy_seed11",
                        "rounds_observed": 3,
                        "metrics": {"best_at_3": 0.55, "auc_at_3": 0.73},
                    },
                    {
                        "arm": "NO_BRIEF",
                        "seed_base": "13",
                        "run_dir": "runs/control_seed13",
                        "rounds_observed": 3,
                        "metrics": {"best_at_3": 0.75, "auc_at_3": 0.77},
                    },
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "13",
                        "run_dir": "runs/policy_seed13",
                        "rounds_observed": 3,
                        "metrics": {"best_at_3": 0.70, "auc_at_3": 0.73},
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_route_summary(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.route_trajectory.v1",
                "runs": [
                    {"arm": "NO_BRIEF", "seed_base": "11", "run_dir": "c11", "rounds": 10, "invalid_proposal_rate": 0.30, "frontier_adoption_rate": ""},
                    {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "11", "run_dir": "p11", "rounds": 10, "invalid_proposal_rate": 0.10, "frontier_adoption_rate": 0.80},
                    {"arm": "NO_BRIEF", "seed_base": "13", "run_dir": "c13", "rounds": 10, "invalid_proposal_rate": 0.20, "frontier_adoption_rate": ""},
                    {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "13", "run_dir": "p13", "rounds": 10, "invalid_proposal_rate": 0.00, "frontier_adoption_rate": 1.00},
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_target_metrics(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.target_metrics_by_arm.v1",
                "source_valid_run_csv": "main_valid_runs.csv",
                "score_direction": "max",
                "target_threshold": 0.75,
                "target_rule": "NO_BRIEF median best@50",
                "arms": [],
                "runs": [
                    {
                        "arm": "NO_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/control_seed11",
                        "rounds_to_target": 8,
                        "cost_to_target": 80,
                    },
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/policy_seed11",
                        "rounds_to_target": 5,
                        "cost_to_target": 60,
                    },
                    {
                        "arm": "NO_BRIEF",
                        "seed_base": "13",
                        "run_dir": "runs/control_seed13",
                        "rounds_to_target": 10,
                        "cost_to_target": 100,
                    },
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "13",
                        "run_dir": "runs/policy_seed13",
                        "rounds_to_target": 6,
                        "cost_to_target": 70,
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_target_metrics_with_censoring(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.target_metrics_by_arm.v1",
                "source_valid_run_csv": "main_valid_runs.csv",
                "score_direction": "max",
                "target_threshold": 0.75,
                "target_rule": "NO_BRIEF median best@50",
                "arms": [],
                "runs": [
                    {
                        "arm": "NO_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/control_seed11",
                        "rounds_observed": 50,
                        "reached_target": False,
                        "censored": True,
                        "rounds_to_target": "",
                    },
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "11",
                        "run_dir": "runs/policy_seed11",
                        "rounds_observed": 50,
                        "reached_target": True,
                        "censored": False,
                        "rounds_to_target": 30,
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_compare_matched_arms_writes_paired_endpoint_deltas(tmp_path: Path) -> None:
    input_json = tmp_path / "endpoint_metrics_by_arm.json"
    output_dir = tmp_path / "comparison"
    write_endpoint_metrics(input_json)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(input_json),
            "--control-arm",
            "NO_BRIEF",
            "--treatment-arm",
            "VERIFIED_POLICY_BRIEF",
            "--metrics",
            "best_at_3,auc_at_3",
            "--output-dir",
            str(output_dir),
            "--bootstrap-samples",
            "200",
            "--bootstrap-seed",
            "7",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "matched_arm_comparison.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.matched_arm_comparison.v1"
    assert payload["source_valid_run_csv"] == "main_valid_runs.csv"
    rows = {row["metric"]: row for row in payload["comparisons"]}
    assert rows["best_at_3"]["matched_seed_count"] == 2
    assert rows["best_at_3"]["mean_delta_treatment_minus_control"] == -0.05
    assert rows["best_at_3"]["mean_improvement"] == 0.05
    assert rows["best_at_3"]["improvement_direction"] == "lower_is_better"
    assert rows["auc_at_3"]["mean_delta_treatment_minus_control"] == -0.04
    assert (output_dir / "matched_arm_comparison.csv").is_file()
    assert (output_dir / "matched_arm_comparison.md").read_text(encoding="utf-8").startswith("# Matched Arm Comparison")


def test_compare_matched_arms_handles_route_process_metrics(tmp_path: Path) -> None:
    input_json = tmp_path / "route_trajectory_summary.json"
    output_dir = tmp_path / "comparison"
    write_route_summary(input_json)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(input_json),
            "--control-arm",
            "NO_BRIEF",
            "--treatment-arm",
            "VERIFIED_POLICY_BRIEF",
            "--metrics",
            "invalid_proposal_rate,frontier_adoption_rate",
            "--output-dir",
            str(output_dir),
            "--bootstrap-samples",
            "200",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "matched_arm_comparison.json").read_text(encoding="utf-8"))
    rows = {row["metric"]: row for row in payload["comparisons"]}
    assert rows["invalid_proposal_rate"]["mean_delta_treatment_minus_control"] == -0.2
    assert rows["invalid_proposal_rate"]["mean_improvement"] == 0.2
    assert rows["invalid_proposal_rate"]["improvement_direction"] == "lower_is_better"
    assert rows["frontier_adoption_rate"]["matched_seed_count"] == 0


def test_compare_matched_arms_treats_target_efficiency_metrics_as_lower_is_better(tmp_path: Path) -> None:
    input_json = tmp_path / "target_metrics_by_arm.json"
    output_dir = tmp_path / "comparison"
    write_target_metrics(input_json)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(input_json),
            "--control-arm",
            "NO_BRIEF",
            "--treatment-arm",
            "VERIFIED_POLICY_BRIEF",
            "--metrics",
            "rounds_to_target,cost_to_target",
            "--output-dir",
            str(output_dir),
            "--bootstrap-samples",
            "200",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "matched_arm_comparison.json").read_text(encoding="utf-8"))
    rows = {row["metric"]: row for row in payload["comparisons"]}
    assert rows["rounds_to_target"]["improvement_direction"] == "lower_is_better"
    assert rows["rounds_to_target"]["mean_delta_treatment_minus_control"] == -3.5
    assert rows["rounds_to_target"]["mean_improvement"] == 3.5
    assert rows["cost_to_target"]["improvement_direction"] == "lower_is_better"
    assert rows["cost_to_target"]["mean_improvement"] == 25.0


def test_compare_matched_arms_keeps_censored_rounds_to_target_pairs(tmp_path: Path) -> None:
    input_json = tmp_path / "target_metrics_by_arm.json"
    output_dir = tmp_path / "comparison"
    write_target_metrics_with_censoring(input_json)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(input_json),
            "--control-arm",
            "NO_BRIEF",
            "--treatment-arm",
            "VERIFIED_POLICY_BRIEF",
            "--metrics",
            "rounds_to_target",
            "--output-dir",
            str(output_dir),
            "--bootstrap-samples",
            "0",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "matched_arm_comparison.json").read_text(encoding="utf-8"))
    row = payload["comparisons"][0]
    assert row["matched_seed_count"] == 1
    assert row["imputed_pair_count"] == 1
    assert row["mean_delta_treatment_minus_control"] == -21.0
    assert row["mean_improvement"] == 21.0
    assert row["pairs"][0]["control"] == 51.0
    assert row["pairs"][0]["control_value_status"] == "censored_imputed_rounds_observed_plus_one"
    assert row["pairs"][0]["treatment_value_status"] == "observed"


def test_cli_compare_dispatches_matched_arm_comparison(tmp_path: Path) -> None:
    input_json = tmp_path / "endpoint_metrics_by_arm.json"
    output_dir = tmp_path / "comparison"
    write_endpoint_metrics(input_json)

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "compare",
            str(input_json),
            "--control-arm",
            "NO_BRIEF",
            "--treatment-arm",
            "VERIFIED_POLICY_BRIEF",
            "--metrics",
            "best_at_3",
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "matched_arm_comparison.json").is_file()
