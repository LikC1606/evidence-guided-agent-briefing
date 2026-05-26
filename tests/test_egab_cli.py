#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["python3", str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_cli_version() -> None:
    completed = run_cli("--version")

    assert completed.returncode == 0
    assert "egab 0.1.0" in completed.stdout


def test_cli_lists_commands() -> None:
    completed = run_cli("doctor")

    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["commands"]["validate"] == "scripts/validate_egab_contracts.py"
    assert payload["commands"]["safety"] == "scripts/check_release_safety.py"
    assert payload["commands"]["diagnose"] == "scripts/diagnose_egab_failures.py"


def test_cli_forwards_validate_help() -> None:
    completed = run_cli("validate", "--help")

    assert completed.returncode == 0
    assert "Validate EGAB versioned artifact contracts." in completed.stdout
    assert "--policy-ir" in completed.stdout


def test_cli_forwards_safety_check() -> None:
    completed = run_cli("safety")

    assert completed.returncode == 0
    assert "Release safety check passed" in completed.stdout


def test_cli_init_creates_task_template() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "demo-task"
        completed = run_cli(
            "init",
            str(task_root),
            "--objective",
            "Improve a synthetic benchmark.",
            "--decision",
            "Choose evidence-grounded route priors.",
            "--benchmark",
            "SyntheticBench",
            "--metric",
            "score",
            "--budget",
            "5 rounds",
            "--allowed-edit",
            "model.py",
            "--forbidden-edit",
            "evaluator.py",
        )

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "initialized"
        assert (task_root / "task_context.json").is_file()
        assert (task_root / "project_context.md").is_file()
        assert (task_root / "memo_for_review.md").is_file()
        task_context = json.loads((task_root / "task_context.json").read_text(encoding="utf-8"))
        assert task_context["task_objective"] == "Improve a synthetic benchmark."
        assert task_context["decision"] == "Choose evidence-grounded route priors."
        assert task_context["benchmark"] == "SyntheticBench"
        assert task_context["metric"] == "score"
        assert task_context["budget"] == "5 rounds"
        assert task_context["allowed_edits"] == ["model.py"]
        assert task_context["forbidden_edits"] == ["evaluator.py"]
