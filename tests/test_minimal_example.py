#!/usr/bin/env python3

from __future__ import annotations

import sys
import csv
import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "minimal"


def run_command(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_minimal_example_readme_exists() -> None:
    readme = EXAMPLE / "README.md"

    assert readme.is_file()
    text = readme.read_text(encoding="utf-8")
    assert "python ../../egab.py validate" in text
    assert "--experiment-protocol expected/experiment_protocol.json" in text
    assert "python ../../egab.py routes" in text
    assert "python ../../egab.py curate" in text
    assert "python ../../egab.py diagnose" in text
    assert "python ../../egab.py arm-artifacts task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY" in text
    assert "python ../../egab.py verify task" in text


def test_minimal_example_contracts_validate() -> None:
    completed = run_command(
        sys.executable,
        "egab.py",
        "validate",
        "--policy-ir",
        "examples/minimal/task/policy_ir.json",
        "--route-summary",
        "examples/minimal/expected/route_trajectory_summary.json",
        "--valid-run-summary",
        "examples/minimal/expected/valid_run_summary.json",
        "--valid-run-csv",
        "examples/minimal/expected/main_valid_runs.csv",
        "--failure-diagnosis",
        "examples/minimal/expected/failure_diagnosis.json",
        "--experiment-protocol",
        "examples/minimal/expected/experiment_protocol.json",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"


def test_minimal_example_diagnostic_report_fixture_validates() -> None:
    protocol_path = EXAMPLE / "expected" / "diagnostic" / "experiment_protocol.json"
    report_path = EXAMPLE / "expected" / "diagnostic" / "experiment_report.json"
    markdown_path = EXAMPLE / "expected" / "diagnostic" / "experiment_report.md"

    assert protocol_path.is_file()
    assert report_path.is_file()
    assert markdown_path.is_file()

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert [arm["name"] for arm in report["diagnostic_arms"]] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]
    assert [row["control_arm"] for row in report["diagnostic_comparisons"]] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]
    assert report["claim_status"]["diagnostic_endpoint_claim_allowed"] is False

    markdown = markdown_path.read_text(encoding="utf-8")
    assert "## Diagnostic Arms" in markdown
    assert "## Diagnostic Comparisons" in markdown
    assert "mechanism diagnostic, not primary endpoint superiority" in markdown

    completed = run_command(
        sys.executable,
        "egab.py",
        "validate",
        "--experiment-protocol",
        str(protocol_path),
        "--experiment-report",
        str(report_path),
    )

    assert completed.returncode == 0, completed.stderr + completed.stdout


def test_minimal_example_diagnostic_arm_artifacts_verify() -> None:
    arm_root = EXAMPLE / "task" / "arm_artifacts"
    irrelevant_brief = arm_root / "IRRELEVANT_BRIEF" / "irrelevant_brief.md"
    search_only_brief = arm_root / "SEARCH_ONLY" / "search_only_brief.md"
    hash_rows = list(csv.DictReader((arm_root / "artifact_hashes.csv").open(encoding="utf-8")))

    assert irrelevant_brief.is_file()
    assert search_only_brief.is_file()
    assert [row["arm"] for row in hash_rows] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "IRRELEVANT_BRIEF",
        "SEARCH_ONLY",
    ]

    completed = run_command(sys.executable, "egab.py", "verify", "examples/minimal/task")

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["diagnostic_arm_status"] == "ok"


def test_minimal_example_route_curate_and_diagnose_pipeline(tmp_path: Path) -> None:
    work = tmp_path / "minimal"
    shutil.copytree(EXAMPLE, work)
    analysis_dir = work / "analysis"
    curation_dir = work / "curation"
    failure_path = analysis_dir / "failure_diagnosis.json"

    routes = run_command(
        sys.executable,
        str(ROOT / "egab.py"),
        "routes",
        str(work / "runs" / "no_brief_seed1"),
        str(work / "runs" / "free_text_seed1"),
        str(work / "runs" / "verified_policy_seed1"),
        "--output-dir",
        str(analysis_dir),
    )
    assert routes.returncode == 0, routes.stderr
    assert (analysis_dir / "route_trajectory_summary.json").is_file()
    route_summary = json.loads((analysis_dir / "route_trajectory_summary.json").read_text(encoding="utf-8"))
    assert {row["arm"] for row in route_summary["runs"]} == {
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    }

    curate = run_command(
        sys.executable,
        str(ROOT / "egab.py"),
        "curate",
        "--input-csv",
        str(work / "integrated_run_summary.csv"),
        "--output-dir",
        str(curation_dir),
        "--table-name",
        "main",
        "--allowed-root",
        "minimal",
        "--arms",
        "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
        "--policy-required-arms",
        "VERIFIED_POLICY_BRIEF",
    )
    assert curate.returncode == 0, curate.stderr
    assert (curation_dir / "valid_run_summary.json").is_file()
    valid_summary = json.loads((curation_dir / "valid_run_summary.json").read_text(encoding="utf-8"))
    assert valid_summary["tables"]["main"]["arms"] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    ]

    diagnose = run_command(
        sys.executable,
        str(ROOT / "egab.py"),
        "diagnose",
        "--policy-ir",
        str(work / "task" / "policy_ir.json"),
        "--rejected-sources",
        str(work / "task" / "rejected_sources.json"),
        "--route-summary",
        str(analysis_dir / "route_trajectory_summary.json"),
        "--valid-run-summary",
        str(curation_dir / "valid_run_summary.json"),
    )
    assert diagnose.returncode == 0, diagnose.stderr
    failure_path.write_text(diagnose.stdout, encoding="utf-8")

    validate = run_command(
        sys.executable,
        str(ROOT / "egab.py"),
        "validate",
        "--policy-ir",
        str(work / "task" / "policy_ir.json"),
        "--route-summary",
        str(analysis_dir / "route_trajectory_summary.json"),
        "--valid-run-summary",
        str(curation_dir / "valid_run_summary.json"),
        "--valid-run-csv",
        str(curation_dir / "main_valid_runs.csv"),
        "--failure-diagnosis",
        str(failure_path),
        "--experiment-protocol",
        str(work / "expected" / "experiment_protocol.json"),
    )
    assert validate.returncode == 0, validate.stderr
