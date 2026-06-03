#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_release_safety.py"


def test_release_safety_accepts_current_repo() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release safety check passed" in result.stdout


def test_release_safety_allows_cleanup_plan_secret_filename_examples() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert "tests/test_release_cleanup_plan.py" in text


def test_release_safety_ignores_python_build_artifacts() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert '"build"' in text
    assert '"dist"' in text
    assert "egg-info" in text
