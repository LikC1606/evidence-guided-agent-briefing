#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "aggregate_endpoint_metrics.py"
CLI = ROOT / "egab.py"


def write_results(run_dir: Path, rows: list[dict[str, str]]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    fields = ["round", "condition", "candidate_slug", "status", "score", "best_score_so_far"]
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
            {"round": "1", "condition": "NO_BRIEF", "score": "0.80", "best_score_so_far": "0.80"},
            {"round": "2", "condition": "NO_BRIEF", "score": "0.70", "best_score_so_far": "0.70"},
            {"round": "3", "condition": "NO_BRIEF", "score": "0.60", "best_score_so_far": "0.60"},
        ],
    )
    write_results(
        control_13,
        [
            {"round": "1", "condition": "NO_BRIEF", "score": "0.90", "best_score_so_far": "0.90"},
            {"round": "2", "condition": "NO_BRIEF", "score": "0.85", "best_score_so_far": "0.85"},
            {"round": "3", "condition": "NO_BRIEF", "score": "0.75", "best_score_so_far": "0.75"},
        ],
    )
    write_results(
        policy_11,
        [
            {"round": "1", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.78", "best_score_so_far": "0.78"},
            {"round": "2", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.66", "best_score_so_far": "0.66"},
            {"round": "3", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.55", "best_score_so_far": "0.55"},
        ],
    )
    write_results(
        policy_13,
        [
            {"round": "1", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.88", "best_score_so_far": "0.88"},
            {"round": "2", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.80", "best_score_so_far": "0.80"},
            {"round": "3", "condition": "VERIFIED_POLICY_BRIEF", "score": "0.70", "best_score_so_far": "0.70"},
        ],
    )
    rows = [
        {"claim_tier": "primary_matched", "include_reason": "matched", "run_root": str(base), "run_dir": str(control_11), "arm": "NO_BRIEF", "seed_base": "11", "status": "complete", "candidate_runs": "3", "max_runs": "3", "context_contract_ok": "true"},
        {"claim_tier": "primary_matched", "include_reason": "matched", "run_root": str(base), "run_dir": str(policy_11), "arm": "VERIFIED_POLICY_BRIEF", "seed_base": "11", "status": "complete", "candidate_runs": "3", "max_runs": "3", "context_contract_ok": "true"},
        {"claim_tier": "primary_matched", "include_reason": "matched", "run_root": str(base), "run_dir": str(control_13), "arm": "NO_BRIEF", "seed_base": "13", "status": "complete", "candidate_runs": "3", "max_runs": "3", "context_contract_ok": "true"},
        {"claim_tier": "primary_matched", "include_reason": "matched", "run_root": str(base), "run_dir": str(policy_13), "arm": "VERIFIED_POLICY_BRIEF", "seed_base": "13", "status": "complete", "candidate_runs": "3", "max_runs": "3", "context_contract_ok": "true"},
    ]
    fields = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_aggregate_endpoint_metrics_writes_best_and_auc_by_arm(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "endpoint"
    make_valid_runs(valid_runs, tmp_path / "runs")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--horizons",
            "1,2,3",
            "--score-direction",
            "min",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "endpoint_metrics_by_arm.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.endpoint_metrics_by_arm.v1"
    arms = {row["arm"]: row for row in payload["arms"]}
    assert arms["NO_BRIEF"]["metrics"]["best_at_3"]["mean"] == 0.675
    assert arms["VERIFIED_POLICY_BRIEF"]["metrics"]["best_at_3"]["mean"] == 0.625
    assert arms["NO_BRIEF"]["metrics"]["auc_at_3"]["mean"] == 0.766666
    assert arms["VERIFIED_POLICY_BRIEF"]["metrics"]["auc_at_3"]["mean"] == 0.728333

    csv_rows = list(csv.DictReader((output_dir / "endpoint_metrics_by_arm.csv").open(encoding="utf-8")))
    assert csv_rows[0]["arm"] == "NO_BRIEF"
    assert "best_at_3_mean" in csv_rows[0]
    assert (output_dir / "endpoint_metrics_by_arm.md").read_text(encoding="utf-8").startswith("# Endpoint Metrics by Arm")


def test_cli_endpoint_metrics_dispatches_aggregator(tmp_path: Path) -> None:
    valid_runs = tmp_path / "main_valid_runs.csv"
    output_dir = tmp_path / "endpoint"
    make_valid_runs(valid_runs, tmp_path / "runs")

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "endpoint-metrics",
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--horizons",
            "3",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "endpoint_metrics_by_arm.json").is_file()


def test_aggregate_endpoint_metrics_resolves_relative_run_dirs_from_csv_parent(tmp_path: Path) -> None:
    valid_runs = tmp_path / "curation" / "main_valid_runs.csv"
    output_dir = tmp_path / "endpoint"
    run_dir = tmp_path / "curation" / "runs" / "control_seed1"
    write_results(
        run_dir,
        [
            {"round": "1", "condition": "CONTROL", "score": "0.9", "best_score_so_far": "0.9"},
            {"round": "2", "condition": "CONTROL", "score": "0.7", "best_score_so_far": "0.7"},
        ],
    )
    valid_runs.parent.mkdir(parents=True, exist_ok=True)
    with valid_runs.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "claim_tier",
                "include_reason",
                "run_root",
                "run_dir",
                "arm",
                "seed_base",
                "status",
                "candidate_runs",
                "max_runs",
                "context_contract_ok",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "claim_tier": "primary_matched",
                "include_reason": "matched",
                "run_root": str(tmp_path),
                "run_dir": "runs/control_seed1",
                "arm": "CONTROL",
                "seed_base": "1",
                "status": "complete",
                "candidate_runs": "2",
                "max_runs": "2",
                "context_contract_ok": "true",
            }
        )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--horizons",
            "2",
            "--score-direction",
            "min",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "endpoint_metrics_by_arm.json").read_text(encoding="utf-8"))
    control = payload["arms"][0]
    assert control["metrics"]["best_at_2"]["mean"] == 0.7
    assert payload["runs"][0]["rounds_observed"] == 2


def test_aggregate_endpoint_metrics_resolves_relative_run_dirs_from_csv_grandparent(tmp_path: Path) -> None:
    valid_runs = tmp_path / "expected" / "main_valid_runs.csv"
    output_dir = tmp_path / "endpoint"
    run_dir = tmp_path / "runs" / "control_seed1"
    write_results(
        run_dir,
        [
            {"round": "1", "condition": "CONTROL", "score": "0.9", "best_score_so_far": "0.9"},
            {"round": "2", "condition": "CONTROL", "score": "0.6", "best_score_so_far": "0.6"},
        ],
    )
    valid_runs.parent.mkdir(parents=True, exist_ok=True)
    with valid_runs.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "claim_tier",
                "include_reason",
                "run_root",
                "run_dir",
                "arm",
                "seed_base",
                "status",
                "candidate_runs",
                "max_runs",
                "context_contract_ok",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "claim_tier": "primary_matched",
                "include_reason": "matched",
                "run_root": "/tmp/minimal",
                "run_dir": "runs/control_seed1",
                "arm": "CONTROL",
                "seed_base": "1",
                "status": "complete",
                "candidate_runs": "2",
                "max_runs": "2",
                "context_contract_ok": "true",
            }
        )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--valid-run-csv",
            str(valid_runs),
            "--output-dir",
            str(output_dir),
            "--horizons",
            "2",
            "--score-direction",
            "min",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "endpoint_metrics_by_arm.json").read_text(encoding="utf-8"))
    assert payload["arms"][0]["metrics"]["best_at_2"]["mean"] == 0.6
    assert payload["runs"][0]["rounds_observed"] == 2
