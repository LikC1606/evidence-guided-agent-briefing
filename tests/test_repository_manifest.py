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
        "schemas/external_symbolic_source_catalog.schema.json",
        "configs/external_symbolic_catalog_selection.json",
        "benchmarks/external_symbolic_policy/source_catalog.json",
        "benchmarks/external_symbolic_policy/selection_audit.json",
        "benchmarks/external_symbolic_policy/source_manifest.json",
        "benchmarks/external_symbolic_policy/policy_source/evidence_registry.json",
        "benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md",
        "benchmarks/external_symbolic_policy/policy_source/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source/agent_brief.md",
        "schemas/symbolic_analysis.schema.json",
        "scripts/external_symbolic_catalog.py",
        "scripts/external_symbolic_sources.py",
        "scripts/calibrate_external_symbolic_catalog.py",
        "scripts/symbolic_feature_library.py",
        "scripts/build_external_symbolic_suite.py",
        "scripts/external_symbolic_executor.py",
        "scripts/external_symbolic_scorer.py",
        "scripts/build_symbolic_public_feedback.py",
        "scripts/run_external_symbolic_matrix.py",
        "scripts/audit_external_symbolic_run.py",
        "scripts/analyze_external_symbolic_experiment.py",
        "templates/external_symbolic_discovery/program.md",
        "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
        "schemas/policy_ir.v2.schema.json",
        "schemas/policy_ir.v3.schema.json",
        "schemas/decision_trace.schema.json",
        "schemas/decision_trace.v2.schema.json",
        "scripts/decision_protocol.py",
        "scripts/action_binding.py",
        "scripts/symbolic_action_binding.py",
        "scripts/route_action_constraints.py",
        "scripts/symbolic_route_action.py",
        "benchmarks/external_symbolic_policy/policy_source_v2/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source_v2/agent_brief.md",
        "examples/minimal/task_v2/policy_ir.json",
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


def test_generic_action_binding_has_no_symbolic_task_vocabulary() -> None:
    text = (ROOT / "scripts" / "action_binding.py").read_text(encoding="utf-8").lower()

    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in text


def test_generic_route_action_checker_has_no_symbolic_task_vocabulary() -> None:
    text = (ROOT / "scripts" / "route_action_constraints.py").read_text(
        encoding="utf-8"
    ).lower()

    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in text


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
