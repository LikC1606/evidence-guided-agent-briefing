#!/usr/bin/env python3

from __future__ import annotations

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


def test_minimal_example_contracts_validate() -> None:
    completed = run_command(
        "python",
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


def test_minimal_example_route_curate_and_diagnose_pipeline(tmp_path: Path) -> None:
    work = tmp_path / "minimal"
    shutil.copytree(EXAMPLE, work)
    analysis_dir = work / "analysis"
    curation_dir = work / "curation"
    failure_path = analysis_dir / "failure_diagnosis.json"

    routes = run_command(
        "python",
        str(ROOT / "egab.py"),
        "routes",
        str(work / "runs" / "control_seed1"),
        str(work / "runs" / "egab_seed1"),
        "--output-dir",
        str(analysis_dir),
    )
    assert routes.returncode == 0, routes.stderr
    assert (analysis_dir / "route_trajectory_summary.json").is_file()

    curate = run_command(
        "python",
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
        "CONTROL,EGAB",
        "--policy-required-arms",
        "EGAB",
    )
    assert curate.returncode == 0, curate.stderr
    assert (curation_dir / "valid_run_summary.json").is_file()

    diagnose = run_command(
        "python",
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
        "python",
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
