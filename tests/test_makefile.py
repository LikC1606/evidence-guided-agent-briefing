#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import shutil
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_makefile_exposes_standard_developer_targets() -> None:
    makefile = ROOT / "Makefile"
    assert makefile.is_file()
    text = makefile.read_text(encoding="utf-8")
    for target in [
        "help",
        "doctor",
        "self-test",
        "test",
        "docs",
        "manifest",
        "safety",
        "cleanliness",
        "cleanup-plan",
        "wheel-check",
        "wheel-install-check",
        "check",
        "release-check",
        "clean",
    ]:
        assert f"{target}:" in text


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_doctor_runs_cli_health_check() -> None:
    result = subprocess.run(
        ["make", "doctor"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert '"status": "ok"' in result.stdout or '"status":"ok"' in result.stdout


def test_make_check_includes_documentation_link_check() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/check_doc_links.py" in text
    assert "check: self-test test docs manifest safety" in text


def test_make_check_includes_repository_manifest_check() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/check_repository_manifest.py" in text
    assert "check: self-test test docs manifest safety" in text


def test_makefile_exposes_release_cleanliness_check() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/check_release_cleanliness.py" in text
    assert "cleanliness:" in text


def test_makefile_exposes_release_cleanup_plan() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "scripts/plan_release_cleanup.py" in text
    assert "--format markdown" in text
    assert "cleanup-plan:" in text


def test_makefile_has_separate_release_check_with_cleanliness() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "check: self-test test docs manifest safety" in text
    assert "wheel-check:" in text
    assert "scripts/check_wheel_build.py" in text
    assert "wheel-install-check:" in text
    assert "scripts/check_wheel_install.py" in text
    assert "release-check: check wheel-check wheel-install-check cleanliness" in text


def test_make_clean_removes_python_build_outputs() -> None:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "build" in text
    assert "dist" in text
    assert "*.egg-info" in text


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_self_test_prints_human_readable_summary() -> None:
    result = subprocess.run(
        ["make", "self-test"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "EGAB self-test summary: passed=" in result.stdout
    assert '"summary"' in result.stdout
