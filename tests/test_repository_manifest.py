#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_repository_manifest.py"


def test_repository_manifest_checker_exists_and_accepts_current_repo() -> None:
    assert SCRIPT.is_file()
    script_text = SCRIPT.read_text(encoding="utf-8")
    assert "schemas/experiment_report.schema.json" in script_text
    assert "scripts/check_wheel_build.py" in script_text
    assert "scripts/check_wheel_install.py" in script_text
    assert "release-check: check wheel-check wheel-install-check cleanliness" in script_text
    for required in [
        "schemas/symbolic_analysis.schema.json",
        "scripts/run_external_symbolic_matrix.py",
        "scripts/audit_external_symbolic_run.py",
        "scripts/analyze_external_symbolic_experiment.py",
        "templates/external_symbolic_discovery/program.md",
        "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
    ]:
        assert required in script_text
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Repository manifest check passed" in result.stdout


def test_repository_manifest_checker_reports_missing_required_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("# stub\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(repo)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "missing required path" in result.stdout
    assert "SKILL.md" in result.stdout
