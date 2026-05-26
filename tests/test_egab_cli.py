#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
from pathlib import Path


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
