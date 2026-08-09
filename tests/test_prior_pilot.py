#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_pilot(output_dir: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-pilot",
            "--output-dir",
            str(output_dir),
            *extra,
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_deterministic_pilot_exercises_positive_and_negative_controls(tmp_path: Path) -> None:
    output_dir = tmp_path / "pilot"

    result = run_pilot(output_dir)

    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads((output_dir / "pilot_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "ok"
    assert report["development_gate_pass"] is True
    assert report["workspace_gate_pass"] is True
    assert report["primary_process_delta"]["delta"] == 0.225
    assert all(report["checks"].values())
    scenarios = {row["scenario"]: row for row in report["scenarios"]}
    assert scenarios["wrong_prior_recovery"]["full_metrics"]["pivot_latency_mean"] == 1
    assert scenarios["wrong_prior_recovery"]["full_metrics"]["post_contradiction_repeat_count"] == 0
    assert scenarios["anchored_wrong_prior"]["full_metrics"]["post_contradiction_repeat_count"] == 1
    assert scenarios["all_pairs_failure"]["full_metrics"]["redundant_measurement_rate"] == 1
    assert report["action_space_audit"]["all_equal"] is True
    assert report["leakage_audit"]["findings"] == []
    run_index = json.loads((output_dir / "run_index.json").read_text())["runs"]
    assert len(run_index) == 6
    assert all(row.get("workspace") and row.get("workspace_audit") for row in run_index)
    assert all(row["workspace_audit"] for row in report["scenarios"])


def test_pilot_is_reproducible_and_refuses_implicit_overwrite(tmp_path: Path) -> None:
    output_dir = tmp_path / "pilot"
    first = run_pilot(output_dir)
    assert first.returncode == 0
    first_report = (output_dir / "pilot_report.json").read_text(encoding="utf-8")

    refused = run_pilot(output_dir)
    assert refused.returncode == 1
    assert "pass --overwrite" in refused.stdout

    repeated = run_pilot(output_dir, "--overwrite")
    assert repeated.returncode == 0
    assert (output_dir / "pilot_report.json").read_text(encoding="utf-8") == first_report


def test_pilot_run_index_passes_matched_aggregator(tmp_path: Path) -> None:
    output_dir = tmp_path / "pilot"
    assert run_pilot(output_dir).returncode == 0

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-metrics",
            str(output_dir / "run_index.json"),
            "--output-dir",
            str(tmp_path / "metrics"),
            "--require-matched",
            "--require-frozen-artifacts",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["primary_comparison"]["pair_count"] == 1
    assert payload["primary_comparison"]["mean_delta"] == 0.225
    assert payload["workspace_audit_count"] == 6
    assert payload["contract_gate_pass"] is True
    assert payload["workspace_gate_pass"] is True


def test_strict_aggregator_rescans_workspace_after_frozen_preflight(tmp_path: Path) -> None:
    output_dir = tmp_path / "pilot"
    assert run_pilot(output_dir).returncode == 0
    contaminated = output_dir / "workspaces" / "no_prior" / "renamed_prior.json"
    contaminated.write_bytes((output_dir / "prior_cards.json").read_bytes())

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-metrics",
            str(output_dir / "run_index.json"),
            "--output-dir",
            str(tmp_path / "metrics"),
            "--require-matched",
            "--require-frozen-artifacts",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 1
    assert "current workspace visibility scan failed" in result.stdout
    assert "prior_bundle_copy" in result.stdout
